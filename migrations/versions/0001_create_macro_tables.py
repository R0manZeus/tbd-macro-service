"""Create Macro-owned history and transactional event outbox.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "macro_scores",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("source_date", sa.Date(), nullable=False),
        sa.Column("cpi", sa.Numeric(18, 8)),
        sa.Column("core_cpi", sa.Numeric(18, 8)),
        sa.Column("cad_cpi_trim", sa.Numeric(18, 8)),
        sa.Column("cad_cpi_median", sa.Numeric(18, 8)),
        sa.Column("cad_cpi_common", sa.Numeric(18, 8)),
        sa.Column("gdp_growth", sa.Numeric(18, 8)),
        sa.Column("unemployment", sa.Numeric(18, 8)),
        sa.Column("inflation_score", sa.Numeric(12, 2), nullable=False),
        sa.Column("core_inflation_score", sa.Numeric(12, 2), nullable=False),
        sa.Column("inflation_signal", sa.Numeric(12, 2), nullable=False),
        sa.Column("inflation_divergence", sa.Numeric(12, 2)),
        sa.Column("unemployment_score", sa.Numeric(12, 2), nullable=False),
        sa.Column("growth_score", sa.Numeric(12, 2), nullable=False),
        sa.Column("overall_macro_score", sa.Numeric(12, 2), nullable=False),
        sa.Column("macro_driver", sa.String(240), nullable=False, server_default="macro conditions change"),
        sa.Column("real_yield_10y", sa.Numeric(18, 8)),
        sa.Column("observation_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("currency", "source_date", name="uq_macro_currency_source_date"),
    )
    op.create_index("ix_macro_scores_currency", "macro_scores", ["currency"])
    op.create_index("ix_macro_scores_source_date", "macro_scores", ["source_date"])
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(36), nullable=False, unique=True),
        sa.Column("event_type", sa.String(160), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])


def downgrade() -> None:
    op.drop_index("ix_outbox_events_status", table_name="outbox_events")
    op.drop_table("outbox_events")
    op.drop_index("ix_macro_scores_source_date", table_name="macro_scores")
    op.drop_index("ix_macro_scores_currency", table_name="macro_scores")
    op.drop_table("macro_scores")
