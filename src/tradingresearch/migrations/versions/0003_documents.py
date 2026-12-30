"""documents: filings now, announcements and news later

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("event_codes", sa.String(128), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("published_on", sa.Date, nullable=False),
        sa.Column("source_timestamp", sa.String(40), nullable=False),
        sa.Column("available_at", TS, nullable=False, index=True),
        sa.Column("retrieved_at", TS, nullable=False),
        sa.Column("reliability", sa.String(32), nullable=False),
        sa.Column("raw_path", sa.String(512), nullable=False),
        sa.UniqueConstraint("source", "symbol", "external_id"),
    )


def downgrade() -> None:
    op.drop_table("documents")
