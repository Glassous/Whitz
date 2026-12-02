"""add pricing_mode and offpeak_discount_ratio for DeepSeek peak/off-peak pricing

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "model_pricing",
        sa.Column("pricing_mode", sa.String(length=24), nullable=False, server_default="standard"),
    )
    op.add_column(
        "model_pricing",
        sa.Column("offpeak_discount_ratio", sa.Float(), nullable=False, server_default="1"),
    )
    op.add_column(
        "llm_models",
        sa.Column("pricing_mode", sa.String(length=24), nullable=False, server_default="standard"),
    )
    op.add_column(
        "llm_models",
        sa.Column("offpeak_discount_ratio", sa.Float(), nullable=False, server_default="1"),
    )


def downgrade() -> None:
    op.drop_column("llm_models", "offpeak_discount_ratio")
    op.drop_column("llm_models", "pricing_mode")
    op.drop_column("model_pricing", "offpeak_discount_ratio")
    op.drop_column("model_pricing", "pricing_mode")
