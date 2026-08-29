-- Schema for the logistics dataset. Applied by scripts/seed_db.py against the
-- DIRECT database URL. Safe to re-run.

CREATE TABLE IF NOT EXISTS logistics_orders (
    order_id            text PRIMARY KEY,
    client_id           text        NOT NULL,
    order_date          date        NOT NULL,
    delivery_date       date,
    carrier             text        NOT NULL,
    origin_city         text        NOT NULL,
    destination_city    text        NOT NULL,
    status              text        NOT NULL,
    sku                 text        NOT NULL,
    product_category    text        NOT NULL,
    quantity            integer     NOT NULL CHECK (quantity >= 0),
    unit_price_usd      numeric(10, 2) NOT NULL CHECK (unit_price_usd >= 0),
    order_value_usd     numeric(12, 2) NOT NULL CHECK (order_value_usd >= 0),
    is_promo            boolean     NOT NULL,
    promo_discount_pct  numeric(5, 2) NOT NULL CHECK (promo_discount_pct >= 0),
    region              text        NOT NULL,
    warehouse           text        NOT NULL,

    CONSTRAINT status_is_known CHECK (
        status IN ('delivered', 'delayed', 'in_transit', 'exception', 'canceled')
    ),
    CONSTRAINT delivery_not_before_order CHECK (
        delivery_date IS NULL OR delivery_date >= order_date
    )
);

-- At 400 rows these do not change any plan. They record the access patterns the
-- query layer is built around: every question filters a date range, and most
-- group by status or a categorical dimension.
CREATE INDEX IF NOT EXISTS logistics_orders_order_date_idx ON logistics_orders (order_date);
CREATE INDEX IF NOT EXISTS logistics_orders_status_idx     ON logistics_orders (status);

-- Derived fields live here and ONLY here. Both the dashboard endpoints and the
-- AI query tool read this view, so the two paths cannot disagree about what
-- "late" means.
--
--   is_late                  the dataset labels delays in `status`; there is no
--                            promised-delivery or SLA column to compute against.
--   is_performance_completed the population for on-time rate and average
--                            delivery time. Excludes `exception` (a delivery
--                            anomaly, not a schedule miss), and `in_transit` /
--                            `canceled`, which have no delivery_date at all.
--                            All five statuses stay visible in the dashboard's
--                            reconciliation row so the totals still add up.
--   delivery_days            actual transit time whenever a delivery happened,
--                            including `exception` rows. Average delivery time
--                            is reported over this whole population (370 rows,
--                            3.83 days), which is deliberately wider than
--                            is_performance_completed (359 rows, 3.69). Each
--                            metric publishes its own sample size so the two
--                            populations are visible side by side rather than
--                            silently different.
DROP VIEW IF EXISTS logistics_orders_enriched;

CREATE VIEW logistics_orders_enriched AS
SELECT
    o.*,
    (o.status = 'delayed')                        AS is_late,
    (o.status IN ('delivered', 'delayed'))        AS is_performance_completed,
    (o.delivery_date - o.order_date)              AS delivery_days
FROM logistics_orders AS o;
