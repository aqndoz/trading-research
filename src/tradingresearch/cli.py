"""`tr-check`: verifies the environment on either machine."""
from __future__ import annotations

import argparse
import logging
import sys

from .config import load_settings
from .db import check_connection, get_schema_version, init_db, make_engine


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Environment/database health check")
    p.add_argument("--init-db", action="store_true", help="create foundation tables (idempotent)")
    p.add_argument("--env-file", default=None)
    args = p.parse_args(argv)

    s = load_settings(args.env_file)
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("tr-check")
    log.info("env=%s data_dir=%s", s.env, s.data_dir)
    try:
        engine = make_engine(s)
        log.info("database: %s", check_connection(engine))
        if args.init_db:
            init_db(engine)
        log.info("schema_version: %s", get_schema_version(engine))
    except Exception as e:  # report cleanly; password is never logged
        log.error("database check failed: %s", type(e).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
