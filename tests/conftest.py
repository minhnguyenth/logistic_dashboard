"""Shared fixtures.

Database tests run against Neon (or any PostgreSQL named by TEST_DATABASE_URL)
and skip cleanly when no URL is available, so a fresh clone still runs the
suite. There is no local container path.
"""

import os

import psycopg
import pytest

from backend.config import load_env_file
from scripts.seed_db import apply_schema, load_rows, seed

load_env_file()


def _skip_unless_reachable(url: str, label: str) -> str:
    try:
        with psycopg.connect(url, connect_timeout=10):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"{label} is set but unreachable ({exc.__class__.__name__})")
    return url


@pytest.fixture(scope="session")
def database_url() -> str:
    """Writable URL used for schema and seeding.

    Never the pooled endpoint: applying the schema needs session-level DDL that
    PgBouncer's transaction pooling does not support.
    """
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_DIRECT_URL")
    if not url:
        pytest.skip("set TEST_DATABASE_URL or DATABASE_DIRECT_URL to run database tests")
    return _skip_unless_reachable(url, "TEST_DATABASE_URL/DATABASE_DIRECT_URL")


@pytest.fixture(scope="session")
def pooled_url() -> str:
    """Pooled endpoint, for behaviour that only differs behind PgBouncer."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("set DATABASE_URL (pooled) to exercise pooled-endpoint behaviour")
    return _skip_unless_reachable(url, "DATABASE_URL")


@pytest.fixture(scope="session")
def seeded_database(database_url: str) -> str:
    with psycopg.connect(database_url) as connection:
        apply_schema(connection)
        seed(connection, load_rows())
        connection.commit()
    return database_url


@pytest.fixture(scope="session")
def db(seeded_database: str):
    """One reusable read connection.

    Neon is remote: opening a connection per assertion costs seconds of TLS
    handshake. Autocommit so no transaction is held open across the session.
    """
    with psycopg.connect(seeded_database) as connection:
        connection.autocommit = True
        yield connection
