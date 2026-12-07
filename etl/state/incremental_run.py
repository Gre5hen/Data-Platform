"""Полный цикл incremental. Запуск только одного экземпляра."""
from datetime import datetime
import time
from db import postgres, clickhouse
from state.runs import next_batch_id, COLUMNS
from state.watermarks import read, write as save_checkpoint, initial_checkpoint
from extract.incremental import fetch_references, movement_batches
from staging.loader import insert_rows
from transform.incremental_quality import validate
from load.incremental import apply
from load.marts import build


def log(ch, batch, status, started, extracted=0,
        loaded=0, rejected=0, error=None):
    ch.insert('warehouse_staging.etl_runs', [[
        batch, 'INCREMENTAL', status, started,
        datetime.now() if status in ('SUCCESS', 'FAILED') else None,
        extracted, loaded, rejected, error, time.time_ns()
    ]], column_names=COLUMNS)

def bootstrap(batch_id):
    ch = clickhouse.connect()
    try:
        if read(ch, 'movement_item') is not None:
            raise ValueError('Watermark уже существует: bootstrap повторять нельзя')

        missing = ch.query('SELECT count() FROM warehouse_dwh.fact_movement WHERE source_item_id=0').result_rows[0][0]
        if missing:
            raise ValueError(
                f'{missing} старых фактов без source_item_id. Выполни load-initial --batch-id {batch_id}, затем build-marts')
        n = ch.query('SELECT count() FROM warehouse_staging.stg_movement WHERE batch_id={b:UInt64}',
                     parameters={'b': batch_id}).result_rows[0][0]
        facts = ch.query('SELECT count() FROM warehouse_dwh.fact_movement').result_rows[0][0]
        unique = ch.query('SELECT uniqExact(source_item_id) FROM warehouse_dwh.fact_movement').result_rows[0][0]
        if n == 0 or n != facts or unique != facts:
            raise ValueError(f'Не совпадает staging={n} и DWH={facts}; bootstrap остановлен')
        initial_checkpoint(ch, batch_id)
        print(f'Bootstrap завершён: исходная партия {batch_id}, фактов {facts}')
    finally:
        ch.close()


def run(batch_size=10000):
    ch = clickhouse.connect();
    batch = None;
    extracted = 0;
    started = datetime.now()
    try:
        last_item = read(ch, 'movement_item')
        if last_item is None: raise ValueError('Сначала выполни bootstrap-watermarks')
        checkpoints = {entity: read(ch, entity) for entity in ('product', 'supplier')}
        if any(v is None for v in checkpoints.values()):
            raise ValueError('Отсутствует watermark справочника')
        batch = next_batch_id(ch)
        log(ch, batch, 'RUNNING', started)
        print(f'Incremental batch_id={batch}, после source_item_id={last_item}')
        maxima = {}
        with postgres.connect() as pg:
            with pg.transaction():
                with pg.cursor() as cur:
                    cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                for entity in ('product', 'supplier'):
                    rows = fetch_references(pg, entity, checkpoints[entity])
                    extracted += insert_rows(ch, entity, rows, batch)
                    if rows:
                        last = rows[-1]
                        maxima[entity] = [last['source_modified_at'].isoformat(timespec='microseconds'),
                                          last['source_id']]
                    print(f'  {entity}: {len(rows)} изменений')
                count = 0
                last_id = last_item
                for rows in movement_batches(pg, last_item, batch_size):
                    count += insert_rows(ch, 'movement', rows, batch)
                    last_id = rows[-1]['source_item_id']
                    if count % (batch_size * 10) == 0:
                        print(f'  movement: {count}')
                extracted += count
                maxima['movement_item'] = last_id
                print(f'  movement: всего {count}')
        validate(ch, batch)
        before = ch.query('SELECT count() FROM warehouse_dwh.fact_movement').result_rows[0][0]
        apply(ch, batch)
        after = ch.query('SELECT count() FROM warehouse_dwh.fact_movement').result_rows[0][0]

        missing = ch.query("""SELECT count() FROM warehouse_staging.stg_movement m
            LEFT JOIN warehouse_dwh.fact_movement f ON m.source_item_id=f.source_item_id
            WHERE m.batch_id={b:UInt64} AND f.source_item_id IS NULL
            SETTINGS join_use_nulls=1""", parameters={'b': batch}).result_rows[0][0]
        if missing:
            raise RuntimeError(f'Не загружено {missing} позиций из batch')
        build(ch)
        # В случае сбоя между отдельными записями watermark повторная обработка безопасна
        # благодаря source_item_id и SCD1; watermark только двигается вперёд.
        for entity, value in maxima.items():
            old = read(ch, entity)
            if old is None or value > old:
                save_checkpoint(ch, entity, value, batch)
        log(ch, batch, 'SUCCESS', started, extracted, after - before)
        print(f'SUCCESS: batch_id={batch}, извлечено={extracted}, новых фактов={after - before}')

    except Exception as exc:
        if batch is not None:
            try:
                rejected = ch.query(
                    """SELECT count()
                       FROM warehouse_staging.etl_rejects
                       WHERE batch_id={b:UInt64}""",
                    parameters={'b': batch}
                ).result_rows[0][0]

                log(
                    ch, batch, 'FAILED', started,
                    extracted=extracted,
                    loaded=0,
                    rejected=rejected,
                    error=str(exc)[:1000]
                )
            except Exception as error:
                print(f'Не удалось записать FAILED: {error}')
        raise
    finally:
        ch.close()
