"""add image_models, image_generation_logs, and user preferred_image_model_id

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "image_models",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(300), nullable=False, server_default=""),
        sa.Column("provider_name", sa.String(80), nullable=False, server_default=""),
        sa.Column("icon", sa.String(64), nullable=False, server_default=""),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("upstream_model", sa.String(160), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("api_key_hint", sa.String(32), nullable=True),
        sa.Column("min_tier", sa.String(16), nullable=False, server_default="free"),
        sa.Column("credits_per_image", sa.Float(), nullable=False, server_default="5"),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("price_per_image", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "supported_ratios",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("""'["1:1","3:4","4:3","9:16","16:9"]'::jsonb"""),
        ),
        sa.Column(
            "size_map",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text(
                """'{"1:1":"1024x1024","3:4":"1024x1365","4:3":"1365x1024","9:16":"1024x1792","16:9":"1792x1024"}'::jsonb"""
            ),
        ),
        sa.Column("supports_edits", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "extra_params",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_user_selectable", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_image_models_slug", "image_models", ["slug"], unique=True)
    op.create_index("ix_image_models_enabled_sort", "image_models", ["is_enabled", "sort_order"])
    op.create_index("ix_image_models_tier", "image_models", ["min_tier"])

    op.add_column(
        "users",
        sa.Column(
            "preferred_image_model_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("image_models.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.create_table(
        "image_generation_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "image_model_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("image_models.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversation_files.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("model_slug", sa.String(64), nullable=False, server_default=""),
        sa.Column("mode", sa.String(16), nullable=False, server_default="generate"),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("aspect_ratio", sa.String(16), nullable=False, server_default="1:1"),
        sa.Column("size", sa.String(32), nullable=False, server_default="1024x1024"),
        sa.Column("credits_charged", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost_currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("cost_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_image_gen_logs_user_created", "image_generation_logs", ["user_id", "created_at"])
    op.create_index("ix_image_gen_logs_created", "image_generation_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_image_gen_logs_created", table_name="image_generation_logs")
    op.drop_index("ix_image_gen_logs_user_created", table_name="image_generation_logs")
    op.drop_table("image_generation_logs")
    op.drop_column("users", "preferred_image_model_id")
    op.drop_index("ix_image_models_tier", table_name="image_models")
    op.drop_index("ix_image_models_enabled_sort", table_name="image_models")
    op.drop_index("ix_image_models_slug", table_name="image_models")
    op.drop_table("image_models")
