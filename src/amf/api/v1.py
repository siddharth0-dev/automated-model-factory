import base64
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from amf.auth import Actor, get_actor
from amf.database import get_session
from amf.models import (
    Approval,
    Artifact,
    Dataset,
    DatasetVersion,
    Membership,
    ModelVersion,
    Organization,
    OutboxEvent,
    PipelineDefinition,
    Policy,
    PolicyDecision,
    Project,
    Run,
    RunAttempt,
    RunStep,
)
from amf.run_service import create_attempt_steps, get_run, submit_run, transition_run
from amf.schemas import (
    ApprovalDecision,
    ArtifactUpload,
    AttemptHeartbeat,
    AttemptTerminal,
    DatasetCreate,
    DatasetRead,
    DatasetVersionCreate,
    MembershipCreate,
    ModelVersionCreate,
    OrganizationCreate,
    OrganizationRead,
    PipelineCreate,
    PolicyCreate,
    ProjectCreate,
    ProjectRead,
    RunCreate,
)
from amf.services import (
    get_or_create_user,
    get_organization,
    get_project,
    get_project_role,
    record_audit,
    require_project_role,
)

router = APIRouter(prefix="/v1")
actor_dependency = Depends(get_actor)
session_dependency = Depends(get_session)


def correlation_id(request: Request) -> str:
    return request.headers.get("X-Correlation-ID") or ""


@router.get("/organizations")
async def list_organizations(
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    result = await session.execute(
        select(Organization)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .distinct()
        .order_by(Organization.created_at.desc())
    )
    return [
        {
            "id": str(organization.id),
            "name": organization.name,
            "slug": organization.slug,
            "status": organization.status,
            "created_at": organization.created_at,
        }
        for organization in result.scalars().all()
    ]


@router.get("/organizations/{organization_id}/projects")
async def list_projects(
    organization_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    organization = await get_organization(session, organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")
    result = await session.execute(
        select(Project)
        .where(Project.organization_id == organization.id)
        .order_by(Project.created_at.desc())
    )
    projects = []
    for project in result.scalars().all():
        role = await get_project_role(
            session,
            organization.id,
            project.id,
            user.id,
        )
        if role:
            projects.append(
                {
                    "id": str(project.id),
                    "organization_id": str(project.organization_id),
                    "name": project.name,
                    "slug": project.slug,
                    "status": project.status,
                    "created_at": project.created_at,
                }
            )
    return projects


@router.post(
    "/organizations",
    response_model=OrganizationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: OrganizationCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> Organization:
    user = await get_or_create_user(session, actor.user.external_subject)
    existing = await session.execute(select(Organization).where(Organization.slug == payload.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Organization slug already exists")

    organization = Organization(name=payload.name, slug=payload.slug)
    session.add(organization)
    await session.flush()
    membership = Membership(
        organization_id=organization.id,
        project_id=None,
        user_id=user.id,
        role="owner",
    )
    session.add(membership)
    await record_audit(
        session,
        actor=user,
        organization_id=organization.id,
        project_id=None,
        action="organization.create",
        resource_type="organization",
        resource_id=str(organization.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"slug": payload.slug},
    )
    await session.commit()
    await session.refresh(organization)
    return organization


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> Project:
    user = await get_or_create_user(session, actor.user.external_subject)
    organization = await get_organization(session, payload.organization_id)
    if not organization or organization.status != "active":
        raise HTTPException(status_code=404, detail="Organization not found")

    await require_project_role(
        session,
        organization.id,
        UUID(int=0),
        user.id,
        {"owner", "admin"},
    )
    existing = await session.execute(
        select(Project).where(
            Project.organization_id == organization.id,
            Project.slug == payload.slug,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Project slug already exists")

    project = Project(
        organization_id=organization.id,
        name=payload.name,
        slug=payload.slug,
        created_by=user.id,
    )
    session.add(project)
    await session.flush()
    membership = Membership(
        organization_id=organization.id,
        project_id=project.id,
        user_id=user.id,
        role="owner",
    )
    session.add(membership)
    await record_audit(
        session,
        actor=user,
        organization_id=organization.id,
        project_id=project.id,
        action="project.create",
        resource_type="project",
        resource_id=str(project.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"slug": payload.slug},
    )
    await session.commit()
    await session.refresh(project)
    return project


@router.post("/projects/{project_id}/memberships", status_code=status.HTTP_201_CREATED)
async def create_membership(
    project_id: UUID,
    payload: MembershipCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin"},
    )
    target_user = await get_or_create_user(session, payload.user_subject)
    existing = await session.execute(
        select(Membership).where(
            Membership.organization_id == project.organization_id,
            Membership.project_id == project.id,
            Membership.user_id == target_user.id,
        )
    )
    membership = existing.scalar_one_or_none()
    if membership:
        membership.role = payload.role
    else:
        membership = Membership(
            organization_id=project.organization_id,
            project_id=project.id,
            user_id=target_user.id,
            role=payload.role,
        )
        session.add(membership)
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="membership.upsert",
        resource_type="membership",
        resource_id=str(membership.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"user_subject": payload.user_subject, "role": payload.role},
    )
    await session.commit()
    await session.refresh(membership)
    return {
        "id": str(membership.id),
        "project_id": str(project.id),
        "user_subject": payload.user_subject,
        "role": membership.role,
    }


@router.post(
    "/projects/{project_id}/datasets",
    response_model=DatasetRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_dataset(
    project_id: UUID,
    payload: DatasetCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> Dataset:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    existing = await session.execute(
        select(Dataset).where(
            Dataset.project_id == project.id,
            Dataset.name == payload.name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Dataset name already exists")

    dataset = Dataset(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        created_by=user.id,
    )
    session.add(dataset)
    await session.flush()
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="dataset.create",
        resource_type="dataset",
        resource_id=str(dataset.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"name": payload.name},
    )
    await session.commit()
    await session.refresh(dataset)
    return dataset


@router.get("/projects/{project_id}/datasets")
async def list_datasets(
    project_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(Dataset)
        .where(Dataset.project_id == project.id)
        .order_by(Dataset.created_at.desc())
    )
    return [
        {
            "id": str(dataset.id),
            "project_id": str(dataset.project_id),
            "name": dataset.name,
            "description": dataset.description,
            "status": dataset.status,
            "created_at": dataset.created_at,
        }
        for dataset in result.scalars().all()
    ]


@router.post(
    "/projects/{project_id}/datasets/{dataset_id}/versions",
    status_code=status.HTTP_201_CREATED,
)
async def create_dataset_version(
    project_id: UUID,
    dataset_id: UUID,
    payload: DatasetVersionCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    dataset_result = await session.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.project_id == project.id)
    )
    dataset = dataset_result.scalar_one_or_none()
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")

    existing = await session.execute(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset.id,
            DatasetVersion.version == payload.version,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Dataset version already exists")

    object_key_result = await session.execute(
        select(DatasetVersion).where(
            DatasetVersion.project_id == project.id,
            DatasetVersion.manifest_object_key == payload.manifest_object_key,
        )
    )
    if object_key_result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Manifest object key already exists")

    version = DatasetVersion(
        dataset_id=dataset.id,
        project_id=project.id,
        version=payload.version,
        manifest_object_key=payload.manifest_object_key,
        manifest_sha256=payload.manifest_sha256,
        size_bytes=payload.size_bytes,
        schema_json=payload.dataset_schema,
        created_by=user.id,
    )
    session.add(version)
    await session.flush()
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="dataset_version.create",
        resource_type="dataset_version",
        resource_id=str(version.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={
            "dataset_id": str(dataset.id),
            "version": payload.version,
            "manifest_sha256": payload.manifest_sha256,
            "idempotency_key": idempotency_key,
        },
    )
    await session.commit()
    await session.refresh(version)
    return {
        "id": str(version.id),
        "dataset_id": str(dataset.id),
        "project_id": str(project.id),
        "version": version.version,
        "manifest_object_key": version.manifest_object_key,
        "manifest_sha256": version.manifest_sha256,
        "size_bytes": version.size_bytes,
        "status": version.status,
        "created_at": version.created_at,
    }


@router.get("/projects/{project_id}/datasets/{dataset_id}/versions")
async def list_dataset_versions(
    project_id: UUID,
    dataset_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    dataset_result = await session.execute(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.project_id == project.id)
    )
    if not dataset_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Dataset not found")
    result = await session.execute(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.created_at.desc())
    )
    versions = result.scalars().all()
    return [
        {
            "id": str(version.id),
            "dataset_id": str(version.dataset_id),
            "project_id": str(version.project_id),
            "version": version.version,
            "manifest_object_key": version.manifest_object_key,
            "manifest_sha256": version.manifest_sha256,
            "size_bytes": version.size_bytes,
            "status": version.status,
            "created_at": version.created_at,
        }
        for version in versions
    ]


@router.post("/projects/{project_id}/pipelines", status_code=status.HTTP_201_CREATED)
async def create_pipeline(
    project_id: UUID,
    payload: PipelineCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    canonical = __import__("json").dumps(payload.definition, sort_keys=True, separators=(",", ":"))
    digest = sha256(canonical.encode()).hexdigest()
    result = await session.execute(
        select(PipelineDefinition).where(
            PipelineDefinition.project_id == project.id,
            PipelineDefinition.name == payload.name,
            PipelineDefinition.definition_sha256 == digest,
        )
    )
    pipeline = result.scalar_one_or_none()
    if not pipeline:
        pipeline = PipelineDefinition(
            project_id=project.id,
            name=payload.name,
            definition_json=payload.definition,
            definition_sha256=digest,
            created_by=user.id,
        )
        session.add(pipeline)
        await session.flush()
    await session.commit()
    await session.refresh(pipeline)
    return {
        "id": str(pipeline.id),
        "project_id": str(pipeline.project_id),
        "name": pipeline.name,
        "definition_sha256": pipeline.definition_sha256,
        "status": pipeline.status,
        "created_at": pipeline.created_at,
    }


@router.get("/projects/{project_id}/pipelines")
async def list_pipelines(
    project_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(PipelineDefinition)
        .where(PipelineDefinition.project_id == project.id)
        .order_by(PipelineDefinition.created_at.desc())
    )
    return [
        {
            "id": str(pipeline.id),
            "project_id": str(pipeline.project_id),
            "name": pipeline.name,
            "definition": pipeline.definition_json,
            "definition_sha256": pipeline.definition_sha256,
            "status": pipeline.status,
            "created_at": pipeline.created_at,
        }
        for pipeline in result.scalars().all()
    ]


@router.post("/projects/{project_id}/runs", status_code=status.HTTP_202_ACCEPTED)
async def submit_pipeline_run(
    project_id: UUID,
    payload: RunCreate,
    request: Request,
    response: Response,
    idempotency_key: str = Header(..., alias="X-Idempotency-Key", min_length=1, max_length=255),
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    pipeline_result = await session.execute(
        select(PipelineDefinition).where(
            PipelineDefinition.id == payload.pipeline_definition_id,
            PipelineDefinition.project_id == project.id,
            PipelineDefinition.status == "active",
        )
    )
    pipeline = pipeline_result.scalar_one_or_none()
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline definition not found")

    run, duplicate = await submit_run(
        session,
        project_id=project.id,
        initiated_by=user.id,
        pipeline=pipeline,
        parameters=payload.parameters,
        idempotency_key=idempotency_key,
    )
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        run, duplicate = await submit_run(
            session,
            project_id=project.id,
            initiated_by=user.id,
            pipeline=pipeline,
            parameters=payload.parameters,
            idempotency_key=idempotency_key,
        )
        await session.commit()
    await session.refresh(run)
    response.status_code = status.HTTP_200_OK if duplicate else status.HTTP_202_ACCEPTED
    return {
        "id": str(run.id),
        "project_id": str(run.project_id),
        "status": run.status,
        "idempotency_key": run.idempotency_key,
        "queue_job_id": str(run.queue_job_id) if run.queue_job_id else None,
    }


@router.get("/projects/{project_id}/runs")
async def list_runs(
    project_id: UUID,
    limit: int = Query(default=100, ge=1, le=500),
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(Run, PipelineDefinition.name)
        .join(PipelineDefinition, PipelineDefinition.id == Run.pipeline_definition_id)
        .where(Run.project_id == project.id)
        .order_by(Run.created_at.desc())
        .limit(limit)
    )
    return [
        {
            "id": str(run.id),
            "project_id": str(run.project_id),
            "pipeline_definition_id": str(run.pipeline_definition_id),
            "pipeline_name": pipeline_name,
            "status": run.status,
            "parameters": run.parameter_json,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "created_at": run.created_at,
        }
        for run, pipeline_name in result.all()
    ]


@router.get("/projects/{project_id}/runs/{run_id}")
async def get_pipeline_run(
    project_id: UUID,
    run_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    run = await get_run(session, project.id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt)
        .where(RunAttempt.run_id == run.id)
        .order_by(RunAttempt.attempt_number.desc())
    )
    attempts = attempt_result.scalars().all()
    step_result = await session.execute(
        select(RunStep)
        .where(RunStep.run_id == run.id)
        .order_by(RunStep.sequence)
    )
    steps_by_attempt: dict[UUID, list[RunStep]] = {}
    for step in step_result.scalars().all():
        steps_by_attempt.setdefault(step.attempt_id, []).append(step)
    return {
        "id": str(run.id),
        "project_id": str(run.project_id),
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "cancel_requested_at": run.cancel_requested_at,
        "attempts": [
            {
                "id": str(attempt.id),
                "attempt_number": attempt.attempt_number,
                "worker_id": attempt.worker_id,
                "status": attempt.status,
                "heartbeat_at": attempt.heartbeat_at,
                "lease_until": attempt.lease_until,
                "steps": [
                    {
                        "id": str(step.id),
                        "key": step.step_key,
                        "type": step.step_type,
                        "status": step.status,
                        "sequence": step.sequence,
                        "started_at": step.started_at,
                        "finished_at": step.finished_at,
                        "exit_code": step.exit_code,
                        "log_object_key": step.log_object_key,
                    }
                    for step in steps_by_attempt.get(attempt.id, [])
                ],
            }
            for attempt in attempts
        ],
    }


@router.post("/projects/{project_id}/runs/{run_id}/cancel")
async def cancel_run(
    project_id: UUID,
    run_id: UUID,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project.id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.status in {"succeeded", "failed", "cancelled", "timed_out"}:
        raise HTTPException(status_code=409, detail="Terminal run cannot be cancelled")
    run.cancel_requested_at = datetime.now(UTC)
    await transition_run(
        session,
        run=run,
        target="cancel_requested",
        correlation_id=correlation_id(request),
    )
    await session.commit()
    return {"id": str(run.id), "status": run.status}


@router.post("/projects/{project_id}/runs/{run_id}/retry")
async def retry_run(
    project_id: UUID,
    run_id: UUID,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project.id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.status not in {"failed", "timed_out"}:
        raise HTTPException(status_code=409, detail="Only failed or timed-out runs can retry")
    attempt_result = await session.execute(
        select(RunAttempt)
        .where(RunAttempt.run_id == run.id)
        .order_by(RunAttempt.attempt_number.desc())
        .limit(1)
    )
    last_attempt = attempt_result.scalar_one()
    if last_attempt.attempt_number >= 3:
        raise HTTPException(status_code=429, detail="Maximum retry attempts reached")
    attempt = RunAttempt(
        run_id=run.id,
        attempt_number=last_attempt.attempt_number + 1,
        status="leased",
    )
    session.add(attempt)
    await session.flush()
    await create_attempt_steps(session, run=run, attempt=attempt)
    run.status = "queued"
    run.started_at = None
    run.finished_at = None
    session.add(
        OutboxEvent(
            aggregate_type="run",
            aggregate_id=run.id,
            event_type="run.retry",
            payload_json={
                "run_id": str(run.id),
                "attempt_id": str(attempt.id),
                "snapshot": run.snapshot_json,
            },
        )
    )
    await session.commit()
    return {
        "id": str(run.id),
        "status": run.status,
        "attempt_number": attempt.attempt_number,
    }


@router.post("/projects/{project_id}/runs/{run_id}/attempts/{attempt_id}/heartbeat")
async def heartbeat_attempt(
    project_id: UUID,
    run_id: UUID,
    attempt_id: UUID,
    payload: AttemptHeartbeat,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project_id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt).where(
            RunAttempt.id == attempt_id,
            RunAttempt.run_id == run.id,
        )
    )
    attempt = attempt_result.scalar_one_or_none()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if attempt.status not in {"leased", "running"}:
        raise HTTPException(status_code=409, detail="Attempt is not active")
    if attempt.worker_id and attempt.worker_id != payload.worker_id:
        raise HTTPException(status_code=409, detail="Worker identity mismatch")
    if run.status == "cancel_requested":
        now = datetime.now(UTC)
        attempt.status = "cancelled"
        attempt.finished_at = now
        await transition_run(
            session,
            run=run,
            target="cancelled",
            correlation_id=correlation_id(request),
        )
        await session.commit()
        return {
            "attempt_id": str(attempt.id),
            "status": "cancelled",
            "lease_until": attempt.lease_until,
        }
    if run.status == "queued":
        await transition_run(
            session,
            run=run,
            target="leased",
            correlation_id=request.headers.get("X-Correlation-ID", ""),
        )
        await transition_run(
            session,
            run=run,
            target="running",
            correlation_id=request.headers.get("X-Correlation-ID", ""),
        )
    now = datetime.now(UTC)
    attempt.status = "running"
    if attempt.worker_id is None:
        attempt.worker_id = payload.worker_id
    attempt.started_at = attempt.started_at or now
    attempt.heartbeat_at = now
    attempt.lease_until = now + timedelta(seconds=payload.lease_seconds)
    await session.commit()
    return {
        "attempt_id": str(attempt.id),
        "status": attempt.status,
        "lease_until": attempt.lease_until,
    }


@router.post("/projects/{project_id}/runs/{run_id}/attempts/{attempt_id}/succeed")
async def succeed_attempt(
    project_id: UUID,
    run_id: UUID,
    attempt_id: UUID,
    payload: AttemptTerminal,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project_id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt).where(
            RunAttempt.id == attempt_id,
            RunAttempt.run_id == run.id,
        )
    )
    attempt = attempt_result.scalar_one_or_none()
    if not attempt or attempt.status not in {"leased", "running"}:
        raise HTTPException(status_code=409, detail="Attempt is not active")
    if attempt.worker_id and attempt.worker_id != payload.worker_id:
        raise HTTPException(status_code=409, detail="Worker identity mismatch")
    now = datetime.now(UTC)
    if run.status == "cancel_requested":
        attempt.status = "cancelled"
        attempt.finished_at = now
        await transition_run(
            session,
            run=run,
            target="cancelled",
            correlation_id=correlation_id(request),
        )
        await session.commit()
        return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "cancelled"}
    attempt.status = "succeeded"
    attempt.finished_at = now
    await transition_run(
        session,
        run=run,
        target="succeeded",
        correlation_id=correlation_id(request),
    )
    await session.commit()
    return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "succeeded"}


@router.post("/projects/{project_id}/runs/{run_id}/attempts/{attempt_id}/fail")
async def fail_attempt(
    project_id: UUID,
    run_id: UUID,
    attempt_id: UUID,
    payload: AttemptTerminal,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project_id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt).where(
            RunAttempt.id == attempt_id,
            RunAttempt.run_id == run.id,
        )
    )
    attempt = attempt_result.scalar_one_or_none()
    if not attempt or attempt.status not in {"leased", "running"}:
        raise HTTPException(status_code=409, detail="Attempt is not active")
    if attempt.worker_id and attempt.worker_id != payload.worker_id:
        raise HTTPException(status_code=409, detail="Worker identity mismatch")
    now = datetime.now(UTC)
    if run.status == "cancel_requested":
        attempt.status = "cancelled"
        attempt.finished_at = now
        await transition_run(
            session,
            run=run,
            target="cancelled",
            correlation_id=correlation_id(request),
        )
        await session.commit()
        return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "cancelled"}
    attempt.status = "failed"
    attempt.finished_at = now
    attempt.error_code = payload.error_code
    attempt.error_message = payload.error_message
    await transition_run(
        session,
        run=run,
        target="failed",
        correlation_id=correlation_id(request),
    )
    await session.commit()
    return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "failed"}


@router.post("/projects/{project_id}/runs/{run_id}/attempts/{attempt_id}/cancel")
async def cancel_attempt(
    project_id: UUID,
    run_id: UUID,
    attempt_id: UUID,
    payload: AttemptTerminal,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project_id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt).where(
            RunAttempt.id == attempt_id,
            RunAttempt.run_id == run.id,
        )
    )
    attempt = attempt_result.scalar_one_or_none()
    if not attempt or attempt.status not in {"leased", "running"}:
        raise HTTPException(status_code=409, detail="Attempt is not active")
    if attempt.worker_id and attempt.worker_id != payload.worker_id:
        raise HTTPException(status_code=409, detail="Worker identity mismatch")
    now = datetime.now(UTC)
    attempt.status = "cancelled"
    attempt.finished_at = now
    await transition_run(
        session,
        run=run,
        target="cancelled",
        correlation_id=correlation_id(request),
    )
    await session.commit()
    return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "cancelled"}


@router.post("/projects/{project_id}/runs/{run_id}/attempts/{attempt_id}/timeout")
async def timeout_attempt(
    project_id: UUID,
    run_id: UUID,
    attempt_id: UUID,
    payload: AttemptTerminal,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    run = await get_run(session, project_id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    attempt_result = await session.execute(
        select(RunAttempt).where(
            RunAttempt.id == attempt_id,
            RunAttempt.run_id == run.id,
        )
    )
    attempt = attempt_result.scalar_one_or_none()
    if not attempt or attempt.status not in {"leased", "running"}:
        raise HTTPException(status_code=409, detail="Attempt is not active")
    if attempt.worker_id and attempt.worker_id != payload.worker_id:
        raise HTTPException(status_code=409, detail="Worker identity mismatch")
    now = datetime.now(UTC)
    attempt.status = "timed_out"
    attempt.finished_at = now
    attempt.error_code = payload.error_code or "LEASE_EXPIRED"
    attempt.error_message = payload.error_message or "Worker lease expired"
    await transition_run(
        session,
        run=run,
        target="timed_out",
        correlation_id=correlation_id(request),
    )
    await session.commit()
    return {"run_id": str(run.id), "attempt_id": str(attempt.id), "status": "timed_out"}


@router.post("/projects/{project_id}/artifacts", status_code=status.HTTP_201_CREATED)
async def upload_artifact(
    project_id: UUID,
    payload: ArtifactUpload,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    max_base64_characters = 50 * 1024 * 1024 * 4 // 3 + 4
    if len(payload.content_base64) > max_base64_characters:
        raise HTTPException(status_code=413, detail="Artifact exceeds 50 MiB Phase 4 limit")
    try:
        content = base64.b64decode(payload.content_base64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="content_base64 is invalid") from exc
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Artifact exceeds 50 MiB Phase 4 limit")

    run = None
    if payload.run_id:
        run = await get_run(session, project.id, payload.run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
    safe_name = payload.name.replace("/", "_").replace("\\", "_").strip(". ")
    if not safe_name:
        raise HTTPException(status_code=400, detail="Artifact name is invalid")
    parts = [f"projects/{project.id}", "artifacts"]
    if payload.run_id:
        parts.append(str(payload.run_id))
    if payload.attempt_id:
        parts.append("attempts")
        parts.append(str(payload.attempt_id))
    parts.append(safe_name)
    object_key = "/".join(parts)

    digest = sha256(content).hexdigest()
    from amf.storage import ArtifactStorage

    storage = ArtifactStorage()
    stored = storage.put(object_key, content)
    if stored["sha256"] != digest:
        raise HTTPException(status_code=500, detail="Artifact storage checksum mismatch")

    artifact = Artifact(
        project_id=project.id,
        run_id=payload.run_id,
        attempt_id=payload.attempt_id,
        step_id=payload.step_id,
        kind=payload.kind,
        name=safe_name,
        object_key=object_key,
        content_type=payload.content_type,
        size_bytes=len(content),
        sha256=digest,
        status="verified",
        verified_at=datetime.now(UTC),
    )
    session.add(artifact)
    await session.flush()
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="artifact.upload",
        resource_type="artifact",
        resource_id=str(artifact.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={
            "kind": payload.kind,
            "object_key": object_key,
            "sha256": digest,
            "size_bytes": len(content),
        },
    )
    await session.commit()
    await session.refresh(artifact)
    return {
        "id": str(artifact.id),
        "project_id": str(artifact.project_id),
        "run_id": str(artifact.run_id) if artifact.run_id else None,
        "attempt_id": str(artifact.attempt_id) if artifact.attempt_id else None,
        "step_id": str(artifact.step_id) if artifact.step_id else None,
        "kind": artifact.kind,
        "name": artifact.name,
        "object_key": artifact.object_key,
        "content_type": artifact.content_type,
        "size_bytes": artifact.size_bytes,
        "sha256": artifact.sha256,
        "status": artifact.status,
    }


@router.get("/projects/{project_id}/runs/{run_id}/artifacts")
async def list_run_artifacts(
    project_id: UUID,
    run_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    run = await get_run(session, project.id, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    result = await session.execute(
        select(Artifact).where(Artifact.run_id == run.id).order_by(Artifact.created_at.desc())
    )
    artifacts = result.scalars().all()
    return [
        {
            "id": str(artifact.id),
            "kind": artifact.kind,
            "name": artifact.name,
            "object_key": artifact.object_key,
            "content_type": artifact.content_type,
            "size_bytes": artifact.size_bytes,
            "sha256": artifact.sha256,
            "status": artifact.status,
        }
        for artifact in artifacts
    ]


@router.get("/projects/{project_id}/artifacts")
async def list_project_artifacts(
    project_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(Artifact)
        .where(Artifact.project_id == project.id)
        .order_by(Artifact.created_at.desc())
        .limit(500)
    )
    return [
        {
            "id": str(artifact.id),
            "run_id": str(artifact.run_id) if artifact.run_id else None,
            "kind": artifact.kind,
            "name": artifact.name,
            "object_key": artifact.object_key,
            "content_type": artifact.content_type,
            "size_bytes": artifact.size_bytes,
            "sha256": artifact.sha256,
            "status": artifact.status,
        }
        for artifact in result.scalars().all()
    ]


@router.get("/projects/{project_id}/artifacts/{artifact_id}")
async def download_artifact(
    project_id: UUID,
    artifact_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> Response:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(Artifact).where(
            Artifact.id == artifact_id,
            Artifact.project_id == project.id,
        )
    )
    artifact = result.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    from amf.storage import ArtifactStorage

    try:
        content = ArtifactStorage().get(artifact.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Artifact content not found") from exc
    if sha256(content).hexdigest() != artifact.sha256:
        raise HTTPException(status_code=409, detail="Artifact checksum verification failed")
    return Response(
        content=content,
        media_type=artifact.content_type,
        headers={"Content-Disposition": f'inline; filename="{artifact.name}"'},
    )


@router.post("/projects/{project_id}/policies", status_code=status.HTTP_201_CREATED)
async def create_policy(
    project_id: UUID,
    payload: PolicyCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin"},
    )
    canonical = __import__("json").dumps(payload.policy, sort_keys=True, separators=(",", ":"))
    digest = sha256(canonical.encode()).hexdigest()
    existing = await session.execute(
        select(Policy).where(
            Policy.project_id == project.id,
            Policy.policy_key == payload.policy_key,
            Policy.sha256 == digest,
        )
    )
    policy = existing.scalar_one_or_none()
    if not policy:
        policy = Policy(
            project_id=project.id,
            scope=payload.scope,
            policy_key=payload.policy_key,
            policy_json=payload.policy,
            sha256=digest,
        )
        session.add(policy)
        await session.flush()
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="policy.create",
        resource_type="policy",
        resource_id=str(policy.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"policy_key": payload.policy_key, "sha256": digest},
    )
    await session.commit()
    await session.refresh(policy)
    return {
        "id": str(policy.id),
        "project_id": str(policy.project_id),
        "scope": policy.scope,
        "policy_key": policy.policy_key,
        "sha256": policy.sha256,
        "status": policy.status,
    }


@router.get("/projects/{project_id}/policies")
async def list_policies(
    project_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(Policy)
        .where(Policy.project_id == project.id)
        .order_by(Policy.created_at.desc())
    )
    return [
        {
            "id": str(policy.id),
            "scope": policy.scope,
            "policy_key": policy.policy_key,
            "policy": policy.policy_json,
            "sha256": policy.sha256,
            "status": policy.status,
            "created_at": policy.created_at,
        }
        for policy in result.scalars().all()
    ]


@router.post("/projects/{project_id}/models", status_code=status.HTTP_201_CREATED)
async def create_model_version(
    project_id: UUID,
    payload: ModelVersionCreate,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    artifact_result = await session.execute(
        select(Artifact).where(
            Artifact.id == payload.artifact_id,
            Artifact.project_id == project.id,
        )
    )
    artifact = artifact_result.scalar_one_or_none()
    if not artifact or artifact.status != "verified":
        raise HTTPException(status_code=409, detail="Model artifact is missing or unverified")
    run = await get_run(session, project.id, payload.source_run_id)
    if not run or run.status != "succeeded":
        raise HTTPException(status_code=409, detail="Source run must be succeeded")
    if artifact.run_id != run.id:
        raise HTTPException(
            status_code=409,
            detail="Model artifact does not belong to the source run",
        )

    existing = await session.execute(
        select(ModelVersion).where(
            ModelVersion.project_id == project.id,
            ModelVersion.name == payload.name,
            ModelVersion.version == payload.version,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Model version already exists")

    model = ModelVersion(
        project_id=project.id,
        name=payload.name,
        version=payload.version,
        artifact_id=artifact.id,
        source_run_id=run.id,
        model_format=payload.model_format,
        signature_json=payload.signature,
        dependency_manifest=payload.dependency_manifest,
        metrics_json=payload.metrics,
        status="draft",
        created_by=user.id,
    )
    session.add(model)
    await session.flush()
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="model.create",
        resource_type="model_version",
        resource_id=str(model.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={
            "name": payload.name,
            "version": payload.version,
            "artifact_id": str(artifact.id),
            "source_run_id": str(run.id),
        },
    )
    await session.commit()
    await session.refresh(model)
    return {
        "id": str(model.id),
        "project_id": str(model.project_id),
        "name": model.name,
        "version": model.version,
        "artifact_id": str(model.artifact_id),
        "source_run_id": str(model.source_run_id),
        "model_format": model.model_format,
        "signature": model.signature_json,
        "dependency_manifest": model.dependency_manifest,
        "metrics": model.metrics_json,
        "status": model.status,
    }


@router.get("/projects/{project_id}/models")
async def list_model_versions(
    project_id: UUID,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> list[dict]:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member", "viewer"},
    )
    result = await session.execute(
        select(ModelVersion)
        .where(ModelVersion.project_id == project.id)
        .order_by(ModelVersion.created_at.desc())
    )
    models = result.scalars().all()
    return [
        {
            "id": str(model.id),
            "name": model.name,
            "version": model.version,
            "artifact_id": str(model.artifact_id),
            "source_run_id": str(model.source_run_id),
            "model_format": model.model_format,
            "metrics": model.metrics_json,
            "status": model.status,
        }
        for model in models
    ]


@router.post("/projects/{project_id}/models/{model_id}/evaluate")
async def evaluate_model(
    project_id: UUID,
    model_id: UUID,
    payload: dict,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin", "member"},
    )
    result = await session.execute(
        select(ModelVersion).where(
            ModelVersion.id == model_id,
            ModelVersion.project_id == project.id,
        )
    )
    model = result.scalar_one_or_none()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    if model.status not in {"draft", "candidate"}:
        raise HTTPException(status_code=409, detail="Evaluated model is not mutable")

    metrics = payload.get("metrics")
    if not isinstance(metrics, dict):
        raise HTTPException(status_code=422, detail="metrics must be a JSON object")
    model.metrics_json = metrics
    model.status = "candidate"

    policy_result = await session.execute(
        select(Policy).where(
            Policy.project_id == project.id,
            Policy.scope == "model_promotion",
            Policy.status == "active",
        )
    )
    policies = policy_result.scalars().all()
    decision = "approved"
    reasons: list[str] = []
    policy_snapshot: dict = {}
    if policies:
        for policy in policies:
            policy_snapshot[policy.policy_key] = policy.sha256
            minimum_accuracy = policy.policy_json.get("minimum_accuracy")
            if minimum_accuracy is not None:
                accuracy = metrics.get("accuracy")
                if not isinstance(accuracy, (int, float)) or accuracy < minimum_accuracy:
                    decision = "rejected"
                    reasons.append(f"{policy.policy_key}: accuracy below minimum_accuracy")
            if policy.policy_json.get("require_verified_artifact"):
                artifact_result = await session.execute(
                    select(Artifact).where(Artifact.id == model.artifact_id)
                )
                artifact = artifact_result.scalar_one_or_none()
                if not artifact or artifact.status != "verified":
                    decision = "rejected"
                    reasons.append(f"{policy.policy_key}: artifact must be verified")
    else:
        policy_snapshot["default"] = "allow-candidate"

    decision_row = PolicyDecision(
        project_id=project.id,
        subject_type="model_version",
        subject_id=model.id,
        decision=decision,
        reason_json={"reasons": reasons} if reasons else {"reasons": []},
        evidence_json={"metrics": metrics, "artifact_id": str(model.artifact_id)},
    )
    if policies:
        decision_row.policy_id = policies[0].id
    session.add(decision_row)
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="model.evaluate",
        resource_type="model_version",
        resource_id=str(model.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={
            "metrics": metrics,
            "policy_decision": decision,
            "policy_snapshot": policy_snapshot,
        },
    )
    await session.commit()
    await session.refresh(model)
    return {
        "id": str(model.id),
        "status": model.status,
        "metrics": model.metrics_json,
        "policy_decision": decision,
        "policy_snapshot": policy_snapshot,
        "reasons": reasons,
    }


@router.post("/projects/{project_id}/models/{model_id}/approval")
async def request_or_decide_approval(
    project_id: UUID,
    model_id: UUID,
    payload: ApprovalDecision,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin"},
    )
    result = await session.execute(
        select(ModelVersion).where(
            ModelVersion.id == model_id,
            ModelVersion.project_id == project.id,
        )
    )
    model = result.scalar_one_or_none()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    if model.status not in {"candidate", "approved", "rejected"}:
        raise HTTPException(status_code=409, detail="Model must be evaluated before approval")

    policy_result = await session.execute(
        select(PolicyDecision)
        .where(
            PolicyDecision.subject_type == "model_version",
            PolicyDecision.subject_id == model.id,
        )
        .order_by(PolicyDecision.decided_at.desc())
        .limit(1)
    )
    latest_policy_decision = policy_result.scalar_one_or_none()
    if payload.decision == "approved":
        if not latest_policy_decision or latest_policy_decision.decision != "approved":
            raise HTTPException(
                status_code=409,
                detail="Approval blocked by policy; model must pass evaluation",
            )
        model.status = "approved"
    else:
        model.status = "rejected"

    approval = Approval(
        model_version_id=model.id,
        requested_by=user.id,
        decided_by=user.id,
        decision=payload.decision,
        reason=payload.reason,
        policy_snapshot_json={
            "policy_decision": (
                latest_policy_decision.decision if latest_policy_decision else "missing"
            )
        },
        decided_at=datetime.now(UTC),
    )
    session.add(approval)
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="model.approval",
        resource_type="model_version",
        resource_id=str(model.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={
            "decision": payload.decision,
            "reason": payload.reason,
        },
    )
    await session.commit()
    await session.refresh(model)
    await session.refresh(approval)
    return {
        "model_id": str(model.id),
        "approval_id": str(approval.id),
        "status": model.status,
        "decision": approval.decision,
        "reason": approval.reason,
    }


@router.post("/projects/{project_id}/models/{model_id}/retire")
async def retire_model(
    project_id: UUID,
    model_id: UUID,
    request: Request,
    actor: Actor = actor_dependency,
    session: AsyncSession = session_dependency,
) -> dict:
    user = await get_or_create_user(session, actor.user.external_subject)
    project = await get_project(session, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await require_project_role(
        session,
        project.organization_id,
        project.id,
        user.id,
        {"owner", "admin"},
    )
    result = await session.execute(
        select(ModelVersion).where(
            ModelVersion.id == model_id,
            ModelVersion.project_id == project.id,
        )
    )
    model = result.scalar_one_or_none()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    if model.status == "retired":
        raise HTTPException(status_code=409, detail="Model is already retired")
    previous_status = model.status
    model.status = "retired"
    await record_audit(
        session,
        actor=user,
        organization_id=project.organization_id,
        project_id=project.id,
        action="model.retire",
        resource_type="model_version",
        resource_id=str(model.id),
        outcome="success",
        correlation_id=correlation_id(request),
        payload={"previous_status": previous_status},
    )
    await session.commit()
    await session.refresh(model)
    return {"model_id": str(model.id), "status": model.status}
