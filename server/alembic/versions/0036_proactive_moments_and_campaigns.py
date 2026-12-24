"""Add proactive global config, triggers/campaigns, push tokens, and event tracking fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0036"
down_revision = "0035"
branch_labels = depends_on = None


def upgrade() -> None:
    op.create_table(
        "proactive_global_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("image_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("default_weekly_limit", sa.Integer(), nullable=False, server_default=sa.text("2")),
        sa.Column("monthly_global_budget_usd", sa.Float(), nullable=False, server_default=sa.text("20.0")),
        sa.Column("monthly_global_budget_cny", sa.Float(), nullable=False, server_default=sa.text("140.0")),
        sa.Column("monthly_user_budget_usd", sa.Float(), nullable=False, server_default=sa.text("1.0")),
        sa.Column("monthly_user_budget_cny", sa.Float(), nullable=False, server_default=sa.text("7.0")),
        sa.Column(
            "image_model_id",
            UUID(as_uuid=True),
            sa.ForeignKey("image_models.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("max_images_per_tick", sa.Integer(), nullable=False, server_default=sa.text("4")),
        sa.Column(
            "updated_by",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "proactive_triggers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(24), nullable=False, server_default="festival"),
        sa.Column("trigger_type", sa.String(24), nullable=False, server_default="solar"),
        sa.Column("calendar_rule", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("date_overrides", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("schedule_date", sa.Date(), nullable=True),
        sa.Column("theme", sa.String(32), nullable=False, server_default="campaign_brand"),
        sa.Column("emoji", sa.String(16), nullable=False, server_default="✨"),
        sa.Column("badge_text", sa.String(32), nullable=False, server_default="专属彩蛋"),
        sa.Column("send_window_start", sa.String(8), nullable=False, server_default="09:00"),
        sa.Column("send_window_end", sa.String(8), nullable=False, server_default="21:00"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allow_image", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("image_min_tier", sa.String(16), nullable=False, server_default="pro"),
        sa.Column("llm_min_tier", sa.String(16), nullable=False, server_default="plus"),
        sa.Column("avatar_blend_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("templates", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("llm_prompt_hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_prompt_template", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "target_tiers",
            JSONB(),
            nullable=False,
            server_default=sa.text('\'["free", "plus", "pro"]\'::jsonb'),
        ),
        sa.Column("target_user_ids", JSONB(), nullable=True),
        sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_proactive_triggers_enabled_cat", "proactive_triggers", ["enabled", "category"])

    op.add_column(
        "user_proactive_settings",
        sa.Column(
            "categories",
            JSONB(),
            nullable=False,
            server_default=sa.text(
                '\'{"festival": true, "milestone": true, "reactivation": false, "campaign": true, "checkin": true}\'::jsonb'
            ),
        ),
    )
    op.add_column(
        "user_proactive_settings",
        sa.Column("weekly_campaign_limit", sa.Integer(), nullable=False, server_default=sa.text("2")),
    )
    op.add_column(
        "user_proactive_settings",
        sa.Column("avatar_blend_consent", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    op.add_column(
        "proactive_events",
        sa.Column(
            "trigger_id",
            UUID(as_uuid=True),
            sa.ForeignKey("proactive_triggers.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("proactive_events", sa.Column("period", sa.String(64), nullable=True))
    op.add_column("proactive_events", sa.Column("tier", sa.String(16), nullable=True))
    op.add_column("proactive_events", sa.Column("variant_key", sa.String(32), nullable=True))
    op.add_column(
        "proactive_events",
        sa.Column(
            "image_file_id",
            UUID(as_uuid=True),
            sa.ForeignKey("conversation_files.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "proactive_events",
        sa.Column("avatar_blended", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("proactive_events", sa.Column("degraded_reason", sa.String(64), nullable=True))
    op.add_column("proactive_events", sa.Column("cost_currency", sa.String(8), nullable=True))
    op.add_column(
        "proactive_events",
        sa.Column("cost_amount", sa.Float(), nullable=False, server_default=sa.text("0.0")),
    )
    op.add_column("proactive_events", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("proactive_events", sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("proactive_events", sa.Column("opted_out_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_proactive_events_idempotent",
        "proactive_events",
        ["user_id", "trigger_id", "period"],
        unique=True,
        postgresql_where=sa.text("trigger_id IS NOT NULL AND period IS NOT NULL"),
    )
    op.create_index("ix_proactive_events_trigger_created", "proactive_events", ["trigger_id", "created_at"])
    op.create_index("ix_proactive_events_unread", "proactive_events", ["user_id", "opened_at"])

    op.create_table(
        "user_push_tokens",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(16), nullable=False, server_default="android"),
        sa.Column("token", sa.String(512), nullable=False),
        sa.Column("device_label", sa.String(80), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("platform", "token", name="uq_user_push_tokens_platform_token"),
    )
    op.create_index("ix_user_push_tokens_user_enabled", "user_push_tokens", ["user_id", "enabled"])


def downgrade() -> None:
    op.drop_index("ix_user_push_tokens_user_enabled", table_name="user_push_tokens")
    op.drop_table("user_push_tokens")

    op.drop_index("ix_proactive_events_unread", table_name="proactive_events")
    op.drop_index("ix_proactive_events_trigger_created", table_name="proactive_events")
    op.drop_index("uq_proactive_events_idempotent", table_name="proactive_events")
    for col in (
        "opted_out_at",
        "replied_at",
        "opened_at",
        "cost_amount",
        "cost_currency",
        "degraded_reason",
        "avatar_blended",
        "image_file_id",
        "variant_key",
        "tier",
        "period",
        "trigger_id",
    ):
        op.drop_column("proactive_events", col)

    op.drop_column("user_proactive_settings", "avatar_blend_consent")
    op.drop_column("user_proactive_settings", "weekly_campaign_limit")
    op.drop_column("user_proactive_settings", "categories")

    op.drop_index("ix_proactive_triggers_enabled_cat", table_name="proactive_triggers")
    op.drop_table("proactive_triggers")
    op.drop_table("proactive_global_config")
