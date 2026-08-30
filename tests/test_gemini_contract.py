"""One real call to Gemini, to verify the contract the fakes cannot.

Every other Gemini test fakes `ModelClient`, which is right for exercising
failure modes but leaves the actual API contract unverified. Two defects shipped
through that gap and would have failed on the very first live request:

  * `extra="forbid"` emits `additionalProperties`, which `response_schema`
    rejects with a 400.
  * `gemini-2.5-flash` was retired and answered 404 for new users.

Both are the kind of thing only a real call finds. This test makes exactly one.

Skipped when no key is configured, when the quota is spent, or when the API
cannot be reached — in all three the contract is unchecked, not broken. A
request the API *rejects* (a bad schema, a retired model) raises
`InterpreterRejected` and fails, which is the case worth catching.
"""

import pytest

from backend.analytics.timewindow import DatasetBounds
from backend.config import Settings, load_env_file
from backend.orchestration.interpreter import (
    InterpreterRateLimited,
    InterpreterTimeout,
    InterpreterUnavailable,
    build_client,
    gemini_schema,
    interpret,
)
from backend.orchestration.plan import InterpretedRoute, QueryRoute, to_plan

BOUNDS = DatasetBounds(first_order_date=__import__("datetime").date(2025, 1, 1),
                       last_order_date=__import__("datetime").date(2025, 12, 30))
VALUES = {"carrier": ["DHL", "FedEx", "USPS"], "region": ["EU", "UK"]}


@pytest.fixture(scope="module")
def live_client():
    load_env_file()
    settings = Settings.from_env()
    if not settings.gemini_api_key:
        pytest.skip("set GEMINI_API_KEY to verify the live Gemini contract")
    return build_client(settings.gemini_api_key, settings.gemini_models)


def test_the_shipped_schema_and_model_are_accepted_by_the_real_api(live_client):
    """Fails on a 400 (bad schema) or 404 (retired model); skips on 429."""
    try:
        envelope = interpret(
            "Which carrier has the highest delay rate?",
            bounds=BOUNDS,
            filter_values=VALUES,
            client=live_client,
        )
    except InterpreterRateLimited:
        pytest.skip("Gemini quota exhausted; the contract could not be checked")
    except InterpreterTimeout as exc:
        pytest.skip(f"Gemini timed out; the contract could not be checked ({exc})")
    except InterpreterUnavailable as exc:
        # Cannot reach the API — offline, DNS, proxy. The contract is unchecked,
        # not broken. A rejected request raises InterpreterRejected instead and
        # is left to fail, which is the whole point of this test.
        pytest.skip(f"Gemini unreachable; the contract could not be checked ({exc})")

    assert isinstance(envelope, InterpretedRoute)
    plan = to_plan(envelope)
    assert isinstance(plan, QueryRoute), f"expected a query route, got {plan.route}"
    assert plan.query.metric.value in {"delay_rate", "delayed_orders"}


def test_the_sanitised_schema_carries_no_keyword_the_api_rejects():
    """The local half of the same contract, so it runs without a key."""
    schema = str(gemini_schema(InterpretedRoute))

    for rejected in ("additionalProperties", "$defs", "$ref", "oneOf", "discriminator"):
        assert rejected not in schema, f"{rejected} is not accepted by response_schema"
