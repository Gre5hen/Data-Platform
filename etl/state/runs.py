"""Статусы запусков ETL. ReplacingMergeTree хранит версии состояния."""

COLUMNS = ["batch_id", "load_type", "status", "started_at", "finished_at",
           "extracted_count", "loaded_count", "rejected_count", "error_message", "version"]


def next_batch_id(ch):
    value = ch.query("SELECT ifNull(max(batch_id), 0) FROM warehouse_staging.etl_runs").result_rows[0][0]
    return int(value) + 1
