"""Gemini interpretation and its failure modes — no network required."""

import sys
import types
from datetime import date

import pytest

from backend.analytics.metrics import Metric
from backend.analytics.timewindow import DatasetBounds
from backend.orchestration.interpreter import (
    MAX_QUESTION_CHARS,
    GeminiClient,
    InterpreterInvalidOutput,
    InterpreterRateLimited,
    InterpreterTimeout,
    InterpreterUnavailable,
    QuestionTooLong,
    build_client,
    interpret,
)

BOUNDS = DatasetBounds(
    first_order_date=date(2025, 1, 1), last_order_date=date(2025, 12, 30)
)
VALUES = {"carrier": ["DHL", "USPS"], "region": ["EU", "UK"]}


class FakeClient:
    def __init__(self, response="", error=None):
        self.response, self.error, self.seen = response, error, {}

    def generate_json(self, *, system: str, question: str) -> str:
        self.seen = {"system": system, "question": question}
        if self.error:
            raise self.error
        return self.response


def run(client, question="Which carrier has the highest delay rate?"):
    return interpret(question, bounds=BOUNDS, filter_values=VALUES, client=client)


def test_a_valid_envelope_is_returned_typed():
    client = FakeClient('{"route":"query","metric":"delay_rate","dimension":"carrier"}')

    envelope = run(client)

    assert envelope.route == "query"
    assert envelope.metric is Metric.DELAY_RATE


def test_the_prompt_carries_the_dataset_anchor():
    client = FakeClient('{"route":"query","metric":"total_orders"}')

    run(client)

    assert "2025-12-30" in client.seen["system"]


def test_no_key_is_a_distinct_failure_from_a_bad_answer():
    with pytest.raises(InterpreterUnavailable, match="API key"):
        run(None)


def test_build_client_returns_nothing_without_a_key():
    assert build_client(None) is None
    assert build_client("") is None


def fake_google_genai(monkeypatch, responses):
    seen = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            seen.append(model)
            response = responses[model]
            if isinstance(response, Exception):
                raise response
            return types.SimpleNamespace(text=response)

    class FakeClient:
        def __init__(self, *, api_key):
            self.api_key = api_key
            self.models = FakeModels()

    fake_types = types.SimpleNamespace(
        GenerateContentConfig=lambda **kwargs: kwargs,
        ThinkingConfig=lambda **kwargs: kwargs,
        HttpOptions=lambda **kwargs: kwargs,
    )
    google = types.ModuleType("google")
    genai = types.ModuleType("google.genai")
    genai.Client = FakeClient
    genai.types = fake_types
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    return seen


def test_gemini_client_tries_the_next_model_when_quota_is_exhausted(monkeypatch):
    seen = fake_google_genai(
        monkeypatch,
        {
            "gemini-3.7-flash": RuntimeError("429 RESOURCE_EXHAUSTED"),
            "gemini-3.6-flash": '{"route":"query","metric":"total_orders"}',
        },
    )
    client = GeminiClient("key", ("gemini-3.7-flash", "gemini-3.6-flash"))

    assert client.generate_json(system="route", question="orders") == (
        '{"route":"query","metric":"total_orders"}'
    )
    assert seen == ["gemini-3.7-flash", "gemini-3.6-flash"]


def test_gemini_client_reports_rate_limited_after_every_model_is_exhausted(monkeypatch):
    seen = fake_google_genai(
        monkeypatch,
        {
            "gemini-3.7-flash": RuntimeError("429 RESOURCE_EXHAUSTED"),
            "gemini-3.6-flash": RuntimeError("quota exhausted"),
        },
    )
    client = GeminiClient("key", ("gemini-3.7-flash", "gemini-3.6-flash"))

    with pytest.raises(InterpreterRateLimited, match="All Gemini models"):
        client.generate_json(system="route", question="orders")

    assert seen == ["gemini-3.7-flash", "gemini-3.6-flash"]


def test_a_timeout_is_typed_as_a_timeout():
    with pytest.raises(InterpreterTimeout):
        run(FakeClient(error=TimeoutError("deadline exceeded")))


def test_a_transport_error_mentioning_a_deadline_is_a_timeout():
    with pytest.raises(InterpreterTimeout):
        run(FakeClient(error=RuntimeError("504 Deadline Exceeded")))


def test_an_empty_response_is_invalid_output():
    with pytest.raises(InterpreterInvalidOutput, match="empty"):
        run(FakeClient(""))


def test_non_json_output_is_invalid_output():
    with pytest.raises(InterpreterInvalidOutput, match="non-JSON"):
        run(FakeClient("SELECT * FROM logistics_orders"))


def test_an_invented_metric_is_rejected():
    with pytest.raises(InterpreterInvalidOutput):
        run(FakeClient('{"route":"query","metric":"sla_breach_rate"}'))


def test_a_smuggled_sql_field_is_rejected_rather_than_ignored():
    client = FakeClient('{"route":"query","metric":"total_orders","sql":"DROP TABLE x"}')

    with pytest.raises(InterpreterInvalidOutput):
        run(client)


def test_an_oversized_question_never_reaches_the_model():
    client = FakeClient('{"route":"query","metric":"total_orders"}')

    with pytest.raises(QuestionTooLong):
        run(client, question="x" * (MAX_QUESTION_CHARS + 1))

    assert client.seen == {}


def test_the_response_schema_is_the_flat_envelope():
    # Guards the decision to avoid oneOf/discriminator, which Gemini's schema
    # documentation does not confirm support for.
    from backend.orchestration.plan import InterpretedRoute

    schema = str(InterpretedRoute.model_json_schema())

    assert "oneOf" not in schema and "discriminator" not in schema


def test_a_rejected_request_is_distinct_from_an_unreachable_api():
    """A bad schema or a retired model is a broken contract, not an outage.

    Both shipped as `InterpreterUnavailable`, so a contract test that skipped on
    unreachability would have skipped past both defects it exists to catch.
    """
    from backend.orchestration.interpreter import InterpreterRejected

    for message in ("400 INVALID_ARGUMENT unknown name additional_properties",
                    "404 NOT_FOUND model is no longer available"):
        with pytest.raises(InterpreterRejected):
            run(FakeClient(error=RuntimeError(message)))


def test_a_transport_failure_is_still_unavailable():
    with pytest.raises(InterpreterUnavailable):
        run(FakeClient(error=OSError("connection refused")))


class ChainClient:
    """Real chain logic with a fake transport, so model selection is testable."""

    def __init__(self, models, outcomes):
        from backend.orchestration.interpreter import GeminiClient

        self.client = GeminiClient.__new__(GeminiClient)
        self.client._models = models
        self.tried = []
        tried, outcomes_ = self.tried, outcomes

        class Models:
            def generate_content(self, *, model, contents, config):
                tried.append(model)
                if outcomes_.get(model):
                    raise outcomes_[model]
                return type("R", (), {"text": '{"route":"query","metric":"total_orders"}'})()

        self.client._client = type("C", (), {"models": Models()})()

    def run(self):
        return self.client.generate_json(system="", question="q")


MODELS = ("m-a", "m-b", "m-c")
QUOTA = RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")
RETIRED = RuntimeError("404 NOT_FOUND This model is no longer available to new users")
BAD_REQUEST = RuntimeError("400 INVALID_ARGUMENT unknown name additional_properties")


def test_a_retired_model_advances_the_chain():
    """`gemini-2.5-flash` was current when this code was written and closed to
    new users by the time it first ran. A retired first model must not take the
    healthy ones behind it down with it."""
    chain = ChainClient(MODELS, {"m-a": RETIRED})

    chain.run()

    assert chain.tried == ["m-a", "m-b"]


def test_quota_and_retirement_both_advance():
    chain = ChainClient(MODELS, {"m-a": RETIRED, "m-b": QUOTA})

    chain.run()

    assert chain.tried == list(MODELS)


def test_every_model_retired_reports_rejection_not_a_quota_problem():
    from backend.orchestration.interpreter import InterpreterRejected

    chain = ChainClient(MODELS, dict.fromkeys(MODELS, RETIRED))

    with pytest.raises(InterpreterRejected, match="No configured Gemini model"):
        chain.run()

    assert chain.tried == list(MODELS)


def test_every_model_out_of_quota_still_reports_rate_limiting():
    from backend.orchestration.interpreter import InterpreterRateLimited

    chain = ChainClient(MODELS, dict.fromkeys(MODELS, QUOTA))

    with pytest.raises(InterpreterRateLimited, match="exhausted or rate-limited"):
        chain.run()


def test_a_malformed_request_fails_on_the_first_model():
    """A 400 means our request is wrong, so it would fail identically on every
    model. Retrying three more times would only add latency."""
    chain = ChainClient(MODELS, {"m-a": BAD_REQUEST})

    with pytest.raises(RuntimeError, match="400"):
        chain.run()

    assert chain.tried == ["m-a"]


TOO_SLOW = RuntimeError("504 DEADLINE_EXCEEDED Deadline expired before operation could complete")


def test_a_slow_model_advances_the_chain():
    """The chain leads with the newest model, which is also the slowest measured.
    A timeout there must not cost the fast models behind it — one of them
    answered the same question in 1.5s."""
    chain = ChainClient(MODELS, {"m-a": TOO_SLOW})

    chain.run()

    assert chain.tried == ["m-a", "m-b"]


def test_every_model_timing_out_is_reported_as_a_timeout():
    from backend.orchestration.interpreter import InterpreterTimeout

    chain = ChainClient(MODELS, dict.fromkeys(MODELS, TOO_SLOW))

    with pytest.raises(InterpreterTimeout, match="Every Gemini model timed out"):
        chain.run()

    assert chain.tried == list(MODELS)


def test_quota_then_timeout_still_reaches_a_healthy_model():
    chain = ChainClient(MODELS, {"m-a": QUOTA, "m-b": TOO_SLOW})

    chain.run()

    assert chain.tried == list(MODELS)
