"""add cached_tokens, currency, and cached_input_usd_per_1m for 3-part multi-currency billing

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "run_telemetry",
        sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "run_telemetry",
        sa.Column("cost_currency", sa.String(length=8), nullable=False, server_default="USD"),
    )
    op.add_column(
        "run_telemetry",
        sa.Column("estimated_cost", sa.Float(), nullable=False, server_default="0"),
    )
    op.execute(
        "UPDATE run_telemetry SET estimated_cost = estimated_cost_usd "
        "WHERE estimated_cost = 0 AND estimated_cost_usd <> 0"
    )

    op.add_column(
        "model_pricing",
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="USD"),
    )
    op.add_column(
        "model_pricing",
        sa.Column("cached_input_usd_per_1m", sa.Float(), nullable=False, server_default="0"),
    )

    op.add_column(
        "llm_models",
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="USD"),
    )
    op.add_column(
        "llm_models",
        sa.Column("cached_input_usd_per_1m", sa.Float(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("llm_models", "cached_input_usd_per_1m")
    op.drop_column("llm_models", "currency")
    op.drop_column("model_pricing", "cached_input_usd_per_1m")
    op.drop_column("model_pricing", "currency")
    op.drop_column("run_telemetry", "estimated_cost")
    op.drop_column("run_telemetry", "cost_currency")
    op.drop_column("run_telemetry", "cached_tokens")
