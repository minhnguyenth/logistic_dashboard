"""POST /api/query."""

import pytest
from fastapi.testclient import TestClient

from backend.analytics import routes as routes_module
from backend.app import app
from backend.orchestration.interpreter import MAX_QUESTION_CHARS


@pytest.fixture
def client(db, monkeypatch):
    # No key configured: the endpoint must still answer the supported shapes.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app.dependency_overrides[routes_module.get_connection] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def ask(client, question, **payload):
    return client.post("/api/query", json={"question": question, **payload})


def test_answers_a_supported_question_without_a_gemini_key(client):
    body = ask(client, "Which carrier has the highest delay rate?").json()

    assert body["orchestration"]["tool"] == "query"
    assert body["orchestration"]["source"] == "fallback"
    assert "USPS" in body["answer"]
    assert body["query"]["headline"]["label"] == "USPS"


def test_the_response_carries_everything_the_ui_must_show(client):
    body = ask(client, "Which carrier has the highest delay rate?").json()

    assert body["question"]
    assert body["orchestration"]["structured_input"]["metric"] == "delay_rate"
    assert body["query"]["chart"]["chart_type"] == "bar"
    assert body["query"]["explainability"]["query_plan"]
    assert body["query"]["explainability"]["resolved_window"]["anchor"] == "2025-12-30"
    assert body["caveats"]


def test_a_forecast_question_returns_the_forecast_payload(client):
    body = ask(client, "Predict demand for CRAYON for the next 4 months").json()

    assert body["orchestration"]["tool"] == "forecast"
    assert len(body["forecast"]["forecast"]) == 4
    assert body["query"] is None


def test_dashboard_filters_travel_with_the_question(client):
    body = ask(client, "How many orders were there?", region=["UK"]).json()

    assert body["orchestration"]["inherited_filters"]["region"] == ["UK"]
    assert body["query"]["rows"][0]["value"] == 54


def test_an_unsupported_concept_returns_a_reason_and_no_data(client):
    body = ask(client, "Which carrier violated SLA?").json()

    assert body["orchestration"]["route"] == "unsupported"
    assert "SLA" in body["answer"]
    assert body["query"] is None


def test_an_empty_question_is_rejected(client):
    assert ask(client, "").status_code == 422


def test_an_oversized_question_is_rejected_before_any_work(client):
    assert ask(client, "x" * (MAX_QUESTION_CHARS + 1)).status_code == 422


def test_the_endpoint_never_returns_sql(client):
    body = ask(client, "Which carrier has the highest delay rate?").text.lower()

    assert "select " not in body and "from logistics_orders" not in body
