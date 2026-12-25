"""The database schema (spec B2): migrations apply on an empty database and roll back cleanly,
and the spatial index the map query relies on exists."""

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from .conftest import BACKEND

SPEC_TABLES = {"events", "venues", "source_mentions", "users", "signals", "raw_posts", "sources", "flags", "otp_codes"}


def alembic_config():
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    cfg.attributes["database_url"] = os.environ["DATABASE_URL"]
    return cfg


def test_every_table_in_the_spec_exists(engine):
    assert SPEC_TABLES <= set(inspect(engine).get_table_names())


def test_venues_have_a_spatial_index(engine):
    with engine.begin() as conn:
        indexes = conn.execute(text("SELECT indexdef FROM pg_indexes WHERE tablename = 'venues'")).scalars().all()
    assert any("USING gist (location)" in i for i in indexes)


def test_migrations_roll_back_and_apply_again(engine):
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    assert not (SPEC_TABLES & set(inspect(engine).get_table_names()))
    command.upgrade(cfg, "head")
    assert SPEC_TABLES <= set(inspect(engine).get_table_names())
