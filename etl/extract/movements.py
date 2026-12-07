"""Пакетное извлечение позиций операций; одна строка на operation_item."""

BASE_SQL = """
SELECT oi.id AS source_item_id, so.id AS operation_id,
       ot.code AS operation_type,
       CASE ot.code
           WHEN 'RECEIPT' THEN r.received_at
           WHEN 'SHIPMENT' THEN sh.shipped_at
           WHEN 'TRANSFER' THEN t.transferred_at
           ELSE NULL END AS operation_date,
       oi.product_id,
       CASE ot.code
           WHEN 'SHIPMENT' THEN sh.storage_id
           WHEN 'TRANSFER' THEN t.source_storage_id
           ELSE NULL END AS source_storage_id,
       CASE ot.code
           WHEN 'RECEIPT' THEN r.storage_id
           WHEN 'TRANSFER' THEN t.destination_storage_id
           ELSE NULL END AS dest_storage_id,
       CASE WHEN ot.code = 'RECEIPT' THEN r.supplier_id ELSE NULL END AS supplier_id,
       oi.quantity, oi.unit_price
FROM operation_item oi
LEFT JOIN storage_operation so ON so.id = oi.operation_id
LEFT JOIN operation_type ot ON ot.id = so.operation_type_id
LEFT JOIN receipt r ON r.operation_id = so.id
LEFT JOIN shipment sh ON sh.operation_id = so.id
LEFT JOIN transfer t ON t.operation_id = so.id
"""


def preview(connection, limit):
    with connection.cursor() as cursor:
        cursor.execute(BASE_SQL + " ORDER BY oi.id LIMIT %s", (limit,))
        return cursor.fetchall()


def batches(connection, batch_size):
    # Server-side cursor: не держим миллион строк в памяти Python.
    with connection.cursor(name="etl_movement_stream") as cursor:
        cursor.execute(BASE_SQL + " ORDER BY oi.id")
        while True:
            rows = cursor.fetchmany(batch_size)
            if not rows:
                break
            yield rows
