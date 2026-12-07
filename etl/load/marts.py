"""Полная пересборка двух витрин из фактов и измерения операций.

Команда предназначена для последовательного учебного ETL: не запускать
параллельно с load-initial. TRUNCATE + INSERT не являются атомарными.
"""

DWH = 'warehouse_dwh'


def rows(ch, table):
    return int(ch.query(f'SELECT count() FROM {DWH}.{table}').result_rows[0][0])


def build(ch):
    if rows(ch, 'fact_movement') == 0 or rows(ch, 'dim_operation') == 0:
        raise ValueError('Сначала выполните load-initial: факты или операции пусты')

    # До очистки проверяем, что все факты сопоставляются с измерением операций.
    missing = int(ch.query(f'''SELECT count()
        FROM {DWH}.fact_movement AS f
        LEFT JOIN {DWH}.dim_operation AS o ON f.operation_key = o.operation_key
        WHERE o.operation_key IS NULL SETTINGS join_use_nulls = 1''').result_rows[0][0])
    if missing:
        raise ValueError(f'У {missing} фактов нет соответствующей операции')

    ch.command(f'TRUNCATE TABLE {DWH}.mart_product_turnover')
    ch.command(f'''INSERT INTO {DWH}.mart_product_turnover
        (product_key, period_date, received_qty, shipped_qty, transferred_qty,
         receipt_amount, shipment_amount)
        SELECT f.product_key, toDate(o.operation_date) AS period_date,
               sumIf(f.quantity, o.operation_type = 'RECEIPT') AS received_qty,
               sumIf(f.quantity, o.operation_type = 'SHIPMENT') AS shipped_qty,
               sumIf(f.quantity, o.operation_type = 'TRANSFER') AS transferred_qty,
               sumIf(f.total_amount, o.operation_type = 'RECEIPT') AS receipt_amount,
               sumIf(f.total_amount, o.operation_type = 'SHIPMENT') AS shipment_amount
        FROM {DWH}.fact_movement AS f
        INNER JOIN {DWH}.dim_operation AS o ON f.operation_key = o.operation_key
        GROUP BY f.product_key, period_date''')
    print(f'  mart_product_turnover: {rows(ch, "mart_product_turnover")} строк')

    ch.command(f'TRUNCATE TABLE {DWH}.mart_transfer_routes')
    ch.command(f'''INSERT INTO {DWH}.mart_transfer_routes
        (source_storage_key, dest_storage_key, product_key, period_date,
         transfer_qty, transfer_item_count)
        SELECT assumeNotNull(f.source_storage_key), assumeNotNull(f.dest_storage_key),
               f.product_key, toDate(o.operation_date) AS period_date,
               sum(f.quantity) AS transfer_qty,
               toUInt64(count()) AS transfer_item_count
        FROM {DWH}.fact_movement AS f
        INNER JOIN {DWH}.dim_operation AS o ON f.operation_key = o.operation_key
        WHERE o.operation_type = 'TRANSFER'
          AND isNotNull(f.source_storage_key) AND isNotNull(f.dest_storage_key)
        GROUP BY f.source_storage_key, f.dest_storage_key, f.product_key, period_date''')
    print(f'  mart_transfer_routes: {rows(ch, "mart_transfer_routes")} строк')
    print('Витрины построены. Повторный запуск пересобирает их без накопления дублей.')
