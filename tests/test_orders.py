"""Paginated raw rows for the Data tab."""

import pytest
from fastapi.testclient import TestClient

from backend.analytics import routes as routes_module
from backend.app import app

TOTAL_ORDERS = 400


@pytest.fixture
def client(db):
    app.dependency_overrides[routes_module.get_connection] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_returns_pagination_metadata(client):
    body = client.get("/api/orders").json()

    assert body["pagination"] == {
        "page": 1,
        "page_size": 25,
        "total_rows": TOTAL_ORDERS,
        "total_pages": 16,
    }
    assert len(body["rows"]) == 25


def test_rows_carry_the_derived_fields_so_the_table_can_explain_itself(client):
    row = client.get("/api/orders").json()["rows"][0]

    assert {"order_id", "status", "carrier", "is_late", "delivery_days"} <= set(row)


def test_second_page_returns_different_orders(client):
    first = {r["order_id"] for r in client.get("/api/orders").json()["rows"]}
    second = {r["order_id"] for r in client.get("/api/orders", params={"page": 2}).json()["rows"]}

    assert first.isdisjoint(second)


def test_page_size_is_capped(client):
    response = client.get("/api/orders", params={"page_size": 5000})

    assert response.status_code == 422


def test_filters_by_status(client):
    body = client.get("/api/orders", params={"status": "delayed"}).json()

    assert body["pagination"]["total_rows"] == 55
    assert {r["status"] for r in body["rows"]} == {"delayed"}


def test_filters_by_product_category(client):
    body = client.get("/api/orders", params={"product_category": "CRAYON"}).json()

    assert body["pagination"]["total_rows"] == 69
    assert {r["product_category"] for r in body["rows"]} == {"CRAYON"}


def test_filters_by_warehouse(client):
    body = client.get("/api/orders", params={"warehouse": "LON-FC1"}).json()

    assert body["pagination"]["total_rows"] == 54


def test_filters_combine(client):
    body = client.get(
        "/api/orders", params={"status": "delivered", "warehouse": "LON-FC1"}
    ).json()

    assert 0 < body["pagination"]["total_rows"] < 54


def test_filter_values_are_not_interpolated_into_sql(client):
    body = client.get("/api/orders", params={"status": "'; DROP TABLE logistics_orders; --"})

    assert body.status_code == 200
    assert body.json()["pagination"]["total_rows"] == 0


def test_no_matching_rows_reports_zero_pages_not_one(client):
    body = client.get("/api/orders", params={"status": "nonexistent"}).json()

    assert body["rows"] == []
    assert body["pagination"]["total_rows"] == 0
    assert body["pagination"]["total_pages"] == 0
