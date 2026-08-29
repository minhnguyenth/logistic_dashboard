"""/api/meta and /api/dashboard.

The load-bearing test here is that the dashboard reports the Query Tool's
numbers rather than computing its own — that is what stops a KPI card and a
chat answer from disagreeing.
"""

import pytest
from fastapi.testclient import TestClient

from backend.analytics import routes as routes_module
from backend.analytics.metrics import Metric
from backend.analytics.query_tool import run_query
from backend.analytics.spec import Filters, QuerySpec
from backend.app import app


@pytest.fixture
def client(db):
    app.dependency_overrides[routes_module.get_connection] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_meta_reports_the_dataset_anchor(client):
    dataset = client.get("/api/meta").json()["dataset"]

    assert dataset["anchor"] == "2025-12-30"
    assert dataset["first_order_date"] == "2025-01-01"
    assert "not the current date" in dataset["note"]


def test_meta_publishes_every_metric_definition(client):
    metrics = client.get("/api/meta").json()["metrics"]

    assert {m["key"] for m in metrics} == {m.value for m in Metric}
    assert all(m["definition"] for m in metrics)


def test_meta_publishes_filter_values_for_the_ui(client):
    values = client.get("/api/meta").json()["filter_values"]

    assert len(values["carrier"]) == 9
    assert sorted(values["region"]) == ["EU", "UK", "US-C", "US-E", "US-W"]


def test_dashboard_returns_the_required_kpis_and_charts(client):
    body = client.get("/api/dashboard").json()

    assert [k["key"] for k in body["kpis"]] == [
        "total_orders", "delivered_orders", "delayed_orders",
        "on_time_rate", "avg_delivery_days",
    ]
    assert "delay_rate_by_carrier" in {c["key"] for c in body["charts"]}


def test_dashboard_kpi_values_come_from_the_query_tool(client, db):
    body = client.get("/api/dashboard").json()
    kpis = {k["key"]: k["result"]["rows"][0]["value"] for k in body["kpis"]}

    for key, metric in [
        ("total_orders", Metric.TOTAL_ORDERS),
        ("delivered_orders", Metric.DELIVERED_ORDERS),
        ("delayed_orders", Metric.DELAYED_ORDERS),
        ("on_time_rate", Metric.ON_TIME_RATE),
        ("avg_delivery_days", Metric.AVG_DELIVERY_DAYS),
    ]:
        expected = run_query(QuerySpec(metric=metric), db).rows[0].value
        assert kpis[key] == expected, f"{key} disagrees with the Query Tool"


def test_every_dashboard_item_carries_explainability(client):
    body = client.get("/api/dashboard").json()

    for item in body["kpis"] + body["charts"]:
        explain = item["result"]["explainability"]
        assert explain["metric_definition"]
        assert explain["resolved_window"]["anchor"] == "2025-12-30"
        assert explain["query_plan"]


def test_dashboard_applies_the_region_filter(client):
    body = client.get("/api/dashboard", params={"region": "UK"}).json()
    total = next(k for k in body["kpis"] if k["key"] == "total_orders")

    assert total["result"]["rows"][0]["value"] == 54


def test_dashboard_resolves_a_relative_window_against_the_anchor(client):
    body = client.get("/api/dashboard", params={"window": "last_month"}).json()

    assert body["window"]["start"] == "2025-12-01"
    assert body["window"]["end"] == "2025-12-30"


def test_status_is_not_accepted_as_a_dashboard_filter(client):
    # Filtering the dashboard by status would zero the delayed KPI and flatten
    # the delay-rate chart, so it is scoped to the Data tab instead.
    unfiltered = client.get("/api/dashboard").json()
    attempted = client.get("/api/dashboard", params={"status": "delivered"}).json()

    assert attempted["kpis"] == unfiltered["kpis"]


def test_carrier_chart_headline_skips_low_confidence_groups(client):
    body = client.get("/api/dashboard").json()
    chart = next(c for c in body["charts"] if c["key"] == "delay_rate_by_carrier")

    assert chart["result"]["rows"][0]["label"] == "GLS"
    assert chart["result"]["headline"]["label"] == "USPS"


def test_inverted_date_range_is_a_client_error_not_a_server_error(client):
    response = client.get(
        "/api/dashboard", params={"date_from": "2025-12-01", "date_to": "2025-01-01"}
    )

    assert response.status_code == 422
    assert "date_from" in str(response.json()["detail"])


def test_a_valid_explicit_date_range_still_works(client):
    body = client.get(
        "/api/dashboard", params={"date_from": "2025-01-01", "date_to": "2025-01-31"}
    ).json()

    assert body["window"]["start"] == "2025-01-01"
    assert body["kpis"][0]["result"]["rows"][0]["value"] == 75
