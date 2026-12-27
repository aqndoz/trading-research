from alembic import context
from sqlalchemy import create_engine

from tradingresearch.config import load_settings
from tradingresearch.schema import Base

target_metadata = Base.metadata


def run() -> None:
    conn = context.config.attributes.get("connection")
    if conn is None:  # `alembic` CLI use: build engine from env settings
        conn = create_engine(load_settings().database_url).connect()
    context.configure(connection=conn, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


run()
