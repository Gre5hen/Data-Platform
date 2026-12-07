"""DQ изменений: ссылки проверяем на полный набор DWH + текущий batch."""
from transform.quality import rows_for_batch, REJECT_COLUMNS
from transform.validation import validate_reference, validate_movement
from datetime import datetime
import json


def validate(ch, batch_id, chunk_size=10000):
    ids = {}
    for entity in ('product', 'supplier', 'storage'):
        rows = ch.query(f'SELECT {entity}_id FROM warehouse_dwh.dim_{entity} FINAL').result_rows if entity in (
            'product', 'supplier') else ch.query('SELECT storage_id FROM warehouse_dwh.dim_storage').result_rows
        ids[entity] = {r[0] for r in rows}
        ids[entity].update(r[0] for r in
                           ch.query(f'SELECT source_id FROM warehouse_staging.stg_{entity} WHERE batch_id={{b:UInt64}}',
                                    parameters={'b': batch_id}).result_rows)
    existing = {(e, i) for e, i in
                ch.query('SELECT source_entity, source_id FROM warehouse_staging.etl_rejects WHERE batch_id={b:UInt64}',
                         parameters={'b': batch_id}).result_rows}
    stats = {}
    for entity in ('product', 'supplier', 'storage', 'movement'):
        offset = total = invalid = 0
        seen = set()
        while True:
            rows = rows_for_batch(ch, entity, batch_id, chunk_size, offset)
            if not rows: break
            rejects = []
            for row in rows:
                key = row['source_item_id'] if entity == 'movement' else row['source_id']
                errors = validate_movement(row, ids) if entity == 'movement' else validate_reference(entity, row)
                if key in seen: errors.append('Повторный идентификатор внутри batch')
                seen.add(key)
                if errors:
                    invalid += 1
                    if (entity, str(key)) not in existing:
                        rejects.append([batch_id, entity, str(key), '; '.join(errors),
                                        json.dumps(row, ensure_ascii=False, default=str), datetime.now()])
                        existing.add((entity, str(key)))
            if rejects: ch.insert('warehouse_staging.etl_rejects', rejects, column_names=REJECT_COLUMNS)
            total += len(rows)
            offset += len(rows)
        stats[entity] = (total, invalid)
        print(f'  {entity}: {total} проверено, {invalid} ошибок')
    if any(bad for total, bad in stats.values()):
        raise ValueError('В инкрементальной партии есть ошибки Data Quality; DWH не изменено')
    return stats
