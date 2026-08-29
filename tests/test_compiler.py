"""QuerySpec to parameterised SQL.

The safety property under test: identifiers come only from enums, and every
value travels as a bound parameter. Nothing a caller supplies is ever formatted
into the statement.
"""

from datetime import date

import pytest

from backend.analytics.compiler import compile_query
from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.analytics.spec import Filters, QuerySpec
from backend.analytics.timewindow import DateRange

WINDOW = DateRange(
    start=date(2025, 1, 1), end=date(2025, 12, 30), anchor=date(2025, 12, 30), label="all"
)


def test_ungrouped_metric_has_no_group_by():
    compiled = compile_query(QuerySpec(metric=Metric.TOTAL_ORDERS), WINDOW)

    assert "GROUP BY" not in compiled.sql
    assert "count(*)" in compiled.sql


def test_reads_from_the_enriched_view_not_the_base_table():
    compiled = compile_query(QuerySpec(metric=Metric.ON_TIME_RATE), WINDOW)

    assert "logistics_orders_enriched" in compiled.sql


def test_grouping_by_a_dimension_selects_it_as_the_label():
    compiled = compile_query(
        QuerySpec(metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER), WINDOW
    )

    assert "carrier AS label" in compiled.sql
    assert "GROUP BY" in compiled.sql


def test_granularity_truncates_the_order_date():
    compiled = compile_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, granularity=Granularity.WEEK), WINDOW
    )

    assert "date_trunc('week', order_date)" in compiled.sql


def test_time_series_is_ordered_chronologically_regardless_of_sort():
    compiled = compile_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, granularity=Granularity.MONTH, sort="value_desc"),
        WINDOW,
    )

    assert "ORDER BY bucket ASC" in compiled.sql


def test_sample_size_is_selected_for_sample_sensitive_metrics():
    compiled = compile_query(
        QuerySpec(metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER), WINDOW
    )

    assert "AS sample_size" in compiled.sql


def test_sample_size_is_absent_for_plain_counts():
    compiled = compile_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, dimension=Dimension.CARRIER), WINDOW
    )

    assert "AS sample_size" not in compiled.sql


def test_window_bounds_travel_as_parameters():
    compiled = compile_query(QuerySpec(metric=Metric.TOTAL_ORDERS), WINDOW)

    assert WINDOW.start in compiled.params
    assert WINDOW.end in compiled.params


def test_filter_values_are_parameters_and_never_appear_in_the_sql():
    hostile = "'; DROP TABLE logistics_orders; --"
    spec = QuerySpec(metric=Metric.TOTAL_ORDERS, filters=Filters(carrier=[hostile]))

    compiled = compile_query(spec, WINDOW)

    assert hostile not in compiled.sql
    assert [hostile] in compiled.params
    assert "carrier = ANY(%s)" in compiled.sql


def test_limit_is_a_parameter():
    compiled = compile_query(
        QuerySpec(metric=Metric.ORDER_VOLUME, dimension=Dimension.REGION, limit=7), WINDOW
    )

    assert 7 in compiled.params


def test_query_plan_describes_the_steps_taken():
    compiled = compile_query(
        QuerySpec(metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER), WINDOW
    )

    joined = " ".join(compiled.query_plan).lower()
    assert "carrier" in joined
    assert "delay_rate" in joined


@pytest.mark.parametrize("metric", list(Metric))
def test_every_metric_compiles(metric):
    compile_query(QuerySpec(metric=metric, dimension=Dimension.REGION), WINDOW)
