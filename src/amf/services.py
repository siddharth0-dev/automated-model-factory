from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amf.models import AuditEvent, Membership, Organization, Project, User


async def get_or_create_user(session: AsyncSession, external_subject: str) -> User:
    result = await session.execute(select(User).where(User.external_subject == external_subject))
    user = result.scalar_one_or_none()
    if user:
        return user

    user = User(external_subject=external_subject)
    session.add(user)
    await session.flush()
    return user


async def get_project_role(
    session: AsyncSession,
    organization_id: UUID,
    project_id: UUID,
    user_id: UUID,
) -> str | None:
    result = await session.execute(
        select(Membership.role).where(
            Membership.organization_id == organization_id,
            Membership.project_id == project_id,
            Membership.user_id == user_id,
        )
    )
    role = result.scalar_one_or_none()
    if role:
        return role

    organization_result = await session.execute(
        select(Membership.role).where(
            Membership.organization_id == organization_id,
            Membership.project_id.is_(None),
            Membership.user_id == user_id,
        )
    )
    return organization_result.scalar_one_or_none()


async def get_project(
    session: AsyncSession,
    project_id: UUID,
) -> Project | None:
    result = await session.execute(select(Project).where(Project.id == project_id))
    return result.scalar_one_or_none()


async def get_organization(
    session: AsyncSession,
    organization_id: UUID,
) -> Organization | None:
    result = await session.execute(select(Organization).where(Organization.id == organization_id))
    return result.scalar_one_or_none()


async def require_project_role(
    session: AsyncSession,
    organization_id: UUID,
    project_id: UUID,
    user_id: UUID,
    allowed_roles: set[str],
) -> str:
    role = await get_project_role(session, organization_id, project_id, user_id)
    if role not in allowed_roles:
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Insufficient project permissions")
    return role


async def record_audit(
    session: AsyncSession,
    *,
    actor: User,
    organization_id: UUID | None,
    project_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    outcome: str,
    correlation_id: str,
    payload: dict,
) -> AuditEvent:
    event = AuditEvent(
        organization_id=organization_id,
        project_id=project_id,
        actor_id=actor.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=correlation_id,
        payload_json=payload,
    )
    session.add(event)
    return event
