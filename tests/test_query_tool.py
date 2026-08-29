"""Query Tool behaviour against the real dataset.

Expected values come from profiling the source CSV independently of this code.
"""

from datetime import date

import pytest

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.analytics.query_tool import dataset_bounds, run_query
from backend.analytics.spec import MIN_SAMPLE_SIZE, Filters, QuerySpec
from backend.analytics.timewindow import RelativeWindow


def value_of(db, **kwargs) -> float:
    result = run_query(QuerySpec(**kwargs), db)
    return result.rows[0].value


def test_dataset_bounds_come_from_the_data(db):
    bounds = dataset_bounds(db)

    assert bounds.first_order_date == date(2025, 1, 1)
    assert bounds.last_order_date == date(2025, 12, 30)


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        (Metric.TOTAL_ORDERS, 400),
        (Metric.DELIVERED_ORDERS, 304),
        (Metric.DELAYED_ORDERS, 55),
    ],
)
def test_headline_counts_match_the_source_data(db, metric, expected):
    assert value_of(db, metric=metric) == expected


def test_on_time_rate_is_delivered_over_completed(db):
    assert round(value_of(db, metric=Metric.ON_TIME_RATE) * 100, 2) == 84.68


def test_average_delivery_time_covers_every_order_that_arrived(db):
    # 3.83 over all 370 orders with a delivery date, exceptions included. This
    # is a wider population than the on-time rate's 359, which is why both
    # metrics publish their own sample size.
    assert round(value_of(db, metric=Metric.AVG_DELIVERY_DAYS), 2) == 3.83


def test_ungrouped_result_is_a_single_row_with_no_chart(db):
    result = run_query(QuerySpec(metric=Metric.TOTAL_ORDERS), db)

    assert len(result.rows) == 1
    assert result.chart.chart_type == "value"


def test_order_volume_by_month_returns_a_bucket_per_month(db):
    result = run_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, granularity=Granularity.MONTH), db
    )

    assert len(result.rows) == 12
    assert result.chart.chart_type == "line"
    assert sum(row.value for row in result.rows) == 400


def test_status_breakdown_is_drawn_as_a_pie(db):
    result = run_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, dimension=Dimension.STATUS), db
    )

    assert result.chart.chart_type == "pie"
    assert {r.label: int(r.value) for r in result.rows}["delivered"] == 304


def test_carrier_delay_rate_flags_small_groups_as_low_confidence(db):
    result = run_query(
        QuerySpec(metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER), db
    )
    by_carrier = {row.label: row for row in result.rows}

    assert by_carrier["GLS"].sample_size < MIN_SAMPLE_SIZE
    assert by_carrier["GLS"].low_confidence is True
    assert by_carrier["USPS"].low_confidence is False


def test_the_raw_highest_delay_rate_is_not_the_headline_answer(db):
    result = run_query(
        QuerySpec(metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER), db
    )

    # GLS tops the raw ranking on 7 completed orders; the headline excludes it.
    assert result.rows[0].label == "GLS"
    assert result.headline.label == "USPS"
    assert result.headline.sample_size >= MIN_SAMPLE_SIZE


def test_plain_counts_are_never_flagged_low_confidence(db):
    result = run_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, dimension=Dimension.CARRIER), db
    )

    assert all(row.sample_size is None for row in result.rows)
    assert not any(row.low_confidence for row in result.rows)


def test_last_month_restricts_to_december(db):
    result = run_query(
        QuerySpec(
            metric=Metric.TOTAL_ORDERS,
            filters=Filters(window=RelativeWindow.LAST_MONTH),
        ),
        db,
    )
    window = result.explainability.resolved_window

    assert window.start == date(2025, 12, 1)
    assert window.end == date(2025, 12, 30)
    assert result.rows[0].value == 24


def test_explicit_dates_override_the_relative_window(db):
    result = run_query(
        QuerySpec(
            metric=Metric.TOTAL_ORDERS,
            filters=Filters(
                window=RelativeWindow.LAST_MONTH,
                date_from=date(2025, 1, 1),
                date_to=date(2025, 1, 31),
            ),
        ),
        db,
    )

    assert result.explainability.resolved_window.start == date(2025, 1, 1)
    assert result.rows[0].value == 75


def test_filters_narrow_the_result(db):
    result = run_query(
        QuerySpec(metric=Metric.TOTAL_ORDERS, filters=Filters(region=["UK"])), db
    )

    assert result.rows[0].value == 54
    assert result.explainability.filters_applied["region"] == ["UK"]


def test_explainability_reports_definition_window_and_plan(db):
    result = run_query(
        QuerySpec(metric=Metric.ON_TIME_RATE, dimension=Dimension.CARRIER), db
    )
    explain = result.explainability

    assert explain.metric_label == "On-time delivery rate"
    assert "delivered + delayed" in explain.metric_definition
    assert explain.sample_threshold == MIN_SAMPLE_SIZE
    assert explain.resolved_window.anchor == date(2025, 12, 30)
    assert explain.total_rows == len(result.rows)
    assert any("logistics_orders_enriched" in step for step in explain.query_plan)
