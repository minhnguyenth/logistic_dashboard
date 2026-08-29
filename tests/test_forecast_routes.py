"""/api/forecast."""

import pytest
from fastapi.testclient import TestClient

from backend.analytics import routes as routes_module
from backend.app import app


@pytest.fixture
def client(db):
    app.dependency_overrides[routes_module.get_connection] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_returns_history_forecast_recommendation_and_methodology(client):
    body = client.get("/api/forecast", params={"target": "CRAYON"}).json()

    assert len(body["history"]) == 12
    assert len(body["forecast"]) == 4
    assert body["recommendation"]["text"]
    assert body["methodology"]


def test_works_without_the_language_model(client, monkeypatch):
    # No Gemini key present: the manual path must be unaffected.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    assert client.get("/api/forecast", params={"target": "PAPER"}).status_code == 200


def test_a_sparse_sku_falls_back_instead_of_failing(client):
    body = client.get(
        "/api/forecast", params={"target": "CRAYON-0008", "target_type": "sku"}
    ).json()

    assert body["resolved_target"] == "CRAYON"
    assert body["fallback"]["requested_target"] == "CRAYON-0008"
    assert "CRAYON-0008" in body["methodology"]


def test_buffer_flows_through_to_the_recommendation(client):
    body = client.get("/api/forecast", params={"target": "CRAYON", "buffer_pct": 25}).json()
    first = body["forecast"][0]

    assert first["recommended_inventory"] == pytest.approx(first["forecast_quantity"] * 1.25)
    assert body["recommendation"]["buffer_pct"] == 25


def test_horizon_beyond_the_cap_is_rejected(client):
    assert client.get("/api/forecast", params={"target": "CRAYON", "horizon": 13}).status_code == 422


def test_unknown_target_is_a_404_not_an_empty_forecast(client):
    response = client.get("/api/forecast", params={"target": "NOPE"})

    assert response.status_code == 404
    assert "NOPE" in response.json()["detail"]


def test_response_describes_the_chart_it_expects_to_be_drawn(client):
    chart = client.get("/api/forecast", params={"target": "CRAYON"}).json()["chart"]

    assert chart == {
        "chart_type": "line",
        "x": "month",
        "y": "quantity",
        "series": "observed_vs_forecast",
    }
