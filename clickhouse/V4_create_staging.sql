-- Warehouse staging and ETL metadata.
-- Execute after the existing ClickHouse DWH DDL.
CREATE DATABASE IF NOT EXISTS warehouse_staging;

CREATE TABLE IF NOT EXISTS warehouse_staging.stg_product
(
    source_id Int64,
    sku Nullable(String),
    product_name Nullable(String),
    category_id Nullable(Int64),
    category_name Nullable(String),
    source_modified_at Nullable(DateTime64(3)),
    extracted_at DateTime64(3),
    batch_id UInt64
)
ENGINE = MergeTree
ORDER BY (batch_id, source_id);

CREATE TABLE IF NOT EXISTS warehouse_staging.stg_supplier
(
    source_id Int64,
    supplier_name Nullable(String),
    tax_number Nullable(String),
    source_modified_at Nullable(DateTime64(3)),
    extracted_at DateTime64(3),
    batch_id UInt64
)
ENGINE = MergeTree
ORDER BY (batch_id, source_id);

CREATE TABLE IF NOT EXISTS warehouse_staging.stg_storage
(
    source_id Int64,
    storage_name Nullable(String),
    address Nullable(String),
    extracted_at DateTime64(3),
    batch_id UInt64
)
ENGINE = MergeTree
ORDER BY (batch_id, source_id);

CREATE TABLE IF NOT EXISTS warehouse_staging.stg_movement
(
    source_item_id Int64,
    operation_id Nullable(Int64),
    operation_type Nullable(String),
    operation_date Nullable(DateTime64(3)),
    product_id Nullable(Int64),
    source_storage_id Nullable(Int64),
    dest_storage_id Nullable(Int64),
    supplier_id Nullable(Int64),
    quantity Nullable(Decimal(18, 3)),
    unit_price Nullable(Decimal(18, 2)),
    extracted_at DateTime64(3),
    batch_id UInt64
)
ENGINE = MergeTree
ORDER BY (batch_id, source_item_id);

CREATE TABLE IF NOT EXISTS warehouse_staging.etl_rejects
(
    batch_id UInt64,
    source_entity String,
    source_id String,
    error_reason String,
    raw_data String,
    rejected_at DateTime64(3)
)
ENGINE = MergeTree
ORDER BY (batch_id, source_entity, source_id);

-- Insert a new version when a run changes status; read current state using FINAL.
CREATE TABLE IF NOT EXISTS warehouse_staging.etl_runs
(
    batch_id UInt64,
    load_type LowCardinality(String),
    status LowCardinality(String),
    started_at DateTime64(3),
    finished_at Nullable(DateTime64(3)),
    extracted_count UInt64,
    loaded_count UInt64,
    rejected_count UInt64,
    error_message Nullable(String),
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY batch_id;

-- One current checkpoint per source. Store values in a source-specific textual format.
-- Insert a newer version only after successful completion of the relevant load.
CREATE TABLE IF NOT EXISTS warehouse_staging.etl_watermarks
(
    source_name String,
    watermark_value String,
    updated_at DateTime64(3),
    batch_id UInt64,
    version UInt64
)
ENGINE = ReplacingMergeTree(version)
ORDER BY source_name;
