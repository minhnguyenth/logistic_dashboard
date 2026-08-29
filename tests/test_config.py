from backend.config import Settings


def test_reads_database_url_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pw@host/db")

    assert Settings.from_env().database_url == "postgresql://user:pw@host/db"


def test_database_url_is_none_when_unset(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert Settings.from_env().database_url is None


def test_reads_gemini_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    assert Settings.from_env().gemini_api_key == "test-key"
