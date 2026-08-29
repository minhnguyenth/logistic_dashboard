"""Which environment variable each connection helper reads.

The split matters: the runtime URL points at a pooled endpoint, the direct URL
does not, and using the wrong one exhausts connections under concurrency.
"""

import pytest

from backend.db import DatabaseNotConfigured, admin_connection, runtime_connection


def test_runtime_connection_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(DatabaseNotConfigured, match="DATABASE_URL"):
        with runtime_connection():
            pass


def test_runtime_connection_does_not_fall_back_to_the_direct_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_DIRECT_URL", "postgresql://user:pw@direct/db")

    with pytest.raises(DatabaseNotConfigured, match="DATABASE_URL"):
        with runtime_connection():
            pass


def test_admin_connection_requires_the_direct_url(monkeypatch):
    monkeypatch.delenv("DATABASE_DIRECT_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@pooled/db")

    with pytest.raises(DatabaseNotConfigured, match="DATABASE_DIRECT_URL"):
        with admin_connection():
            pass


def test_runtime_connection_sends_no_server_startup_options(monkeypatch):
    """PgBouncer rejects startup parameters outright.

    Neon's pooled endpoint answers `options=-c default_transaction_read_only=on`
    with "unsupported startup parameter in options", so every runtime connection
    fails in production while passing against a direct local PostgreSQL.
    """
    captured = {}

    class FakeConnection:
        read_only = False

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_connect(conninfo, **kwargs):
        captured.update(kwargs)
        return FakeConnection()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@pooled/db")
    monkeypatch.setattr("backend.db.psycopg.connect", fake_connect)

    with runtime_connection():
        pass

    assert "options" not in captured


def test_runtime_connection_marks_the_transaction_read_only(monkeypatch):
    class FakeConnection:
        read_only = False

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    connection = FakeConnection()
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@pooled/db")
    monkeypatch.setattr("backend.db.psycopg.connect", lambda *a, **k: connection)

    with runtime_connection():
        pass

    assert connection.read_only is True
