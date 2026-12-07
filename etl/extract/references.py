"""Извлечение справочников из PostgreSQL."""
PRODUCTS_BASE = """
SELECT p.id AS source_id, p.sku, p.name AS product_name,
       c.id AS category_id, c.name AS category_name,
       p.modified_at AS source_modified_at
FROM product p LEFT JOIN category c ON c.id = p.category_id
"""
SUPPLIERS_BASE = """
SELECT s.id AS source_id, s.name AS supplier_name,
       s.tax_number, s.modified_at AS source_modified_at
FROM supplier s
"""
STORAGES_BASE = """
SELECT s.id AS source_id, s.name AS storage_name, s.address
FROM storage s
"""
BASE = {"product": PRODUCTS_BASE, "supplier": SUPPLIERS_BASE, "storage": STORAGES_BASE}


def preview(connection, limit):
    result = {}
    with connection.cursor() as cursor:
        for name, sql in BASE.items():
            cursor.execute(sql + " ORDER BY source_id LIMIT %s", (limit,))
            result[name] = cursor.fetchall()
    return result


def fetch_all(connection, name):
    with connection.cursor() as cursor:
        cursor.execute(BASE[name] + " ORDER BY source_id")
        return cursor.fetchall()
