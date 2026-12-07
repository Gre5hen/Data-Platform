-- 1. Оборот товаров (количество единиц всех движений)
SELECT p.id AS product_id, p.name AS product_name, SUM(i.quantity) AS total_qty
FROM operation_item i JOIN product p ON p.id = i.product_id
GROUP BY p.id, p.name ORDER BY product_id;

-- 2. Количество позиций и объем по типам операций
SELECT t.code AS operation_type, COUNT(*) AS item_count, SUM(i.quantity) AS total_qty
FROM operation_item i JOIN storage_operation o ON o.id = i.operation_id
JOIN operation_type t ON t.id = o.operation_type_id
GROUP BY t.code ORDER BY operation_type;

-- 3. Рейтинг поставщиков по объему поступлений
SELECT s.id AS supplier_id, s.name AS supplier_name, SUM(i.quantity) AS received_qty,
       RANK() OVER (ORDER BY SUM(i.quantity) DESC) AS supplier_rank
FROM operation_item i JOIN receipt r ON r.operation_id = i.operation_id
JOIN supplier s ON s.id = r.supplier_id
GROUP BY s.id, s.name ORDER BY supplier_id;
