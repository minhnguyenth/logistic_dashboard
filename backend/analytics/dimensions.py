"""Whitelisted grouping columns and time grains.

Nothing from a request — or from the model — ever reaches SQL as an identifier.
Callers choose an enum member; the compiler maps it to a fixed column name.
"""

from __future__ import annotations

from enum import Enum


class Dimension(str, Enum):
    CARRIER = "carrier"
    REGION = "region"
    WAREHOUSE = "warehouse"
    ORIGIN_CITY = "origin_city"
    DESTINATION_CITY = "destination_city"
    PRODUCT_CATEGORY = "product_category"
    STATUS = "status"
    CLIENT_ID = "client_id"
    SKU = "sku"


class Granularity(str, Enum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"


#: Enum value to physical column. Identical today, but the indirection is what
#: keeps the column list a whitelist rather than a convention.
COLUMNS: dict[Dimension, str] = {d: d.value for d in Dimension}

TRUNCATIONS: dict[Granularity, str] = {g: g.value for g in Granularity}

LABELS: dict[Dimension, str] = {
    Dimension.CARRIER: "Carrier",
    Dimension.REGION: "Region",
    Dimension.WAREHOUSE: "Warehouse",
    Dimension.ORIGIN_CITY: "Origin city",
    Dimension.DESTINATION_CITY: "Destination city",
    Dimension.PRODUCT_CATEGORY: "Product category",
    Dimension.STATUS: "Status",
    Dimension.CLIENT_ID: "Client",
    Dimension.SKU: "SKU",
}
