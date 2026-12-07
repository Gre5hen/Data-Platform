"""Запись извлечённых строк в staging, без преобразования или DWH."""
from datetime import datetime

COLUMNS = {
    "product": ["source_id", "sku", "product_name", "category_id", "category_name", "source_modified_at"],
    "supplier": ["source_id", "supplier_name", "tax_number", "source_modified_at"],
    "storage": ["source_id", "storage_name", "address"],
    "movement": ["source_item_id", "operation_id", "operation_type", "operation_date", "product_id",
                 "source_storage_id", "dest_storage_id", "supplier_id", "quantity", "unit_price"],
}


def insert_rows(ch, entity, records, batch_id):
    if not records:
        return 0
    columns = COLUMNS[entity] + ["extracted_at", "batch_id"]
    extracted_at = datetime.now()
    data = [[record.get(key) for key in COLUMNS[entity]] + [extracted_at, batch_id]
            for record in records]
    ch.insert(f"warehouse_staging.stg_{entity}", data, column_names=columns)
    return len(data)
