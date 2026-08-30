"""Gemini interpretation.

The model is reached through a narrow protocol rather than the SDK directly, so
every failure mode — no key, timeout, unparseable output, a shape that does not
validate — is a typed error the service can turn into a fallback or an honest
"unavailable". Tests exercise all of them without a network call.

The response schema is `InterpretedRoute`: flat, enum-typed, `extra="forbid"`.
The model cannot name a metric that does not exist, and has no field that could
carry SQL.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from backend.analytics.timewindow import DatasetBounds
from backend.orchestration.context import build_system_prompt
from backend.orchestration.plan import InterpretedRoute

from backend.config import DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_MODELS

MODEL = DEFAULT_GEMINI_MODEL

#: Latency is highly variable, so this is set for the tail rather than the
#: middle. Observed across runs: most calls land in 2-4s, but individual calls
#: reached 22s, 29s and 43s with no obvious pattern. A timeout near the median
#: would demote those to the deterministic classifier, quietly undoing the
#: decision to let the model run first — so the limit is generous and the cost
#: of a slow call is a slow answer, not a silently degraded one.
#: `scripts/gemini_spike.py` re-measures; Vercel's function limit is far above
#: this, so the ceiling is user patience, not the platform.
TIMEOUT_SECONDS = 45.0
MAX_QUESTION_CHARS = 500
#: The envelope is a few dozen fields of enums and short strings. Capping output
#: bounds both cost and the time a hung generation can burn.
MAX_OUTPUT_TOKENS = 512

#: JSON Schema keywords Gemini's `response_schema` rejects. `additionalProperties`
#: is the important one: Pydantic emits it for `extra="forbid"`, and sending it
#: fails the whole request with a 400. Forbidding extras still holds where it
#: matters — validating the *response* — because that happens locally.
UNSUPPORTED_SCHEMA_KEYS = frozenset(
    {"additionalProperties", "$defs", "title", "default", "examples",
     "exclusiveMinimum", "exclusiveMaximum"}
)


def gemini_schema(model: type[BaseModel]) -> dict[str, Any]:
    """A Pydantic schema Gemini will actually accept.

    Inlines `$ref`s (the API does not resolve external `$defs`) and strips the
    keywords it rejects.
    """
    schema = model.model_json_schema()
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return walk(deepcopy(defs[node["$ref"].rsplit("/", 1)[-1]]))
        return {key: walk(value) for key, value in node.items() if key not in UNSUPPORTED_SCHEMA_KEYS}

    return walk({k: v for k, v in schema.items() if k != "$defs"})


class InterpreterError(RuntimeError):
    """Base for every reason interpretation did not produce a usable envelope."""


class InterpreterUnavailable(InterpreterError):
    """No API key, or the model could not be reached at all."""


class InterpreterTimeout(InterpreterError):
    pass


class InterpreterRateLimited(InterpreterError):
    """Quota exhausted. The key is fine; there are no requests left."""


class InterpreterRejected(InterpreterError):
    """The API refused the request itself — a bad schema or a retired model.

    Distinct from being unable to reach the API: this one means the contract is
    broken and no amount of retrying will help.
    """


class InterpreterInvalidOutput(InterpreterError):
    """Returned something, but not a valid envelope."""


class QuestionTooLong(ValueError):
    pass


class ModelClient(Protocol):
    """What orchestration needs from a model. Deliberately one method."""

    def generate_json(self, *, system: str, question: str) -> str: ...


class GeminiClient:
    """Thin adapter over google-genai."""

    def __init__(self, api_key: str, model: str | tuple[str, ...] = MODEL) -> None:
        from google import genai

        self._genai = genai
        self._client = genai.Client(api_key=api_key)
        self._models = (model,) if isinstance(model, str) else model

    def generate_json(self, *, system: str, question: str) -> str:
        from google.genai import types

        # Reasons to try the next model rather than give up: this one is out of
        # quota, or this one no longer exists.
        last_skippable: Exception | None = None
        for model in self._models:
            try:
                response = self._client.models.generate_content(
                    model=model,
                    contents=question,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_schema=gemini_schema(InterpretedRoute),
                        max_output_tokens=MAX_OUTPUT_TOKENS,
                        temperature=0.0,
                        # Routing is classification, not a reasoning task. Left
                        # at the default, thinking roughly doubled latency.
                        thinking_config=types.ThinkingConfig(thinking_level="low"),
                        http_options=types.HttpOptions(
                            timeout=int(TIMEOUT_SECONDS * 1000)
                        ),
                    ),
                )
                return response.text or ""
            except Exception as exc:
                # Out of quota, gone, or too slow: all three are about *this*
                # model, and the next one may be none of those. Measured, an
                # exhausted model rejects in ~0.2s and the next healthy one
                # answers in ~1.5s, so advancing is close to free.
                if _is_rate_limit(exc) or _is_missing_model(exc) or _is_timeout(exc):
                    last_skippable = exc
                    continue
                raise

        if last_skippable is not None:
            models = ", ".join(self._models)
            if _is_rate_limit(last_skippable):
                raise InterpreterRateLimited(
                    f"All Gemini models exhausted or rate-limited: {models}"
                ) from last_skippable
            if _is_timeout(last_skippable):
                raise InterpreterTimeout(
                    f"Every Gemini model timed out: {models}"
                ) from last_skippable
            raise InterpreterRejected(
                f"No configured Gemini model is available: {models}"
            ) from last_skippable
        raise InterpreterUnavailable("No Gemini models are configured.")


def _is_rate_limit(exc: Exception) -> bool:
    message = str(exc).lower()
    return "resource_exhausted" in message or "429" in message or "quota" in message


def _is_timeout(exc: Exception) -> bool:
    message = str(exc).lower()
    return isinstance(exc, TimeoutError) or "timeout" in message or "deadline" in message


def _is_missing_model(exc: Exception) -> bool:
    """Whether the failure is about *this* model rather than the request.

    A retired or unavailable model is the chain's whole reason for existing:
    `gemini-2.5-flash` was current when this code was written and closed to new
    users by the time it first ran. A 400, by contrast, means the request itself
    is malformed and would fail identically on every model, so it fails fast.
    """
    message = str(exc).lower()
    return "404" in message or "not_found" in message or "no longer available" in message


def build_client(
    api_key: str | None, model: str | tuple[str, ...] = DEFAULT_GEMINI_MODELS
) -> ModelClient | None:
    return GeminiClient(api_key, model) if api_key else None


def interpret(
    question: str,
    *,
    bounds: DatasetBounds,
    filter_values: dict[str, list[str]],
    client: ModelClient | None,
) -> InterpretedRoute:
    """Ask the model to route one question. Raises on every failure mode."""
    if len(question) > MAX_QUESTION_CHARS:
        raise QuestionTooLong(
            f"Questions are limited to {MAX_QUESTION_CHARS} characters; got {len(question)}."
        )
    if client is None:
        raise InterpreterUnavailable("No Gemini API key is configured.")

    system = build_system_prompt(bounds, filter_values)

    try:
        raw = client.generate_json(system=system, question=question)
    except TimeoutError as exc:
        raise InterpreterTimeout(str(exc)) from exc
    except InterpreterError:
        raise
    except Exception as exc:  # SDK and transport errors are not a stable type
        message = str(exc).lower()
        if "timeout" in message or "deadline" in message:
            raise InterpreterTimeout(str(exc)) from exc
        if _is_rate_limit(exc):
            raise InterpreterRateLimited(str(exc)) from exc
        if any(token in message for token in ("400", "404", "invalid_argument", "not_found")):
            raise InterpreterRejected(str(exc)) from exc
        raise InterpreterUnavailable(str(exc)) from exc

    if not raw.strip():
        raise InterpreterInvalidOutput("The model returned an empty response.")

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InterpreterInvalidOutput(f"The model returned non-JSON output: {exc}") from exc

    try:
        return InterpretedRoute.model_validate(payload)
    except ValidationError as exc:
        # Includes an invented metric, an unknown dimension, or any extra field
        # — `extra="forbid"` means a smuggled `sql` key fails here.
        raise InterpreterInvalidOutput(str(exc)) from exc
