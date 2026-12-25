"""Add artifacts and execution evidence fields.

Revision ID: 20261224_04
Revises: 20261224_03
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261224_04"
down_revision = "20261224_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("step_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kind", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("content_type", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["attempt_id"], ["run_attempts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["step_id"], ["run_steps.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "object_key", name="uq_project_artifact_object"),
    )
    op.create_index("ix_artifacts_run_kind", "artifacts", ["run_id", "kind"])
    op.add_column(
        "run_steps",
        sa.Column("log_object_key", sa.Text(), nullable=True),
    )
    op.add_column(
        "run_steps",
        sa.Column("checkpoint_object_key", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("run_steps", "checkpoint_object_key")
    op.drop_column("run_steps", "log_object_key")
    op.drop_index("ix_artifacts_run_kind", table_name="artifacts")
    op.drop_table("artifacts")
