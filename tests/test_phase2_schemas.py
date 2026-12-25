import pytest
from pydantic import ValidationError

from amf.schemas import DatasetVersionCreate, OrganizationCreate, ProjectCreate


def test_organization_slug_validation() -> None:
    organization = OrganizationCreate(name="Research", slug="research-lab")

    assert organization.slug == "research-lab"

    with pytest.raises(ValidationError):
        OrganizationCreate(name="Invalid", slug="Research Lab")


def test_project_slug_validation() -> None:
    from uuid import uuid4

    project = ProjectCreate(
        organization_id=uuid4(),
        name="Forecasting",
        slug="forecasting",
    )

    assert project.slug == "forecasting"


def test_dataset_sha256_is_normalized_and_validated() -> None:
    version = DatasetVersionCreate(
        version="v1",
        manifest_object_key="datasets/v1/manifest.json",
        manifest_sha256="A" * 64,
        size_bytes=123,
    )

    assert version.manifest_sha256 == "a" * 64

    with pytest.raises(ValidationError):
        DatasetVersionCreate(
            version="v2",
            manifest_object_key="datasets/v2/manifest.json",
            manifest_sha256="z" * 64,
            size_bytes=123,
        )
