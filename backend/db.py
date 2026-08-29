"""Database connections.

Two endpoints, deliberately not interchangeable:

* `DATABASE_URL` — pooled, used to serve requests. Each serverless invocation
  opens its own connection, so the direct endpoint's ceiling is reached quickly
  under concurrency.
* `DATABASE_DIRECT_URL` — direct, used for schema and seeding. Transaction
  pooling does not support every session-level DDL feature.

Runtime transactions are marked read-only, so the dataset is read-only by
enforcement rather than by convention. This is set per transaction, NOT via
connection startup options: Neon's pooled endpoint is PgBouncer in transaction
mode and rejects startup parameters outright ("unsupported startup parameter in
options"), which a direct local PostgreSQL accepts happily.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg


class DatabaseNotConfigured(RuntimeError):
    pass


def _require(variable: str) -> str:
    url = os.environ.get(variable)
    if not url:
        raise DatabaseNotConfigured(
            f"{variable} is not set. Copy .env.example to .env and fill it in."
        )
    return url


@contextmanager
def runtime_connection() -> Iterator[psycopg.Connection]:
    """Read-only connection for serving requests. Writes are rejected by the server."""
    with psycopg.connect(_require("DATABASE_URL")) as connection:
        connection.read_only = True
        yield connection


@contextmanager
def admin_connection() -> Iterator[psycopg.Connection]:
    """Writable connection for schema changes and seeding. Not used at runtime."""
    with psycopg.connect(_require("DATABASE_DIRECT_URL")) as connection:
        yield connection
