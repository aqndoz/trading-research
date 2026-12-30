"""point-in-time economic data

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "economic_datasets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("series", sa.String(32), nullable=False, index=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("retrieved_at", TS, nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("raw_path", sa.String(512), nullable=False),
        sa.Column("limitations", sa.Text, nullable=False),
    )
    op.create_table(
        "economic_values",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("dataset_id", sa.Integer, sa.ForeignKey("economic_datasets.id"),
                  nullable=False, index=True),
        sa.Column("period", sa.Date, nullable=False),
        sa.Column("vintage", sa.String(32), nullable=False),
        sa.Column("available_at", TS, nullable=False),
        sa.Column("value", sa.Double),
        sa.UniqueConstraint("dataset_id", "period", "vintage"),
    )


def downgrade() -> None:
    op.drop_table("economic_values")
    op.drop_table("economic_datasets")
