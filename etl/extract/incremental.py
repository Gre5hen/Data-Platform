"""Извлечение только новых позиций и изменённых справочников."""
from extract.movements import BASE_SQL
from extract.references import BASE


def fetch_references(pg, entity, checkpoint):
    sql = BASE[entity]
    params = ()
    if checkpoint is not None:
        from datetime import datetime
        dt, ident = checkpoint
        sql += ' WHERE (modified_at, ' + ('p.id' if entity == 'product' else 's.id') + ') > (%s, %s)'
        # Уточняем поле таблицы: p.modified_at или s.modified_at.
        sql = sql.replace('(modified_at, ', '(' + ('p.modified_at' if entity == 'product' else 's.modified_at') + ', ')
        params = (datetime.fromisoformat(dt), ident)
    with pg.cursor() as cur:
        cur.execute(sql + ' ORDER BY source_modified_at, source_id', params)
        return cur.fetchall()


def movement_batches(pg, after_item, batch_size):
    # Верхняя граница фиксируется транзакцией REPEATABLE READ.
    with pg.cursor(name='incremental_movement_stream') as cur:
        cur.execute(BASE_SQL + ' WHERE oi.id > %s ORDER BY oi.id', (after_item,))
        while True:
            rows = cur.fetchmany(batch_size)
            if not rows:
                return
            yield rows
