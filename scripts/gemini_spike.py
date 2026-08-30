"""Check what Gemini accepts, and how long it takes.

Two questions this repo could not answer without a key:

1. Does Gemini accept a Pydantic discriminated union? That shape emits
   `oneOf` + `discriminator` + `$defs`, none of which the structured-output
   documentation confirms. The shipped interpreter uses a flat envelope to avoid
   the question; this tells you whether the richer shape is available.
2. How long does interpretation actually take? `TIMEOUT_SECONDS` is currently a
   round number. If real latency exceeds it, every request silently falls back
   to the deterministic classifier — which would undo the decision to run the
   model first.

    python scripts/gemini_spike.py
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path
from typing import Annotated, Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel, Field  # noqa: E402

from backend.analytics.spec import QuerySpec  # noqa: E402
from backend.config import Settings, load_env_file  # noqa: E402
from backend.orchestration.interpreter import (  # noqa: E402
    TIMEOUT_SECONDS,
    gemini_schema,
)
from backend.orchestration.plan import InterpretedRoute  # noqa: E402

QUESTIONS = [
    "Which carrier has the highest delay rate?",
    "Show delayed orders by week for the last 3 months",
    "Predict demand for CRAYON for the next 4 months",
]


class QueryRoute(BaseModel):
    route: Literal["query"]
    query: QuerySpec


class ForecastRoute(BaseModel):
    route: Literal["forecast"]
    target: str
    horizon: int = 4


Union = Annotated[QueryRoute | ForecastRoute, Field(discriminator="route")]


def main() -> int:
    load_env_file()
    settings = Settings.from_env()
    key = settings.gemini_api_key
    if not key:
        print("GEMINI_API_KEY is not set. Populate .env and re-run.", file=sys.stderr)
        return 1
    model = settings.gemini_model

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    system = "Route the logistics question into the schema. Do not answer it."

    def call(schema, question):
        started = time.perf_counter()
        response = client.models.generate_content(
            model=model,
            contents=question,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                temperature=0.0,
            ),
        )
        return time.perf_counter() - started, response.text

    print(f"model: {model}")
    print(f"fallback chain: {', '.join(settings.gemini_models)}\n")

    print("1. Flat envelope, sanitised (what ships)")
    timings = []
    for question in QUESTIONS:
        try:
            seconds, text = call(gemini_schema(InterpretedRoute), question)
            timings.append(seconds)
            print(f"   {seconds:5.2f}s  {question[:44]:44s} -> {(text or '')[:70]}")
        except Exception as exc:
            print(f"   FAILED   {question[:44]:44s} -> {type(exc).__name__}: {str(exc)[:90]}")

    print("\n2. Discriminated union (oneOf + discriminator + $defs)")
    try:
        seconds, text = call(Union, QUESTIONS[0])
        print(f"   ACCEPTED {seconds:5.2f}s -> {(text or '')[:90]}")
        print("   The richer shape works; plan.py could route on it directly.")
    except Exception as exc:
        print(f"   REJECTED {type(exc).__name__}: {str(exc)[:160]}")
        print("   The flat envelope was the right call; keep it.")

    if timings:
        worst = max(timings)
        print(
            f"\n3. Latency: median {statistics.median(timings):.2f}s, worst {worst:.2f}s "
            f"against TIMEOUT_SECONDS={TIMEOUT_SECONDS}"
        )
        if worst > TIMEOUT_SECONDS * 0.7:
            print("   Raise TIMEOUT_SECONDS: real calls are close to the limit, and every")
            print("   timeout silently demotes an answer to the deterministic classifier.")
        else:
            print("   Headroom looks adequate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
