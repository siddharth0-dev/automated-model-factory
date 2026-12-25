from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class OrganizationRead(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    created_at: datetime


class ProjectCreate(BaseModel):
    organization_id: UUID
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ProjectRead(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    status: str
    created_at: datetime


class MembershipCreate(BaseModel):
    user_subject: str = Field(min_length=1, max_length=255)
    role: Literal["owner", "admin", "member", "viewer"]


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class DatasetRead(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    description: str | None
    status: str
    created_at: datetime


class DatasetVersionCreate(BaseModel):
    version: str = Field(min_length=1, max_length=100)
    manifest_object_key: str = Field(min_length=1, max_length=4096)
    manifest_sha256: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(ge=0)
    dataset_schema: dict | None = Field(default=None, alias="schema_json")

    @field_validator("manifest_sha256")
    @classmethod
    def validate_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if any(character not in "0123456789abcdef" for character in normalized):
            raise ValueError("manifest_sha256 must be a hexadecimal SHA-256 digest")
        return normalized


class PipelineCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    definition: dict


class RunCreate(BaseModel):
    pipeline_definition_id: UUID
    parameters: dict = Field(default_factory=dict)


class AttemptHeartbeat(BaseModel):
    worker_id: str = Field(min_length=1, max_length=255)
    lease_seconds: int = Field(default=60, ge=10, le=3600)


class AttemptTerminal(BaseModel):
    worker_id: str = Field(min_length=1, max_length=255)
    error_code: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=5000)


class ArtifactUpload(BaseModel):
    kind: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)
    run_id: UUID | None = None
    attempt_id: UUID | None = None
    step_id: UUID | None = None


class ModelVersionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=100)
    artifact_id: UUID
    source_run_id: UUID
    model_format: str = Field(min_length=1, max_length=100)
    signature: dict = Field(default_factory=dict)
    dependency_manifest: dict = Field(default_factory=dict)
    metrics: dict = Field(default_factory=dict)


class PolicyCreate(BaseModel):
    policy_key: str = Field(min_length=1, max_length=200)
    scope: str = Field(default="model_promotion", min_length=1, max_length=100)
    policy: dict


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=5000)
