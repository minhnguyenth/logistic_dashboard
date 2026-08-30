"""Runtime configuration, read from the environment.

Every value is optional so the app boots without a database or an LLM key.
Ticket 1 needs neither; later tickets fail loudly at the point of use instead
of preventing the service from starting.
"""

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_GEMINI_MODELS = (
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
)
DEFAULT_GEMINI_MODEL = DEFAULT_GEMINI_MODELS[0]


def _gemini_models_from_env() -> tuple[str, ...]:
    """Ordered model fallback chain.

    `GEMINI_MODELS` is the explicit override. The old single `GEMINI_MODEL`
    variable is kept only as an extra candidate, so a stale deployment value of
    `gemini-3.6-flash` cannot keep the exhausted model ahead of the chain.
    """
    configured = os.environ.get("GEMINI_MODELS")
    if configured:
        models = tuple(
            model.strip() for model in configured.split(",") if model.strip()
        )
        return models or DEFAULT_GEMINI_MODELS

    extra = os.environ.get("GEMINI_MODEL")
    if not extra:
        return DEFAULT_GEMINI_MODELS

    extra = extra.strip()
    return (
        *DEFAULT_GEMINI_MODELS,
        *(model for model in (extra,) if model and model not in DEFAULT_GEMINI_MODELS),
    )


@dataclass(frozen=True)
class Settings:
    database_url: str | None = None
    database_direct_url: str | None = None
    gemini_api_key: str | None = None
    #: Ordered fallback chain because model quotas are per model. The app tries
    #: the first model, then advances only when the API reports rate limiting.
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_models: tuple[str, ...] = DEFAULT_GEMINI_MODELS

    @staticmethod
    def from_env() -> "Settings":
        models = _gemini_models_from_env()
        return Settings(
            database_url=os.environ.get("DATABASE_URL"),
            database_direct_url=os.environ.get("DATABASE_DIRECT_URL"),
            gemini_api_key=os.environ.get("GEMINI_API_KEY"),
            gemini_model=models[0],
            gemini_models=models,
        )


def load_env_file(path: str | Path = ".env") -> None:
    """Populate the environment from a KEY=VALUE file, if one exists.

    Deliberately hand-rolled rather than a dependency: values are taken
    verbatim, so a Neon connection string containing `&channel_binding=require`
    survives intact. An unquoted shell `export` of the same string splits on the
    `&` and backgrounds the command.

    Existing environment variables always win, so the shell and the deployment
    platform override the file rather than the other way round.
    """
    file = Path(path)
    if not file.is_file():
        return

    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
