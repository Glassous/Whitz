"""Durable per-conversation interactive response queue."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "0035"
down_revision = "0034"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "interactive_actions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("conversation_id", UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reply_id", UUID(as_uuid=True), sa.ForeignKey("messages.id", ondelete="SET NULL")),
        sa.Column("revision", sa.String(20), nullable=True),
        sa.Column("values", JSONB, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.clock_timestamp(), nullable=False),
        sa.UniqueConstraint("message_id", "revision", name="uq_ui_submission"),
    )
    op.create_index("ix_ui_queue", "interactive_actions", ["status", "conversation_id", "created_at"])
    op.create_index("ix_interactive_actions_message_id", "interactive_actions", ["message_id"])


def downgrade():
    op.drop_table("interactive_actions")
