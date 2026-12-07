-- 1. Оборот товаров (количество единиц всех движений)
SELECT p.product_id AS product_id, p.product_name AS product_name, sum(f.quantity) AS total_qty
FROM warehouse_dwh.fact_movement f JOIN warehouse_dwh.dim_product AS p FINAL ON p.product_key = f.product_key
GROUP BY p.product_id, p.product_name ORDER BY product_id;

-- 2. Количество позиций и объем по типам операций
SELECT o.operation_type AS operation_type, count() AS item_count, sum(f.quantity) AS total_qty
FROM warehouse_dwh.fact_movement f JOIN warehouse_dwh.dim_operation o ON o.operation_key = f.operation_key
GROUP BY o.operation_type ORDER BY operation_type;

-- 3. Рейтинг поставщиков по объему поступлений
SELECT s.supplier_id AS supplier_id, s.supplier_name AS supplier_name, sum(f.quantity) AS received_qty,
       rank() OVER (ORDER BY sum(f.quantity) DESC) AS supplier_rank
FROM warehouse_dwh.fact_movement f JOIN warehouse_dwh.dim_operation o ON o.operation_key = f.operation_key
JOIN warehouse_dwh.dim_supplier AS s FINAL ON s.supplier_key = f.supplier_key
WHERE o.operation_type = 'RECEIPT'
GROUP BY s.supplier_id, s.supplier_name ORDER BY supplier_id;
