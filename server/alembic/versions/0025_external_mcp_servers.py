"""add user_mcp_servers for per-user remote MCP integrations

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_mcp_servers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("slug", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("transport", sa.String(length=24), nullable=False, server_default="streamable_http"),
        sa.Column("url", sa.String(length=1024), nullable=False),
        sa.Column("auth_type", sa.String(length=24), nullable=False, server_default="none"),
        sa.Column("encrypted_credentials", sa.Text(), nullable=True),
        sa.Column("credential_hint", sa.String(length=120), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "cached_tools_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "disabled_tools_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "hitl_tools_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("last_status", sa.String(length=24), nullable=False, server_default="configured"),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "slug", name="uq_user_mcp_servers_user_slug"),
    )
    op.create_index("ix_user_mcp_servers_user_id", "user_mcp_servers", ["user_id"])
    op.create_index("ix_user_mcp_servers_user_enabled", "user_mcp_servers", ["user_id", "enabled"])


def downgrade() -> None:
    op.drop_index("ix_user_mcp_servers_user_enabled", table_name="user_mcp_servers")
    op.drop_index("ix_user_mcp_servers_user_id", table_name="user_mcp_servers")
    op.drop_table("user_mcp_servers")
