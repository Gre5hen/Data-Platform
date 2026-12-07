"""Чекпоинты только после успешного полного ETL."""
from datetime import datetime
import json
import time

TABLE = 'warehouse_staging.etl_watermarks'


def read(ch, name):
    rows = ch.query(f"SELECT watermark_value FROM {TABLE} FINAL WHERE source_name = {{name:String}}", parameters={'name': name}).result_rows
    return json.loads(rows[0][0]) if rows else None


def write(ch, name, value, batch_id):
    ch.insert(TABLE, [[name, json.dumps(value, ensure_ascii=False), datetime.now(), batch_id, time.time_ns()]],
              column_names=['source_name', 'watermark_value', 'updated_at', 'batch_id', 'version'])


def initial_checkpoint(ch, batch_id):
    """Чекпоинт точно по загруженному initial batch, не по текущему PostgreSQL."""
    last_item = ch.query('SELECT max(source_item_id) FROM warehouse_staging.stg_movement WHERE batch_id={b:UInt64}', parameters={'b': batch_id}).result_rows[0][0]
    write(ch, 'movement_item', int(last_item), batch_id)
    for entity in ('product', 'supplier'):
        result = ch.query(f"""SELECT source_modified_at, source_id
            FROM warehouse_staging.stg_{entity} WHERE batch_id={{b:UInt64}}
            ORDER BY source_modified_at DESC, source_id DESC LIMIT 1""", parameters={'b': batch_id}).result_rows
        if result:
            dt, ident = result[0]
            write(ch, entity, [dt.isoformat(timespec='microseconds'), int(ident)], batch_id)
