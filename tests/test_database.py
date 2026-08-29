"""Schema, seed, and derived-view behaviour against a real PostgreSQL.

The expected numbers are taken from the source CSV independently of this code,
so a change in metric semantics fails here rather than silently reshaping every
figure the dashboard reports.
"""

import psycopg
import pytest

from backend.db import runtime_connection
from scripts.seed_db import load_rows, seed

TOTAL_ORDERS = 400
STATUS_COUNTS = {
    "delivered": 304,
    "delayed": 55,
    "in_transit": 27,
    "exception": 11,
    "canceled": 3,
}
PERFORMANCE_COMPLETED = 359  # delivered + delayed
DERIVED_COLUMNS = {"is_late", "is_performance_completed", "delivery_days"}


def query(connection, sql: str, params=None):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def test_seed_loads_every_row_from_the_csv(db):
    assert query(db, "SELECT count(*) FROM logistics_orders")[0][0] == TOTAL_ORDERS


def test_reseeding_updates_in_place_instead_of_duplicating(db, seeded_database):
    with psycopg.connect(seeded_database) as connection:
        seed(connection, load_rows())
        connection.commit()

    assert query(db, "SELECT count(*) FROM logistics_orders")[0][0] == TOTAL_ORDERS


def test_status_distribution_matches_the_source_data(db):
    rows = query(db, "SELECT status, count(*) FROM logistics_orders GROUP BY status")

    assert dict(rows) == STATUS_COUNTS


def test_view_exposes_every_base_column_plus_the_derived_ones(db):
    def columns(relation: str) -> set[str]:
        rows = query(
            db,
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s",
            (relation,),
        )
        return {r[0] for r in rows}

    base = columns("logistics_orders")
    enriched = columns("logistics_orders_enriched")

    assert base < enriched
    assert enriched - base == DERIVED_COLUMNS


def test_is_late_counts_only_orders_the_dataset_labels_delayed(db):
    late = query(
        db,
        "SELECT count(*) FROM logistics_orders_enriched WHERE is_late",
    )[0][0]

    assert late == STATUS_COUNTS["delayed"]


def test_performance_population_excludes_exception_transit_and_canceled(db):
    completed = query(
        db,
        "SELECT count(*) FROM logistics_orders_enriched WHERE is_performance_completed",
    )[0][0]

    assert completed == PERFORMANCE_COMPLETED


def test_delivery_days_differs_by_population_which_is_why_the_flag_exists(db):
    # Average delivery time reports the unfiltered 3.83 over 370 arrivals; the
    # on-time rate uses the narrower 359-order performance population, which
    # would give 3.69. Both are asserted so neither can drift into the other.
    filtered, unfiltered = query(
        db,
        """
        SELECT round(avg(delivery_days) FILTER (WHERE is_performance_completed), 2),
               round(avg(delivery_days), 2)
        FROM logistics_orders_enriched
        """,
    )[0]

    assert float(filtered) == 3.69
    assert float(unfiltered) == 3.83


def test_delivery_days_is_null_while_an_order_is_still_moving(db):
    rows = query(
        db,
        """
        SELECT count(*) FROM logistics_orders_enriched
        WHERE delivery_days IS NULL AND status IN ('in_transit', 'canceled')
        """,
    )[0][0]

    assert rows == STATUS_COUNTS["in_transit"] + STATUS_COUNTS["canceled"]


def test_schema_rejects_a_status_outside_the_known_set(seeded_database):
    with pytest.raises(psycopg.errors.CheckViolation):
        with psycopg.connect(seeded_database) as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE logistics_orders SET status = 'teleported' WHERE order_id = "
                "(SELECT order_id FROM logistics_orders LIMIT 1)"
            )


def test_runtime_connection_cannot_write(seeded_database, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", seeded_database)

    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with runtime_connection() as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM logistics_orders")


def test_runtime_connection_can_read(seeded_database, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", seeded_database)

    with runtime_connection() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM logistics_orders_enriched")

        assert cursor.fetchone()[0] == TOTAL_ORDERS


def test_read_only_enforcement_survives_the_pooled_endpoint(pooled_url, monkeypatch):
    """The regression this guards is invisible against a direct PostgreSQL.

    Setting read-only via connection startup options works on a direct server
    and is rejected outright by PgBouncer ("unsupported startup parameter in
    options"), so the runtime would fail only once deployed. Marking the
    transaction read-only instead passes through the pooler.
    """
    monkeypatch.setenv("DATABASE_URL", pooled_url)

    with runtime_connection() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1")

    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with runtime_connection() as connection, connection.cursor() as cursor:
            cursor.execute("CREATE TEMP TABLE probe_read_only (i int)")


def test_seed_verification_reports_the_row_count_and_the_anchor(seeded_database):
    from scripts.seed_db import verify_load

    with psycopg.connect(seeded_database) as connection:
        count, first, last = verify_load(connection, TOTAL_ORDERS)

    assert count == TOTAL_ORDERS
    assert (first.isoformat(), last.isoformat()) == ("2025-01-01", "2025-12-30")


def test_seed_verification_catches_a_partial_load(seeded_database):
    from scripts.seed_db import SeedError, verify_load

    with psycopg.connect(seeded_database) as connection:
        with pytest.raises(SeedError, match="found 400"):
            verify_load(connection, expected_rows=999)
