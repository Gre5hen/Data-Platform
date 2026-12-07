-- Оконные функции: №1 ROW_NUMBER(), №3 RANK(), №5 lagInFrame(), №6 и №10 SUM() OVER().
-- Важно: цены - цены операций, остатки - расчётные по движениям.
-- Для остатков предполагается полная история операций и нулевой начальный баланс.

-- 01. Самые активные и наименее активные товары
-- Суммарное количество единиц во всех типах движений.
-- TRANSFER учитывается один раз как одно движение товара.
-- Показываем 10 лидеров и 10 товаров с минимальным оборотом.
WITH turnover AS (
    SELECT p.product_key, p.sku, p.product_name, p.category_name,
           ifNull(sum(m.received_qty + m.shipped_qty + m.transferred_qty), 0) AS total_qty
    FROM warehouse_dwh.dim_product AS p FINAL
    LEFT JOIN warehouse_dwh.mart_product_turnover AS m
        ON p.product_key = m.product_key
    GROUP BY p.product_key, p.sku, p.product_name, p.category_name
),
ranked AS (
    SELECT *,
           row_number() OVER (ORDER BY total_qty DESC, product_key) AS rank_high,
           row_number() OVER (ORDER BY total_qty ASC, product_key) AS rank_low
    FROM turnover
)
SELECT if(rank_high <= 10, 'TOP', 'BOTTOM') AS segment,
       sku, product_name, category_name, total_qty
FROM ranked
WHERE rank_high <= 10 OR rank_low <= 10
ORDER BY segment DESC, total_qty DESC, sku;

-- 02. Динамика поступлений и отгрузок по месяцам; обзор сезонности
-- Месяц года позволяет сопоставлять одинаковые месяцы разных лет.
-- Один год данных показывает помесячную динамику, но не доказывает сезонность.
SELECT toYear(period_date) AS year,
       toMonth(period_date) AS month,
       sum(received_qty) AS received_qty,
       sum(shipped_qty) AS shipped_qty,
       sum(receipt_amount) AS receipt_amount,
       sum(shipment_amount) AS shipment_amount
FROM warehouse_dwh.mart_product_turnover
GROUP BY year, month
ORDER BY month, year;

-- 03. Рейтинг поставщиков по объёму поставок (оконная функция RANK)
-- Считаем только RECEIPT. Сумма - стоимость по ценам операций.
WITH supplier_totals AS (
    SELECT s.supplier_key, s.supplier_name,
           sum(f.quantity) AS received_qty,
           sum(f.total_amount) AS received_amount,
           countDistinct(o.operation_id) AS receipt_operations
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o
        ON f.operation_key = o.operation_key
    INNER JOIN warehouse_dwh.dim_supplier AS s FINAL
        ON f.supplier_key = s.supplier_key
    WHERE o.operation_type = 'RECEIPT'
    GROUP BY s.supplier_key, s.supplier_name
)
SELECT rank() OVER (ORDER BY received_qty DESC) AS supplier_rank,
       supplier_name, received_qty, received_amount, receipt_operations
FROM supplier_totals
ORDER BY supplier_rank, supplier_name;

-- 04. Средний объём складской операции по типам
-- Одна операция может содержать несколько позиций, поэтому сперва
-- суммируем quantity внутри operation_id, затем берём среднее.
WITH operation_totals AS (
    SELECT o.operation_id, o.operation_type,
           sum(f.quantity) AS operation_qty,
           sum(f.total_amount) AS operation_amount
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o
        ON f.operation_key = o.operation_key
    GROUP BY o.operation_id, o.operation_type
)
SELECT operation_type,
       count() AS operation_count,
       round(avg(operation_qty), 3) AS avg_operation_qty,
       round(avg(operation_amount), 2) AS avg_operation_amount,
       sum(operation_qty) AS total_qty
FROM operation_totals
GROUP BY operation_type
ORDER BY operation_type;

-- 05. Изменение средней цены товаров по месяцам (оконная функция LAG)
-- Средняя цена взвешена по количеству; только поступления (RECEIPT).
-- Для компактного результата: 10 товаров с наибольшим объёмом поступлений.
WITH top_products AS (
    SELECT f.product_key
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o
        ON f.operation_key = o.operation_key
    WHERE o.operation_type = 'RECEIPT'
    GROUP BY f.product_key
    ORDER BY sum(f.quantity) DESC
    LIMIT 10
),
monthly_prices AS (
    SELECT f.product_key,
           toStartOfMonth(o.operation_date) AS month,
           round(toFloat64(sum(f.total_amount)) / nullIf(toFloat64(sum(f.quantity)), 0), 2) AS avg_unit_price
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o
        ON f.operation_key = o.operation_key
    WHERE o.operation_type = 'RECEIPT'
      AND f.product_key IN (SELECT product_key FROM top_products)
    GROUP BY f.product_key, month
),
prices_with_previous AS (
    SELECT product_key, month, avg_unit_price,
           lagInFrame(toNullable(avg_unit_price), 1, NULL)
               OVER (PARTITION BY product_key ORDER BY month
                     ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
               AS previous_price
    FROM monthly_prices
)
SELECT p.sku, p.product_name, month, avg_unit_price, previous_price,
       round(avg_unit_price - previous_price, 2) AS price_change
FROM prices_with_previous AS q
INNER JOIN warehouse_dwh.dim_product AS p FINAL
    ON q.product_key = p.product_key
ORDER BY p.sku, month;

-- 06. Исторические и текущие расчётные остатки на конец месяца
-- Каждая входящая позиция увеличивает остаток, исходящая уменьшает.
-- Перемещение создаёт две записи: плюс получателю, минус отправителю.
-- Последний месяц каждой пары склад/товар содержит её актуальный остаток.
WITH movements AS (
    SELECT f.product_key, assumeNotNull(f.dest_storage_key) AS storage_key,
           f.operation_key, f.quantity AS delta_qty
    FROM warehouse_dwh.fact_movement AS f
    WHERE f.dest_storage_key IS NOT NULL
    UNION ALL
    SELECT f.product_key, assumeNotNull(f.source_storage_key) AS storage_key,
           f.operation_key, -f.quantity AS delta_qty
    FROM warehouse_dwh.fact_movement AS f
    WHERE f.source_storage_key IS NOT NULL
),
monthly AS (
    SELECT m.product_key, m.storage_key,
           toStartOfMonth(o.operation_date) AS month,
           sum(m.delta_qty) AS monthly_delta
    FROM movements AS m
    INNER JOIN warehouse_dwh.dim_operation AS o ON m.operation_key = o.operation_key
    GROUP BY m.product_key, m.storage_key, month
)
SELECT s.storage_name, p.sku, p.product_name, m.month, m.monthly_delta,
       sum(m.monthly_delta) OVER (
           PARTITION BY m.product_key, m.storage_key ORDER BY m.month
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS balance_qty
FROM monthly AS m
INNER JOIN warehouse_dwh.dim_storage AS s ON m.storage_key = s.storage_key
INNER JOIN warehouse_dwh.dim_product AS p FINAL ON m.product_key = p.product_key
ORDER BY s.storage_name, p.sku, m.month;

-- 07. Потенциальный дефицит: расчётный остаток меньше 100 единиц
-- Условный демонстрационный порог, не прогноз спроса.
-- Только пары склад/товар, для которых зарегистрировано движение.
WITH movements AS (
    SELECT product_key, assumeNotNull(dest_storage_key) AS storage_key, quantity AS delta_qty
    FROM warehouse_dwh.fact_movement WHERE dest_storage_key IS NOT NULL
    UNION ALL
    SELECT product_key, assumeNotNull(source_storage_key) AS storage_key, -quantity AS delta_qty
    FROM warehouse_dwh.fact_movement WHERE source_storage_key IS NOT NULL
), balances AS (
    SELECT product_key, storage_key, sum(delta_qty) AS balance_qty
    FROM movements GROUP BY product_key, storage_key
)
SELECT s.storage_name, p.sku, p.product_name, b.balance_qty
FROM balances AS b
INNER JOIN warehouse_dwh.dim_storage AS s ON b.storage_key = s.storage_key
INNER JOIN warehouse_dwh.dim_product AS p FINAL ON b.product_key = p.product_key
WHERE b.balance_qty < 100
ORDER BY b.balance_qty, s.storage_name, p.sku;

-- 08. Наиболее загруженные маршруты перемещения
-- Используется специализированная витрина mart_transfer_routes.
SELECT src.storage_name AS source_storage,
       dst.storage_name AS destination_storage,
       sum(r.transfer_qty) AS transferred_qty,
       sum(r.transfer_item_count) AS transfer_item_count,
       uniqExact(r.product_key) AS distinct_products
FROM warehouse_dwh.mart_transfer_routes AS r
INNER JOIN warehouse_dwh.dim_storage AS src
    ON r.source_storage_key = src.storage_key
INNER JOIN warehouse_dwh.dim_storage AS dst
    ON r.dest_storage_key = dst.storage_key
GROUP BY source_storage, destination_storage
ORDER BY transferred_qty DESC
LIMIT 20;

-- 09. Активность складов по типам движения
-- Источник используется для отгрузки и исходящего трансфера,
-- получатель - для поступления и входящего трансфера.
WITH flows AS (
    SELECT assumeNotNull(f.dest_storage_key) AS storage_key,
           o.operation_type AS operation_type, 'IN' AS direction, f.quantity AS quantity
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o ON f.operation_key = o.operation_key
    WHERE f.dest_storage_key IS NOT NULL
    UNION ALL
    SELECT assumeNotNull(f.source_storage_key) AS storage_key,
           o.operation_type AS operation_type, 'OUT' AS direction, f.quantity AS quantity
    FROM warehouse_dwh.fact_movement AS f
    INNER JOIN warehouse_dwh.dim_operation AS o ON f.operation_key = o.operation_key
    WHERE f.source_storage_key IS NOT NULL
)
SELECT s.storage_name,
       sumIf(x.quantity, x.operation_type = 'RECEIPT') AS received_qty,
       sumIf(x.quantity, x.operation_type = 'SHIPMENT') AS shipped_qty,
       sumIf(x.quantity, x.operation_type = 'TRANSFER' AND x.direction = 'OUT') AS transfer_out_qty,
       sumIf(x.quantity, x.operation_type = 'TRANSFER' AND x.direction = 'IN') AS transfer_in_qty
FROM flows AS x
INNER JOIN warehouse_dwh.dim_storage AS s ON x.storage_key = s.storage_key
GROUP BY s.storage_name
ORDER BY received_qty + shipped_qty + transfer_out_qty + transfer_in_qty DESC;

-- 10. Накопленный объём отгрузок по дням (оконная функция SUM OVER)
-- История в пределах каждого месяца: удобно для анализа разных периодов.
WITH daily AS (
    SELECT period_date AS day, sum(shipped_qty) AS shipped_qty
    FROM warehouse_dwh.mart_product_turnover
    GROUP BY day
)
SELECT day, toStartOfMonth(day) AS month, shipped_qty,
       sum(shipped_qty) OVER (
           PARTITION BY toStartOfMonth(day)
           ORDER BY day
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS month_to_date_shipped_qty
FROM daily
ORDER BY day;
