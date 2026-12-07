"""Проверка одного staging batch и запись ошибочных строк в карантин."""
from datetime import datetime
import json
from transform.validation import validate_reference, validate_movement

TABLE_COLUMNS = {
    "product": ["source_id", "sku", "product_name", "category_id", "category_name"],
    "supplier": ["source_id", "supplier_name", "tax_number"],
    "storage": ["source_id", "storage_name", "address"],
    "movement": ["source_item_id", "operation_id", "operation_type", "operation_date", "product_id", "source_storage_id", "dest_storage_id", "supplier_id", "quantity", "unit_price"],
}
REJECT_COLUMNS = ["batch_id", "source_entity", "source_id", "error_reason", "raw_data", "rejected_at"]


def rows_for_batch(ch, entity, batch_id, limit, offset):
    columns = TABLE_COLUMNS[entity]
    sql = f"SELECT {', '.join(columns)} FROM warehouse_staging.stg_{entity} WHERE batch_id = {{batch:UInt64}} ORDER BY {('source_item_id' if entity == 'movement' else 'source_id')} LIMIT {{lim:UInt32}} OFFSET {{off:UInt64}}"
    data = ch.query(sql, parameters={"batch": batch_id, "lim": limit, "off": offset}).result_rows
    return [dict(zip(columns, row)) for row in data]


def run_quality(ch, batch_id, chunk_size=10000, *, allow_running=False):
    status = "('SUCCESS', 'RUNNING')" if allow_running else "('SUCCESS')"
    exists = ch.query(f"SELECT count() FROM warehouse_staging.etl_runs FINAL WHERE batch_id = {{b:UInt64}} AND status IN {status} AND load_type = 'INITIAL'", parameters={"b": batch_id}).result_rows[0][0]
    if not exists:
        raise ValueError("Указанный batch_id не найден среди успешно завершённых staging-загрузок")
    # Справочники небольшие; для проверки внешних ключей достаточно наборов ID.
    ids = {}
    for entity in ("product", "supplier", "storage"):
        sql = f"SELECT source_id FROM warehouse_staging.stg_{entity} WHERE batch_id = {{b:UInt64}}"
        ids[entity] = {row[0] for row in ch.query(sql, parameters={"b": batch_id}).result_rows}
    existing = {(str(e), str(i)) for e, i in ch.query(
        "SELECT source_entity, source_id FROM warehouse_staging.etl_rejects WHERE batch_id = {b:UInt64}",
        parameters={"b": batch_id}).result_rows}
    stats = {}
    for entity in ("product", "supplier", "storage", "movement"):
        offset = total = invalid = 0
        seen = set()
        while True:
            rows = rows_for_batch(ch, entity, batch_id, chunk_size, offset)
            if not rows:
                break
            rejects = []
            for row in rows:
                key = row["source_item_id"] if entity == "movement" else row["source_id"]
                errors = validate_movement(row, ids) if entity == "movement" else validate_reference(entity, row)
                if key in seen:
                    errors.append("Повторный идентификатор внутри batch")
                seen.add(key)
                if errors:
                    invalid += 1
                    identity = (entity, str(key))
                    if identity not in existing:
                        rejects.append([batch_id, entity, str(key), "; ".join(errors), json.dumps(row, ensure_ascii=False, default=str), datetime.now()])
                        existing.add(identity)
            if rejects:
                ch.insert("warehouse_staging.etl_rejects", rejects, column_names=REJECT_COLUMNS)
            total += len(rows)
            offset += len(rows)
            if entity == "movement" and total % (chunk_size * 10) == 0:
                print(f"  Проверено движений: {total}")
        stats[entity] = (total, invalid)
        print(f"  {entity}: проверено={total}, ошибок={invalid}, корректно={total-invalid}")
    print("Проверка завершена. Ошибки сохранены в etl_rejects; DWH не изменялся.")
    print("Повторный запуск проверки не дублирует карантин для тех же entity/source_id.")
    return stats
