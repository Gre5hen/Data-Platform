"""Первичная пересборка DWH из одной проверенной staging-партии.

ВАЖНО: TRUNCATE + INSERT не атомарны. При ошибке повторить load-initial.
Запускать только при отсутствии параллельных читателей и загрузчиков.
"""

DWH = 'warehouse_dwh'
STG = 'warehouse_staging'

TABLES = ('fact_movement', 'dim_operation', 'dim_product', 'dim_supplier', 'dim_storage')


def count(ch, table, batch_id=None):
    if batch_id is None:
        return int(ch.query(f'SELECT count() FROM {DWH}.{table}').result_rows[0][0])
    return int(ch.query(f'SELECT count() FROM {STG}.{table} WHERE batch_id = {{b:UInt64}}',
                        parameters={'b': batch_id}).result_rows[0][0])


def assert_ready(ch, batch_id, *, allow_running=False):
    status = "('SUCCESS', 'RUNNING')" if allow_running else "('SUCCESS')"
    successful = ch.query(
        "SELECT count() FROM warehouse_staging.etl_runs FINAL "
        f"WHERE batch_id = {{b:UInt64}} AND status IN {status} AND load_type = 'INITIAL'",
        parameters={'b': batch_id}).result_rows[0][0]
    if not successful:
        raise ValueError('Нет успешной staging-партии с таким batch_id')
    for entity in ('product', 'supplier', 'storage', 'movement'):
        n = count(ch, 'stg_' + entity, batch_id)
        if n == 0:
            raise ValueError(f'Пустая stg_{entity} для batch_id={batch_id}')

    bad = ch.query('SELECT count() FROM warehouse_staging.etl_rejects WHERE batch_id = {b:UInt64}',
                   parameters={'b': batch_id}).result_rows[0][0]
    if bad:
        raise ValueError(f'В карантине {bad} записей. Частичная загрузка пока отключена.')


def rebuild(ch, batch_id, *, allow_running=False):
    assert_ready(ch, batch_id, allow_running=allow_running)

    for table in TABLES:
        ch.command(f'TRUNCATE TABLE {DWH}.{table}')

    b = {'b': batch_id}
    ch.command(f'''INSERT INTO {DWH}.dim_product
        (product_key, product_id, sku, product_name, category_id, category_name, version)
        SELECT toUInt64(row_number() OVER (ORDER BY source_id)), source_id,
               assumeNotNull(sku), assumeNotNull(product_name),
               assumeNotNull(category_id), assumeNotNull(category_name), toUInt64(1)
        FROM {STG}.stg_product WHERE batch_id = {{b:UInt64}}''', parameters=b)
    ch.command(f'''INSERT INTO {DWH}.dim_supplier
        (supplier_key, supplier_id, supplier_name, tax_number, version)
        SELECT toUInt64(row_number() OVER (ORDER BY source_id)), source_id,
               assumeNotNull(supplier_name), assumeNotNull(tax_number), toUInt64(1)
        FROM {STG}.stg_supplier WHERE batch_id = {{b:UInt64}}''', parameters=b)
    ch.command(f'''INSERT INTO {DWH}.dim_storage
        (storage_key, storage_id, storage_name, address)
        SELECT toUInt64(row_number() OVER (ORDER BY source_id)), source_id,
               assumeNotNull(storage_name), assumeNotNull(address)
        FROM {STG}.stg_storage WHERE batch_id = {{b:UInt64}}''', parameters=b)
    ch.command(f'''INSERT INTO {DWH}.dim_operation
        (operation_key, operation_id, operation_type, operation_date,
         operation_year, operation_quarter, operation_month, operation_day)
        SELECT toUInt64(row_number() OVER (ORDER BY operation_id)), operation_id,
               assumeNotNull(any(operation_type)), assumeNotNull(any(operation_date)),
               toUInt16(toYear(assumeNotNull(any(operation_date)))),
               toUInt8(toQuarter(assumeNotNull(any(operation_date)))),
               toUInt8(toMonth(assumeNotNull(any(operation_date)))),
               toUInt8(toDayOfMonth(assumeNotNull(any(operation_date))))
        FROM {STG}.stg_movement WHERE batch_id = {{b:UInt64}}
        GROUP BY operation_id''', parameters=b)

    # Nullable внешние ключи сохраняются Nullable;
    ch.command(f'''INSERT INTO {DWH}.fact_movement
        (source_item_id, operation_key, product_key, source_storage_key, dest_storage_key,
         supplier_key, quantity, unit_price, total_amount)
        SELECT m.source_item_id, o.operation_key, p.product_key,
               if(isNull(m.source_storage_id), NULL, s1.storage_key),
               if(isNull(m.dest_storage_id), NULL, s2.storage_key),
               if(isNull(m.supplier_id), NULL, sp.supplier_key),
               assumeNotNull(m.quantity), assumeNotNull(m.unit_price),
               CAST(assumeNotNull(m.quantity) * assumeNotNull(m.unit_price), 'Decimal(24, 2)')
        FROM {STG}.stg_movement AS m
        INNER JOIN {DWH}.dim_operation AS o ON m.operation_id = o.operation_id
        INNER JOIN {DWH}.dim_product AS p ON m.product_id = p.product_id
        LEFT JOIN {DWH}.dim_storage AS s1 ON m.source_storage_id = s1.storage_id
        LEFT JOIN {DWH}.dim_storage AS s2 ON m.dest_storage_id = s2.storage_id
        LEFT JOIN {DWH}.dim_supplier AS sp ON m.supplier_id = sp.supplier_id
        WHERE m.batch_id = {{b:UInt64}}
        SETTINGS join_use_nulls = 1''', parameters=b)

    expected = count(ch, 'stg_movement', batch_id)
    actual = count(ch, 'fact_movement')
    if actual != expected:
        raise RuntimeError(f'Не совпадает количество фактов: staging={expected}, DWH={actual}')
    print('DWH заполнено:')
    for table in TABLES:
        print(f'  {table}: {count(ch, table)}')
    print('Контроль количества фактов пройден.')
