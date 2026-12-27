"""initial schema: instruments, datasets, price bars, actions, issues, failures

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    # schema_info may already exist on servers set up in Phase 1 (create_all).
    if "schema_info" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "schema_info",
            sa.Column("key", sa.String(64), primary_key=True),
            sa.Column("value", sa.String(256), nullable=False),
            sa.Column("updated_at", TS, nullable=False),
        )
    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("asset_type", sa.String(16), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False),
    )
    op.create_table(
        "datasets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id"), nullable=False, index=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("frequency", sa.String(8), nullable=False),
        sa.Column("retrieved_at", TS, nullable=False),
        sa.Column("first_obs", sa.Date),
        sa.Column("last_obs", sa.Date),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("raw_path", sa.String(512), nullable=False),
        sa.Column("limitations", sa.Text, nullable=False),
    )
    op.create_table(
        "price_bars",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("dataset_id", sa.Integer, sa.ForeignKey("datasets.id"), nullable=False, index=True),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id"), nullable=False, index=True),
        sa.Column("bar_date", sa.Date, nullable=False),
        *[sa.Column(c, sa.Double) for c in ("open", "high", "low", "close", "adj_close", "volume")],
        sa.UniqueConstraint("dataset_id", "bar_date"),
    )
    op.create_table(
        "corporate_actions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("dataset_id", sa.Integer, sa.ForeignKey("datasets.id"), nullable=False, index=True),
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id"), nullable=False, index=True),
        sa.Column("action_date", sa.Date, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("value", sa.Double, nullable=False),
    )
    op.create_table(
        "validation_issues",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("dataset_id", sa.Integer, sa.ForeignKey("datasets.id"), nullable=False, index=True),
        sa.Column("bar_date", sa.Date),
        sa.Column("check", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text, nullable=False),
    )
    op.create_table(
        "collection_failures",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("occurred_at", TS, nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("error", sa.Text, nullable=False),
    )


def downgrade() -> None:
    for t in ("collection_failures", "validation_issues", "corporate_actions",
              "price_bars", "datasets", "instruments"):
        op.drop_table(t)  # schema_info intentionally kept (created in Phase 1)
