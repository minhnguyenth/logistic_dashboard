"""Runtime configuration, read from the environment.

Every value is optional so the app boots without a database or an LLM key.
Ticket 1 needs neither; later tickets fail loudly at the point of use instead
of preventing the service from starting.
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str | None = None
    database_direct_url: str | None = None
    gemini_api_key: str | None = None

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            database_url=os.environ.get("DATABASE_URL"),
            database_direct_url=os.environ.get("DATABASE_DIRECT_URL"),
            gemini_api_key=os.environ.get("GEMINI_API_KEY"),
        )
