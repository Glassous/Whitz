"""Personal Agent upgrade: canvas, notes, feeds, notification channels, proactivity, and smart memory fields.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-17
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Smart memory columns on memory_entries
    op.add_column(
        "memory_entries",
        sa.Column("memory_type", sa.String(24), nullable=False, server_default="fact"),
    )
    op.add_column(
        "memory_entries",
        sa.Column("importance", sa.Integer(), nullable=False, server_default="3"),
    )
    op.add_column(
        "memory_entries",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "memory_entries",
        sa.Column("source_conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_memory_entries_expires_at", "memory_entries", ["expires_at"])

    # 2. Collaborative Generative Canvas
    op.create_table(
        "canvas_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False, server_default="未命名画布"),
        sa.Column("kind", sa.String(24), nullable=False, server_default="markdown"),
        sa.Column("language", sa.String(32), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_canvas_docs_user_conv", "canvas_documents", ["user_id", "conversation_id", "updated_at"])

    op.create_table(
        "canvas_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("canvas_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("canvas_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("author", sa.String(24), nullable=False, server_default="agent"),
        sa.Column("summary", sa.String(240), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_canvas_rev_canvas_ver", "canvas_revisions", ["canvas_id", "version"], unique=True)

    # 3. Personal Notes & Todos (whitz-notes MCP)
    op.create_table(
        "user_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="note"),
        sa.Column("title", sa.String(160), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_notes_user_kind_status", "user_notes", ["user_id", "kind", "status"])

    # 4. Personal RSS/Atom Feeds (whitz-feeds MCP)
    op.create_table(
        "user_feeds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False, server_default=""),
        sa.Column("url", sa.String(1024), nullable=False),
        sa.Column("category", sa.String(64), nullable=False, server_default="general"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_feeds_user_url", "user_feeds", ["user_id", "url"], unique=True)

    # 5. Notification Channels (whitz-notify MCP & Proactivity push, zero-OAuth)
    op.create_table(
        "user_notification_channels",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel_type", sa.String(24), nullable=False, server_default="webhook"),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("encrypted_config", sa.Text(), nullable=True),
        sa.Column("config_hint", sa.String(120), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_notify_channels_user", "user_notification_channels", ["user_id", "enabled"])

    # 6. Proactivity Settings & Events
    op.create_table(
        "user_proactive_settings",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("frequency", sa.String(16), nullable=False, server_default="medium"),
        sa.Column("quiet_hours_start", sa.String(8), nullable=False, server_default="23:00"),
        sa.Column("quiet_hours_end", sa.String(8), nullable=False, server_default="08:00"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Shanghai"),
        sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("min_interval_hours", sa.Integer(), nullable=False, server_default="4"),
        sa.Column(
            "topics",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text('\'["checkin", "todo_reminder", "feed_digest", "care_followup"]\'::jsonb'),
        ),
        sa.Column("push_channel_ids", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("last_proactive_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "proactive_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("topic", sa.String(32), nullable=False, server_default="checkin"),
        sa.Column("status", sa.String(24), nullable=False, server_default="sent"),
        sa.Column("summary", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_proactive_events_user_created", "proactive_events", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_proactive_events_user_created", table_name="proactive_events")
    op.drop_table("proactive_events")
    op.drop_table("user_proactive_settings")
    op.drop_index("ix_user_notify_channels_user", table_name="user_notification_channels")
    op.drop_table("user_notification_channels")
    op.drop_index("ix_user_feeds_user_url", table_name="user_feeds")
    op.drop_table("user_feeds")
    op.drop_index("ix_user_notes_user_kind_status", table_name="user_notes")
    op.drop_table("user_notes")
    op.drop_index("ix_canvas_rev_canvas_ver", table_name="canvas_revisions")
    op.drop_table("canvas_revisions")
    op.drop_index("ix_canvas_docs_user_conv", table_name="canvas_documents")
    op.drop_table("canvas_documents")
    op.drop_index("ix_memory_entries_expires_at", table_name="memory_entries")
    op.drop_column("memory_entries", "source_conversation_id")
    op.drop_column("memory_entries", "expires_at")
    op.drop_column("memory_entries", "importance")
    op.drop_column("memory_entries", "memory_type")
