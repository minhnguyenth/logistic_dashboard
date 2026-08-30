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


from backend.config import load_env_file  # noqa: E402


def test_loads_values_from_an_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\n\nDATABASE_URL="postgresql://from-file/db"\n')
    monkeypatch.delenv("DATABASE_URL", raising=False)

    load_env_file(env_file)

    assert Settings.from_env().database_url == "postgresql://from-file/db"


def test_does_not_override_a_variable_already_in_the_environment(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql://from-file/db\n")
    monkeypatch.setenv("DATABASE_URL", "postgresql://from-shell/db")

    load_env_file(env_file)

    assert Settings.from_env().database_url == "postgresql://from-shell/db"


def test_is_a_no_op_when_the_file_does_not_exist(tmp_path):
    load_env_file(tmp_path / "absent")


def test_keeps_ampersands_in_connection_strings_intact(tmp_path, monkeypatch):
    # Neon URLs carry `&channel_binding=require`; an unquoted shell export
    # would split on the `&` and background the command.
    url = "postgresql://u:p@h/db?sslmode=require&channel_binding=require"
    (tmp_path / ".env").write_text(f"DATABASE_URL={url}\n")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    load_env_file(tmp_path / ".env")

    assert Settings.from_env().database_url == url


def test_gemini_model_defaults_when_unset(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_MODELS", raising=False)

    settings = Settings.from_env()

    assert settings.gemini_model == "gemini-3.7-flash"
    assert settings.gemini_models == (
        "gemini-3.7-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
    )


def test_gemini_models_can_be_overridden_without_a_code_change(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_MODELS", "gemini-a, gemini-b")

    settings = Settings.from_env()

    assert settings.gemini_model == "gemini-a"
    assert settings.gemini_models == ("gemini-a", "gemini-b")


def test_legacy_gemini_model_is_only_an_extra_candidate(monkeypatch):
    monkeypatch.delenv("GEMINI_MODELS", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4.0-flash")

    settings = Settings.from_env()

    assert settings.gemini_model == "gemini-3.7-flash"
    assert settings.gemini_models[-1] == "gemini-4.0-flash"
