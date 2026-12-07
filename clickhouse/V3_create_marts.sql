CREATE TABLE IF NOT EXISTS warehouse_dwh.mart_product_turnover
(
    product_key UInt64,
    period_date Date,
    received_qty Decimal(24, 3),
    shipped_qty Decimal(24, 3),
    transferred_qty Decimal(24, 3),
    receipt_amount Decimal(24, 2),
    shipment_amount Decimal(24, 2)
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(period_date)
ORDER BY (product_key, period_date);

CREATE TABLE IF NOT EXISTS warehouse_dwh.mart_transfer_routes
(
    source_storage_key UInt64,
    dest_storage_key UInt64,
    product_key UInt64,
    period_date Date,
    transfer_qty Decimal(24, 3),
    transfer_item_count UInt64
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(period_date)
ORDER BY (source_storage_key, dest_storage_key, product_key, period_date);
