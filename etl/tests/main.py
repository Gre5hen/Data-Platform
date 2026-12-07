
"""Run from etl directory: python -m tests.main. Stop other ETL/generator processes."""
from datetime import datetime
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch
from db import clickhouse, postgres
from extract.movements import BASE_SQL
from state import incremental_run as runner
from state.watermarks import read, write

D = 'warehouse_dwh'
S = 'warehouse_staging'


def rows(ch, sql):
    return ch.query(sql).result_rows


def one(ch, sql):
    return rows(ch, sql)[0][0]


def equal(actual, expected):
    if actual != expected:
        raise AssertionError(f'actual={actual!r}, expected={expected!r}')


class Sandbox:
    """Redirect existing ETL SQL and inserts into two disposable databases."""

    def __init__(self, ch):
        self.ch = ch
        suffix = uuid4().hex[:12]
        self.names = {
            D: 'etl_test_dwh_' + suffix,
            S: 'etl_test_stg_' + suffix
        }
        self.created = []

    def rewrite(self, sql):
        for source, target in self.names.items():
            sql = sql.replace(source + '.', target + '.')
        return sql

    def query(self, sql, *a, **kw):
        return self.ch.query(self.rewrite(sql), *a, **kw)

    def command(self, sql, *a, **kw):
        return self.ch.command(self.rewrite(sql), *a, **kw)

    def insert(self, table, *a, **kw):
        return self.ch.insert(self.rewrite(table), *a, **kw)

    def close(self):
        pass

    def setup(self):
        for source, target in self.names.items():
            self.ch.command(f'CREATE DATABASE {target}')
            self.created.append(target)

            tables = rows(self.ch, f'SHOW TABLES FROM {source}')

            for (table,) in tables:
                self.ch.command(
                    f'CREATE TABLE {target}.{table} AS {source}.{table}'
                )

        for entity in ('product', 'supplier', 'storage'):
            final = ' FINAL' if entity != 'storage' else ''

            projection = (
                '* REPLACE (toUInt64(0) AS version)'
                if entity != 'storage'
                else '*'
            )

            self.ch.command(
                f'INSERT INTO {self.names[D]}.dim_{entity} '
                f'SELECT {projection} FROM {D}.dim_{entity}{final}'
            )

        for name, value in [
            ('movement_item', 0),
            ('product', ['2000-01-01T00:00:00.000000', 0]),
            ('supplier', ['2000-01-01T00:00:00.000000', 0])
        ]:
            write(self, name, value, 0)

    def cleanup(self):
        errors = []

        for name in reversed(self.created):
            try:
                self.ch.command(f'DROP DATABASE {name} SYNC')
            except Exception as exc:
                errors.append(f'{name}: {exc}')

        if errors:
            raise RuntimeError('Cleanup failed: ' + '; '.join(errors))


def main():
    ch = clickhouse.connect()
    failures = []
    results = []

    def test(name, fn):
        try:
            fn()
            results.append(True)
            print(f'PASS: {name}')
        except Exception as exc:
            results.append(False)
            failures.append(name)
            print(f'FAIL: {name}: {exc}')

    try:
        with postgres.connect() as pg:
            with pg.cursor() as cur:
                cur.execute(
                    'SET TRANSACTION ISOLATION LEVEL '
                    'REPEATABLE READ, READ ONLY'
                )

                cur.execute(
                    'SELECT count(*) n,max(id) last FROM operation_item'
                )
                source = cur.fetchone()

                cur.execute(
                    'SELECT operation_type,count(*) n,sum(quantity) qty '
                    'FROM (' + BASE_SQL + ') q GROUP BY operation_type'
                )

                pg_totals = {
                    r['operation_type']: (r['n'], r['qty'])
                    for r in cur.fetchall()
                }

                cur.execute(BASE_SQL + ' ORDER BY oi.id LIMIT 2')
                sample = cur.fetchall()

                cur.execute('SELECT p.id,p.name FROM product p')
                products = {
                    r['id']: r['name'] for r in cur.fetchall()
                }

                cur.execute('SELECT id,name FROM supplier')
                suppliers = {
                    r['id']: r['name'] for r in cur.fetchall()
                }

        # 1. Completeness and source aggregates

        def completeness():
            equal(
                one(ch, f'SELECT count() FROM {D}.fact_movement'),
                source['n']
            )

            totals = rows(ch, f"""
                SELECT o.operation_type, count(), sum(f.quantity)
                FROM {D}.fact_movement f
                JOIN {D}.dim_operation o
                    ON f.operation_key = o.operation_key
                GROUP BY o.operation_type
            """)

            equal(
                {k: (n, q) for k, n, q in totals},
                pg_totals
            )

        test('Completeness and source aggregates', completeness)

        # 2. Unique facts

        test(
            'Unique facts',
            lambda: equal(*rows(ch, f"""
                SELECT count(), uniqExact(source_item_id)
                FROM {D}.fact_movement
            """)[0])
        )

        # 3. Referential integrity

        def integrity():
            for entity, col in [
                ('operation', 'operation_key'),
                ('product', 'product_key'),
                ('storage', 'source_storage_key'),
                ('storage', 'dest_storage_key'),
                ('supplier', 'supplier_key')
            ]:
                key = entity + '_key'
                final = (
                    ' FINAL'
                    if entity in ('product', 'supplier')
                    else ''
                )

                equal(one(ch, f"""
                    SELECT count()
                    FROM {D}.fact_movement
                    WHERE {col} IS NOT NULL
                      AND {col} NOT IN (
                          SELECT {key}
                          FROM {D}.dim_{entity}{final}
                      )
                """), 0)

        test('Referential integrity', integrity)

        # 4. Turnover mart

        def turnover():
            expected = rows(ch, f"""
                SELECT
                    sumIf(f.quantity, o.operation_type='RECEIPT'),
                    sumIf(f.quantity, o.operation_type='SHIPMENT'),
                    sumIf(f.quantity, o.operation_type='TRANSFER'),
                    sumIf(f.total_amount, o.operation_type='RECEIPT'),
                    sumIf(f.total_amount, o.operation_type='SHIPMENT')
                FROM {D}.fact_movement f
                JOIN {D}.dim_operation o
                    ON f.operation_key=o.operation_key
            """)

            actual = rows(ch, f"""
                SELECT
                    sum(received_qty),
                    sum(shipped_qty),
                    sum(transferred_qty),
                    sum(receipt_amount),
                    sum(shipment_amount)
                FROM {D}.mart_product_turnover
            """)

            equal(actual, expected)

        test('Turnover mart totals', turnover)

        # 5. Transfer mart

        def transfer():
            actual = rows(ch, f"""
                SELECT sum(transfer_item_count), sum(transfer_qty)
                FROM {D}.mart_transfer_routes
            """)

            expected = rows(ch, f"""
                SELECT count(), sum(f.quantity)
                FROM {D}.fact_movement f
                JOIN {D}.dim_operation o
                    ON f.operation_key=o.operation_key
                WHERE o.operation_type='TRANSFER'
            """)

            equal(actual, expected)

        test('Transfer mart totals', transfer)

        # 6. Movement watermark

        test(
            'Movement watermark',
            lambda: equal(
                read(ch, 'movement_item'),
                source['last']
            )
        )

        # 7. Current reference names

        def reference_names():
            equal(
                dict(rows(ch, f"""
                    SELECT product_id, product_name
                    FROM {D}.dim_product FINAL
                """)),
                products
            )

            equal(
                dict(rows(ch, f"""
                    SELECT supplier_id, supplier_name
                    FROM {D}.dim_supplier FINAL
                """)),
                suppliers
            )

        test('Current reference names', reference_names)

        # Isolated integration tests

        box = Sandbox(ch)

        try:
            box.setup()

            if len(sample) < 2:
                raise ValueError('Need two source rows')

            def count():
                return one(
                    box,
                    f'SELECT count() FROM {D}.fact_movement'
                )

            first = dict(sample[0])
            second = dict(sample[1])

            first['source_item_id'] = 1
            second['source_item_id'] = 2

            def execute(movements=(), refs=None, fail=False):
                refs = refs or {}
                original = runner.build

                def broken(client):
                    raise RuntimeError('TEST failure after DWH load')

                with (
                    patch.object(
                        runner.clickhouse,
                        'connect',
                        return_value=box
                    ),
                    patch.object(
                        runner,
                        'fetch_references',
                        side_effect=lambda pg, e, w: refs.get(e, [])
                    ),
                    patch.object(
                        runner,
                        'movement_batches',
                        side_effect=lambda pg, last, size: iter(
                            [[
                                r for r in movements
                                if r['source_item_id'] > last
                            ]]
                            if any(
                                r['source_item_id'] > last
                                for r in movements
                            )
                            else []
                        )
                    ),
                    patch.object(
                        runner,
                        'build',
                        side_effect=broken if fail else original
                    )
                ):
                    runner.run(10000)

            # 8. Valid incremental load

            def initial_delta():
                execute([first])
                equal(count(), 1)
                equal(read(box, 'movement_item'), 1)

            test(
                'Valid incremental batch (isolated, mocked extraction)',
                initial_delta
            )

            # 9. Idempotency

            def idem():
                execute([first])
                equal(count(), 1)
                equal(read(box, 'movement_item'), 1)

            test('Repeat unchanged source', idem)

            # 10. Data Quality and quarantine

            def quarantine():
                bad = [
                    dict(
                        second,
                        source_item_id=10,
                        quantity=Decimal('-1')
                    ),
                    dict(
                        second,
                        source_item_id=11,
                        product_id=-1
                    ),
                    dict(
                        second,
                        source_item_id=12,
                        operation_type='INVALID'
                    )
                ]

                before = count()
                wm = read(box, 'movement_item')

                try:
                    execute(bad)
                except ValueError as exc:
                    if 'Data Quality' not in str(exc):
                        raise
                else:
                    raise AssertionError('Expected DQ failure')

                b = one(
                    box,
                    f'SELECT max(batch_id) FROM {S}.etl_runs'
                )

                equal(
                    {
                        int(i)
                        for (i,) in rows(box, f"""
                            SELECT source_id
                            FROM {S}.etl_rejects
                            WHERE batch_id={b}
                        """)
                    },
                    {10, 11, 12}
                )

                equal(count(), before)
                equal(read(box, 'movement_item'), wm)

                equal(one(box, f"""
                    SELECT status
                    FROM {S}.etl_runs FINAL
                    WHERE batch_id={b}
                """), 'FAILED')

                equal(one(box, f"""
                    SELECT rejected_count
                    FROM {S}.etl_runs FINAL
                    WHERE batch_id={b}
                """), 3)

            test('Quarantine and failed batch isolation', quarantine)

            # 11. Recovery after failure

            def recovery():
                try:
                    execute([second], fail=True)
                except RuntimeError as exc:
                    if str(exc) != 'TEST failure after DWH load':
                        raise
                else:
                    raise AssertionError('Expected injected failure')

                equal(count(), 2)
                equal(read(box, 'movement_item'), 1)

                b = one(
                    box,
                    f'SELECT max(batch_id) FROM {S}.etl_runs'
                )

                equal(one(box, f"""
                    SELECT status
                    FROM {S}.etl_runs FINAL
                    WHERE batch_id={b}
                """), 'FAILED')

                execute([second])

                equal(count(), 2)
                equal(read(box, 'movement_item'), 2)

                equal(one(box, f"""
                    SELECT uniqExact(source_item_id)
                    FROM {D}.fact_movement
                """), 2)

            test(
                'Recovery after facts inserted, before marts',
                recovery
            )

            # 12. SCD Type 1

            def scd():
                key, ident, sku, name, cat, catname = rows(box, f"""
                    SELECT
                        product_key,
                        product_id,
                        sku,
                        product_name,
                        category_id,
                        category_name
                    FROM {D}.dim_product FINAL
                    LIMIT 1
                """)[0]

                new = name + ' TEST'

                execute(refs={
                    'product': [
                        dict(
                            source_id=ident,
                            sku=sku,
                            product_name=new,
                            category_id=cat,
                            category_name=catname,
                            source_modified_at=datetime.now()
                        )
                    ]
                })

                equal(rows(box, f"""
                    SELECT product_key, product_name
                    FROM {D}.dim_product FINAL
                    WHERE product_id={ident}
                """), [(key, new)])

            test('SCD Type 1: stable key and updated name', scd)

        finally:
            box.cleanup()

    finally:
        ch.close()

    print(f'Passed: {sum(results)}/{len(results)}')

    if failures:
        print('Failed: ' + ', '.join(failures))
        return 1

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
