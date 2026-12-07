CREATE DATABASE IF NOT EXISTS warehouse_dwh;

CREATE TABLE IF NOT EXISTS warehouse_dwh.dim_operation
(
    operation_key UInt64,
    operation_id Int64,
    operation_type LowCardinality(String),
    operation_date DateTime64(3),
    operation_year UInt16,
    operation_quarter UInt8,
    operation_month UInt8,
    operation_day UInt8
)
ENGINE = MergeTree
ORDER BY operation_key;

CREATE TABLE IF NOT EXISTS warehouse_dwh.dim_product
(
    product_key UInt64,
    product_id Int64,
    sku String,
    product_name String,
    category_id Int64,
    category_name String,
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY product_key;

CREATE TABLE IF NOT EXISTS warehouse_dwh.dim_supplier
(
    supplier_key UInt64,
    supplier_id Int64,
    supplier_name String,
    tax_number String,
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY supplier_key;

CREATE TABLE IF NOT EXISTS warehouse_dwh.dim_storage
(
    storage_key UInt64,
    storage_id Int64,
    storage_name String,
    address String
)
ENGINE = MergeTree
ORDER BY storage_key;
