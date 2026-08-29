"""Pure parsing rules for the source CSV — no database required."""

from datetime import date
from decimal import Decimal

import pytest

from scripts.seed_db import MissingColumnsError, RowParseError, parse_row, validate_columns

VALID_ROW = {
    "client_id": "CL-1023",
    "order_id": "ORD-2026-267300-0001",
    "order_date": "2025-10-19",
    "delivery_date": "2025-10-22",
    "carrier": "DHL",
    "origin_city": "London, UK",
    "destination_city": "Leeds, UK",
    "status": "delivered",
    "sku": "PAPER-0197",
    "product_category": "PAPER",
    "quantity": "2",
    "unit_price_usd": "13.11",
    "order_value_usd": "26.22",
    "is_promo": "0",
    "promo_discount_pct": "0",
    "region": "UK",
    "warehouse": "LON-FC1",
}


def test_parses_a_complete_row_into_typed_values():
    row = parse_row(VALID_ROW)

    assert row.order_id == "ORD-2026-267300-0001"
    assert row.order_date == date(2025, 10, 19)
    assert row.delivery_date == date(2025, 10, 22)
    assert row.quantity == 2
    assert row.unit_price_usd == Decimal("13.11")
    assert row.is_promo is False


def test_treats_a_blank_delivery_date_as_not_yet_delivered():
    row = parse_row({**VALID_ROW, "delivery_date": "", "status": "in_transit"})

    assert row.delivery_date is None


def test_reads_is_promo_one_as_true():
    assert parse_row({**VALID_ROW, "is_promo": "1"}).is_promo is True


def test_rejects_an_unparseable_date():
    with pytest.raises(RowParseError, match="order_date"):
        parse_row({**VALID_ROW, "order_date": "19/10/2025"})


def test_rejects_a_negative_quantity():
    with pytest.raises(RowParseError, match="quantity"):
        parse_row({**VALID_ROW, "quantity": "-1"})


def test_rejects_a_negative_order_value():
    with pytest.raises(RowParseError, match="order_value_usd"):
        parse_row({**VALID_ROW, "order_value_usd": "-0.01"})


def test_rejects_a_delivery_date_before_the_order_date():
    with pytest.raises(RowParseError, match="delivery_date"):
        parse_row({**VALID_ROW, "delivery_date": "2025-10-18"})


def test_names_every_missing_column():
    with pytest.raises(MissingColumnsError, match="carrier"):
        validate_columns([c for c in VALID_ROW if c != "carrier"])


def test_accepts_the_exact_column_set():
    validate_columns(list(VALID_ROW))


def test_cli_reports_bad_data_without_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_DIRECT_URL", "postgresql://unused")
    broken = tmp_path / "broken.csv"
    broken.write_text(
        ",".join(VALID_ROW) + "\n" + ",".join({**VALID_ROW, "quantity": "-3"}.values()) + "\n"
    )

    from scripts.seed_db import main

    exit_code = main(["--csv", str(broken)])

    assert exit_code == 1
    assert "quantity" in capsys.readouterr().err


def test_cli_reads_the_database_url_from_a_dotenv_file(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_DIRECT_URL", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("DATABASE_DIRECT_URL=postgresql://u:p@h/db?a=1&b=2\n")
    broken = tmp_path / "broken.csv"
    broken.write_text(",".join(VALID_ROW) + "\n" + ",".join({**VALID_ROW, "quantity": "-3"}.values()) + "\n")

    from scripts.seed_db import main

    exit_code = main(["--csv", str(broken)])

    # Reaching CSV validation proves the URL was picked up from .env.
    assert exit_code == 1
    assert "is not set" not in capsys.readouterr().err
