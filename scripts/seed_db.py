"""Load the source CSV into PostgreSQL.

Run once against the *direct* database URL (`DATABASE_DIRECT_URL`); pooled
endpoints do not support every DDL session feature. Re-running is safe: rows
are upserted on `order_id`, so the dataset converges rather than duplicating.

    python scripts/seed_db.py [--csv data/mock_logistics_data.csv]
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import astuple, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import load_env_file  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "mock_logistics_data.csv"
SCHEMA_SQL = ROOT / "db" / "schema.sql"

REQUIRED_COLUMNS = (
    "client_id",
    "order_id",
    "order_date",
    "delivery_date",
    "carrier",
    "origin_city",
    "destination_city",
    "status",
    "sku",
    "product_category",
    "quantity",
    "unit_price_usd",
    "order_value_usd",
    "is_promo",
    "promo_discount_pct",
    "region",
    "warehouse",
)


class SeedError(RuntimeError):
    """Base class for problems with the source data or its destination."""


class MissingColumnsError(SeedError):
    pass


class RowParseError(SeedError):
    pass


@dataclass(frozen=True)
class OrderRow:
    """One validated order. Field order matches the INSERT column list."""

    order_id: str
    client_id: str
    order_date: date
    delivery_date: date | None
    carrier: str
    origin_city: str
    destination_city: str
    status: str
    sku: str
    product_category: str
    quantity: int
    unit_price_usd: Decimal
    order_value_usd: Decimal
    is_promo: bool
    promo_discount_pct: Decimal
    region: str
    warehouse: str


def validate_columns(fieldnames: Sequence[str] | None) -> None:
    missing = sorted(set(REQUIRED_COLUMNS) - set(fieldnames or ()))
    if missing:
        raise MissingColumnsError(f"CSV is missing required columns: {', '.join(missing)}")


def _date(raw: str, column: str) -> date | None:
    value = raw.strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise RowParseError(f"{column}: {value!r} is not an ISO date") from exc


def _non_negative_int(raw: str, column: str) -> int:
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise RowParseError(f"{column}: {raw!r} is not an integer") from exc
    if value < 0:
        raise RowParseError(f"{column}: {value} is negative")
    return value


def _non_negative_decimal(raw: str, column: str) -> Decimal:
    try:
        value = Decimal(raw.strip())
    except InvalidOperation as exc:
        raise RowParseError(f"{column}: {raw!r} is not a number") from exc
    if value < 0:
        raise RowParseError(f"{column}: {value} is negative")
    return value


def _bool(raw: str, column: str) -> bool:
    value = raw.strip().lower()
    if value in {"1", "true", "t", "yes"}:
        return True
    if value in {"0", "false", "f", "no"}:
        return False
    raise RowParseError(f"{column}: {raw!r} is not a boolean")


def parse_row(raw: Mapping[str, str]) -> OrderRow:
    validate_columns(list(raw))

    order_date = _date(raw["order_date"], "order_date")
    if order_date is None:
        raise RowParseError("order_date: value is required")

    delivery_date = _date(raw["delivery_date"], "delivery_date")
    if delivery_date is not None and delivery_date < order_date:
        raise RowParseError(f"delivery_date: {delivery_date} precedes order_date {order_date}")

    return OrderRow(
        order_id=raw["order_id"].strip(),
        client_id=raw["client_id"].strip(),
        order_date=order_date,
        delivery_date=delivery_date,
        carrier=raw["carrier"].strip(),
        origin_city=raw["origin_city"].strip(),
        destination_city=raw["destination_city"].strip(),
        status=raw["status"].strip(),
        sku=raw["sku"].strip(),
        product_category=raw["product_category"].strip(),
        quantity=_non_negative_int(raw["quantity"], "quantity"),
        unit_price_usd=_non_negative_decimal(raw["unit_price_usd"], "unit_price_usd"),
        order_value_usd=_non_negative_decimal(raw["order_value_usd"], "order_value_usd"),
        is_promo=_bool(raw["is_promo"], "is_promo"),
        promo_discount_pct=_non_negative_decimal(raw["promo_discount_pct"], "promo_discount_pct"),
        region=raw["region"].strip(),
        warehouse=raw["warehouse"].strip(),
    )


def load_rows(csv_path: Path = DEFAULT_CSV) -> list[OrderRow]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        validate_columns(reader.fieldnames)
        rows = []
        for line_number, raw in enumerate(reader, start=2):
            try:
                rows.append(parse_row(raw))
            except RowParseError as exc:
                raise RowParseError(f"{csv_path.name} line {line_number}: {exc}") from exc
    return rows


COLUMNS = tuple(f.name for f in OrderRow.__dataclass_fields__.values())

UPSERT = f"""
INSERT INTO logistics_orders ({", ".join(COLUMNS)})
VALUES ({", ".join(["%s"] * len(COLUMNS))})
ON CONFLICT (order_id) DO UPDATE SET
{", ".join(f"    {c} = EXCLUDED.{c}" for c in COLUMNS if c != "order_id")}
"""


def apply_schema(connection: psycopg.Connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA_SQL.read_text(encoding="utf-8"))


VERIFY_SQL = "SELECT count(*), min(order_date), max(order_date) FROM logistics_orders"


def verify_load(connection: psycopg.Connection, expected_rows: int) -> tuple[int, date, date]:
    """Read back what landed.

    The row count catches a partial load. The last order date is the dataset
    anchor every relative window in the product resolves against — "last month"
    means December 2025 because of this value — so it is reported rather than
    assumed.
    """
    with connection.cursor() as cursor:
        cursor.execute(VERIFY_SQL)
        count, first, last = cursor.fetchone()

    if count != expected_rows:
        raise SeedError(f"expected {expected_rows} orders after seeding, found {count}")
    return count, first, last


def seed(connection: psycopg.Connection, rows: Iterable[OrderRow]) -> int:
    payload = [astuple(row) for row in rows]
    with connection.cursor() as cursor:
        cursor.executemany(UPSERT, payload)
    return len(payload)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed PostgreSQL from the logistics CSV.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args(argv)

    load_env_file()
    url = os.environ.get("DATABASE_DIRECT_URL")
    if not url:
        print(
            "DATABASE_DIRECT_URL is not set. Copy .env.example to .env and fill it "
            "in, or export it. Schema and seed run against the DIRECT endpoint, "
            "not the pooled one.",
            file=sys.stderr,
        )
        return 1

    # Parse and validate before opening a connection, so bad input can never
    # leave the database half-written.
    try:
        rows = load_rows(args.csv)
    except SeedError as exc:
        print(f"Refusing to seed: {exc}", file=sys.stderr)
        return 1

    with psycopg.connect(url) as connection:
        apply_schema(connection)
        count = seed(connection, rows)
        connection.commit()
        loaded, first, last = verify_load(connection, count)

    print(f"Applied schema and upserted {count} orders from {args.csv}")
    print(f"Verified {loaded} rows in logistics_orders, {first} to {last}")
    print(f"Dataset anchor is {last} — every relative window resolves against it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
