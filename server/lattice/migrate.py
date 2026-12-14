"""Bring the database schema to Alembic head at startup.

- Empty database: ``alembic upgrade head`` builds it from migrations.
- Database created by the earlier ``create_all`` bootstrap (tables present, no
  ``alembic_version``): fill in any missing tables, then stamp head once, so
  future migrations apply normally.
- Already managed: ``alembic upgrade head``.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from . import config
from .db import Base, engine

SERVER_DIR = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    cfg = Config(str(SERVER_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", config.db_url())
    # Keep the app's logging configuration intact.
    cfg.attributes["configure_logger"] = False
    return cfg


def upgrade_to_head() -> None:
    from . import models  # noqa: F401  (register tables on Base.metadata)

    tables = set(inspect(engine).get_table_names())
    cfg = _alembic_config()
    if tables and "alembic_version" not in tables:
        Base.metadata.create_all(engine)
        command.stamp(cfg, "head")
    else:
        command.upgrade(cfg, "head")
