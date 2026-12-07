"""Сравнение времени выполнения аналитических запросов с получением всех строк."""
import csv
import sys
from pathlib import Path
from statistics import mean, median
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'etl'))
from db.postgres import connect as connect_pg
from db.clickhouse import connect as connect_ch

WARMUP = 2
RUNS = 10
TASKS = ['product_turnover', 'operation_types', 'supplier_ranking']


def read_queries(filename):
    return [q.strip() for q in (HERE / filename).read_text(encoding='utf-8').split(';') if q.strip()]


def run_pg(pg, sql):
    with pg.cursor() as cursor:
        cursor.execute(sql)
        return [tuple(row.values()) for row in cursor.fetchall()]


def run_ch(ch, sql):
    return [tuple(row) for row in ch.query(sql, settings={'use_query_cache': 0}).result_rows]


def timed(run, sql):
    start = perf_counter()
    rows = run(sql)
    return (perf_counter() - start) * 1000, rows


def save_csv(filename, rows):
    with (HERE / filename).open('w', newline='', encoding='utf-8-sig') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    pg_queries = read_queries('postgresql_queries.sql')
    ch_queries = read_queries('clickhouse_queries.sql')
    assert len(pg_queries) == len(ch_queries) == len(TASKS)
    summary, measurements = [], []
    with connect_pg() as pg:
        pg.autocommit = True
        ch = connect_ch()
        try:
            pg_run = lambda sql: run_pg(pg, sql)
            ch_run = lambda sql: run_ch(ch, sql)
            pg_count = pg_run('SELECT count(*) FROM operation_item')[0][0]
            ch_count, ch_unique = ch_run('SELECT count(*), uniqExact(source_item_id) FROM warehouse_dwh.fact_movement')[
                0]
            print(f'PostgreSQL items: {pg_count}; ClickHouse facts: {ch_count}; unique: {ch_unique}')
            if not pg_count or pg_count != ch_count or ch_count != ch_unique:
                raise RuntimeError('Data counts differ, or facts are duplicated/empty. Check ETL.')
            for task, pq, cq in zip(TASKS, pg_queries, ch_queries):
                expected = pg_run(pq)
                if not expected or expected != ch_run(cq):
                    raise RuntimeError(f'{task}: results differ or are empty. Check data before benchmarking.')
                print(f'\n{task}: results match ({len(expected)} rows)', flush=True)
                engines = [('PostgreSQL', pg_run, pq), ('ClickHouse', ch_run, cq)]
                for _ in range(WARMUP):
                    for _, run, sql in engines:
                        run(sql)
                times = {name: [] for name, _, _ in engines}
                for i in range(RUNS):
                    # Alternate execution order to reduce systematic order bias.
                    for name, run, sql in (engines if i % 2 == 0 else engines[::-1]):
                        ms, rows = timed(run, sql)
                        if rows != expected:
                            raise RuntimeError(f'{task}: {name} result changed during measurement')
                        times[name].append(ms)
                        measurements.append(dict(task=task, engine=name, run=i + 1, elapsed_ms=round(ms, 3)))
                        print(f'  {i + 1:02d} {name}: {ms:.2f} ms', flush=True)
                result = dict(task=task, source_items=pg_count, result_rows=len(expected), runs=RUNS)
                for name, values in times.items():
                    prefix = 'pg' if name == 'PostgreSQL' else 'ch'
                    for label, fn in [('mean', mean), ('median', median), ('min', min), ('max', max)]:
                        result[f'{prefix}_{label}_ms'] = round(fn(values), 3)
                result['speedup_pg_over_ch'] = round(median(times['PostgreSQL']) / median(times['ClickHouse']), 3)
                summary.append(result)
                print(f"  Median speedup PG/CH: {result['speedup_pg_over_ch']}x")
        finally:
            ch.close()
    save_csv('results.csv', summary)
    save_csv('measurements.csv', measurements)
    print('\nCompleted. results.csv and measurements.csv saved.')


if __name__ == '__main__':
    main()
