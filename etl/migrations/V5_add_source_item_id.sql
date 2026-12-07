ALTER TABLE warehouse_dwh.fact_movement ADD COLUMN IF NOT EXISTS source_item_id Int64 DEFAULT 0;
