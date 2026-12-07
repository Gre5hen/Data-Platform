"""Проверка строк staging. Неверные записи не загружаются в DWH."""

TYPES = {"RECEIPT", "SHIPMENT", "TRANSFER"}


def validate_reference(entity, row):
    errors = []
    if row["source_id"] <= 0:
        errors.append("Некорректный source_id")
    required = {
        "product": ("sku", "product_name", "category_id", "category_name"),
        "supplier": ("supplier_name", "tax_number"),
        "storage": ("storage_name", "address"),
    }[entity]
    for key in required:
        if row.get(key) is None or (isinstance(row[key], str) and not row[key].strip()):
            errors.append(f"Не заполнено {key}")
    return errors


def validate_movement(row, ids):
    errors = []
    kind = row["operation_type"]
    if row["operation_id"] is None or row["operation_id"] <= 0:
        errors.append("Отсутствует operation_id")
    if kind not in TYPES:
        errors.append("Неизвестный operation_type")
    if row["operation_date"] is None:
        errors.append("Отсутствует operation_date")
    elif not 2000 <= row["operation_date"].year <= 2100:
        errors.append("operation_date вне допустимого диапазона")
    if row["product_id"] not in ids["product"]:
        errors.append("Неизвестный product_id")
    qty = row["quantity"]
    if qty is None or qty <= 0:
        errors.append("quantity должен быть > 0")
    price = row["unit_price"]
    if price is None:
        errors.append("unit_price отсутствует: требуется правило оценки")
    elif price < 0:
        errors.append("unit_price должен быть >= 0")
    source, dest, supplier = (row[k] for k in ("source_storage_id", "dest_storage_id", "supplier_id"))
    if kind == "RECEIPT":
        if source is not None: errors.append("RECEIPT: source_storage_id должен быть NULL")
        if dest not in ids["storage"]: errors.append("RECEIPT: неизвестный склад назначения")
        if supplier not in ids["supplier"]: errors.append("RECEIPT: неизвестный поставщик")
    elif kind == "SHIPMENT":
        if source not in ids["storage"]: errors.append("SHIPMENT: неизвестный склад источника")
        if dest is not None or supplier is not None: errors.append("SHIPMENT: лишний склад назначения или поставщик")
    elif kind == "TRANSFER":
        if source not in ids["storage"] or dest not in ids["storage"]:
            errors.append("TRANSFER: неизвестный склад")
        if source is not None and source == dest: errors.append("TRANSFER: одинаковые склады")
        if supplier is not None: errors.append("TRANSFER: supplier_id должен быть NULL")
    return errors
