"""Полная первичная загрузка и самостоятельная загрузка staging."""
from datetime import datetime
import time
from db import postgres, clickhouse
from extract import references, movements
from staging.loader import insert_rows
from state.runs import next_batch_id, COLUMNS
from state.watermarks import initial_checkpoint
from transform.quality import run_quality
from load.warehouse import rebuild, count
from load.marts import build


def log(ch, batch, status, started, extracted=0, loaded=0, rejected=0, error=None):
    ch.insert('warehouse_staging.etl_runs', [[batch, 'INITIAL', status, started,
        datetime.now() if status in ('SUCCESS', 'FAILED') else None,
        extracted, loaded, rejected, error, time.time_ns()]], column_names=COLUMNS)


def run(batch_size=10000, staging_only=False):
    ch = clickhouse.connect()
    batch = None
    started = datetime.now()
    extracted = loaded = rejected = 0
    try:
        batch = next_batch_id(ch)
        log(ch, batch, 'RUNNING', started)
        print(f'Начата загрузка: batch_id={batch}')
        with postgres.connect() as pg:
            with pg.transaction():
                with pg.cursor() as cursor:
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                for entity in ('product', 'supplier', 'storage'):
                    n = insert_rows(ch, entity, references.fetch_all(pg, entity), batch)
                    extracted += n
                    print(f'  stg_{entity}: {n}')
                n = 0
                for rows in movements.batches(pg, batch_size):
                    inserted = insert_rows(ch, 'movement', rows, batch)
                    n += inserted
                    extracted += inserted
                    if n % (batch_size * 10) == 0:
                        print(f'  stg_movement: {n} строк')
                print(f'  stg_movement: всего {n}')
        if not staging_only:
            print('Data Quality...')
            stats = run_quality(ch, batch, batch_size, allow_running=True)
            rejected = sum(invalid for _, invalid in stats.values())
            if rejected:
                raise ValueError('Есть ошибки Data Quality; загрузка DWH отменена')
            print('Внимание: полная пересборка DWH')
            rebuild(ch, batch, allow_running=True)
            loaded = count(ch, 'fact_movement')
            print('Пересборка аналитических витрин...')
            build(ch)
            initial_checkpoint(ch, batch)
        log(ch, batch, 'SUCCESS', started, extracted, loaded, rejected)
        print(f'SUCCESS: batch_id={batch}, извлечено={extracted}, фактов={loaded}')
        return batch
    except Exception as exc:
        if batch is not None:
            try:
                log(ch, batch, 'FAILED', started, extracted, loaded, rejected, str(exc)[:1000])
            except Exception as log_exc:
                print(f'Не удалось записать FAILED: {log_exc}')
        raise
    finally:
        ch.close()
