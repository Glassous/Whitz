"""add llm_models table, multiplier/model tracking, and anti-curl signing secrets

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_models",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("provider_name", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("base_url", sa.String(length=512), nullable=False),
        sa.Column("upstream_model", sa.String(length=160), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("api_key_hint", sa.String(length=32), nullable=True),
        sa.Column("min_tier", sa.String(length=16), nullable=False, server_default="free"),
        sa.Column("credit_multiplier", sa.Float(), nullable=False, server_default="1"),
        sa.Column("input_usd_per_1m", sa.Float(), nullable=False, server_default="0"),
        sa.Column("output_usd_per_1m", sa.Float(), nullable=False, server_default="0"),
        sa.Column("supports_vision", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("supports_thinking", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("thinking_param_style", sa.String(length=16), nullable=False, server_default="auto"),
        sa.Column("supports_native_pdf", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("supports_tools", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("context_window", sa.Integer(), nullable=False, server_default="128000"),
        sa.Column("max_output_tokens", sa.Integer(), nullable=False, server_default="8192"),
        sa.Column(
            "system_roles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("is_user_selectable", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("desktop_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", name="uq_llm_models_slug"),
    )
    op.create_index("ix_llm_models_slug", "llm_models", ["slug"], unique=True)
    op.create_index("ix_llm_models_enabled_sort", "llm_models", ["is_enabled", "sort_order"])
    op.create_index("ix_llm_models_tier", "llm_models", ["min_tier"])

    op.add_column("desktop_llm_keys", sa.Column("encrypted_signing_secret", sa.Text(), nullable=True))
    op.add_column("refresh_tokens", sa.Column("encrypted_session_secret", sa.Text(), nullable=True))

    op.add_column("credit_ledger", sa.Column("raw_tokens", sa.BigInteger(), nullable=True))
    op.add_column("credit_ledger", sa.Column("multiplier", sa.Float(), nullable=False, server_default="1"))
    op.add_column("credit_ledger", sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("credit_ledger", sa.Column("model_slug", sa.String(length=64), nullable=True))

    op.add_column("run_telemetry", sa.Column("model_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("run_telemetry", sa.Column("credit_multiplier", sa.Float(), nullable=False, server_default="1"))

    op.add_column(
        "scheduled_tasks",
        sa.Column(
            "model_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("llm_models.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_scheduled_tasks_model_id", "scheduled_tasks", ["model_id"])


def downgrade() -> None:
    op.drop_index("ix_scheduled_tasks_model_id", table_name="scheduled_tasks")
    op.drop_column("scheduled_tasks", "model_id")

    op.drop_column("run_telemetry", "credit_multiplier")
    op.drop_column("run_telemetry", "model_id")

    op.drop_column("credit_ledger", "model_slug")
    op.drop_column("credit_ledger", "model_id")
    op.drop_column("credit_ledger", "multiplier")
    op.drop_column("credit_ledger", "raw_tokens")

    op.drop_column("refresh_tokens", "encrypted_session_secret")
    op.drop_column("desktop_llm_keys", "encrypted_signing_secret")

    op.drop_index("ix_llm_models_tier", table_name="llm_models")
    op.drop_index("ix_llm_models_enabled_sort", table_name="llm_models")
    op.drop_index("ix_llm_models_slug", table_name="llm_models")
    op.drop_table("llm_models")
