"""Идемпотентное добавление фактов и SCD1 измерений.

Запускать последовательно. Новые позиции имеют уникальный source_item_id.
"""
DWH = 'warehouse_dwh'
STG = 'warehouse_staging'


def apply(ch, batch_id):
    b = {'b': batch_id}
    # Сначала обновляем существующие справочники, сохраняя surrogate keys.
    # Затем отдельно добавляем новые элементы с ключами после текущего максимума.
    for entity in ('product', 'supplier'):
        key = f'{entity}_key';
        src = f'{entity}_id'
        cols = ('sku, product_name, category_id, category_name' if entity == 'product' else 'supplier_name, tax_number')
        fields = [x.strip() for x in cols.split(',')]
        select = ', '.join('assumeNotNull(s.' + x + ')' for x in fields)
        ch.command(f"""INSERT INTO {DWH}.dim_{entity} ({key},{src},{cols},version)
            SELECT d.{key}, s.source_id, {select}, toUInt64({{b:UInt64}}+1)
            FROM {STG}.stg_{entity} AS s
            INNER JOIN {DWH}.dim_{entity} AS d FINAL ON s.source_id=d.{src}
            WHERE s.batch_id={{b:UInt64}}""", parameters=b)
        ch.command(f"""INSERT INTO {DWH}.dim_{entity} ({key},{src},{cols},version)
            SELECT toUInt64((SELECT ifNull(max({key}),0) FROM {DWH}.dim_{entity})
                   + row_number() OVER (ORDER BY s.source_id)),
                   s.source_id, {select}, toUInt64({{b:UInt64}}+1)
            FROM {STG}.stg_{entity} AS s
            LEFT JOIN {DWH}.dim_{entity} AS d FINAL ON s.source_id=d.{src}
            WHERE s.batch_id={{b:UInt64}} AND d.{src} IS NULL
            SETTINGS join_use_nulls=1""", parameters=b)
    # Добавляем новые операции с новыми ключами после существующего максимума.
    ch.command(f"""INSERT INTO {DWH}.dim_operation
        (operation_key,operation_id,operation_type,operation_date,operation_year,operation_quarter,operation_month,operation_day)
        SELECT toUInt64((SELECT ifNull(max(operation_key),0) FROM {DWH}.dim_operation) + row_number() OVER (ORDER BY m.operation_id)), m.operation_id, any(m.operation_type), any(m.operation_date),
               toUInt16(toYear(any(m.operation_date))),toUInt8(toQuarter(any(m.operation_date))),
               toUInt8(toMonth(any(m.operation_date))),toUInt8(toDayOfMonth(any(m.operation_date)))
        FROM {STG}.stg_movement m
        WHERE m.batch_id={{b:UInt64}} AND m.operation_id NOT IN
          (SELECT operation_id FROM {DWH}.dim_operation)
        GROUP BY m.operation_id""", parameters=b)
    # По source_item_id исключаем уже загруженные факты при повторном запуске.
    ch.command(f"""INSERT INTO {DWH}.fact_movement
        (source_item_id,operation_key,product_key,source_storage_key,dest_storage_key,supplier_key,quantity,unit_price,total_amount)
        SELECT m.source_item_id,o.operation_key,p.product_key,
               if(isNull(m.source_storage_id),NULL,s1.storage_key),
               if(isNull(m.dest_storage_id),NULL,s2.storage_key),
               if(isNull(m.supplier_id),NULL,sp.supplier_key),
               assumeNotNull(m.quantity),assumeNotNull(m.unit_price),
               CAST(assumeNotNull(m.quantity)*assumeNotNull(m.unit_price),'Decimal(24, 2)')
        FROM {STG}.stg_movement m
        INNER JOIN {DWH}.dim_operation o ON m.operation_id=o.operation_id
        INNER JOIN {DWH}.dim_product AS p FINAL ON m.product_id=p.product_id
        LEFT JOIN {DWH}.dim_storage s1 ON m.source_storage_id=s1.storage_id
        LEFT JOIN {DWH}.dim_storage s2 ON m.dest_storage_id=s2.storage_id
        LEFT JOIN {DWH}.dim_supplier AS sp FINAL ON m.supplier_id=sp.supplier_id
        WHERE m.batch_id={{b:UInt64}} AND m.source_item_id NOT IN
           (SELECT source_item_id FROM {DWH}.fact_movement)
        SETTINGS join_use_nulls=1""", parameters=b)
