CREATE TABLE IF NOT EXISTS warehouse_dwh.fact_movement
(
    operation_key UInt64,
    product_key UInt64,
    source_storage_key Nullable(UInt64),
    dest_storage_key Nullable(UInt64),
    supplier_key Nullable(UInt64),
    quantity Decimal(18, 3),
    unit_price Decimal(18, 2),
    total_amount Decimal(24, 2)
)
ENGINE = MergeTree
ORDER BY (product_key, operation_key);
