"""Reproducible warehouse synthetic-data generator for the supplied PostgreSQL schema.

Usage: python main.py initial [--items 1000]
       python main.py incremental [--items 1000]

The generator commits in batches of complete operations. Re-running initial on a
nonempty database is deliberately prohibited. Incremental appends new operations.
"""
import argparse
import random
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

import psycopg
from psycopg.rows import tuple_row

import config as cfg
import names

OP_TYPES = ('RECEIPT', 'SHIPMENT', 'TRANSFER')


def ids(conn, table):
    return [r[0] for r in conn.execute(f'SELECT id FROM {table} ORDER BY id')]


def ensure_types(conn):
    for code in OP_TYPES:
        conn.execute('INSERT INTO operation_type(code) VALUES (%s) ON CONFLICT (code) DO NOTHING', (code,))
    return dict(conn.execute('SELECT code, id FROM operation_type'))


def create_reference_data(conn):
    tables = ('storage_operation', 'category', 'product', 'supplier', 'storage', 'inventory_balance')
    if any(conn.execute(f'SELECT EXISTS(SELECT 1 FROM {t})').fetchone()[0] for t in tables):
        raise RuntimeError('Initial generation requires empty reference tables and operations')

    rng = random.Random(cfg.SEED + 100)
    ensure_types(conn)
    for category in names.category_names(cfg.CATEGORY_COUNT):
        conn.execute('INSERT INTO category(name) VALUES (%s)', (category,))

    categories = list(conn.execute('SELECT id, name FROM category ORDER BY id'))
    for n in range(cfg.PRODUCT_COUNT):
        category_id, category_name = categories[n % len(categories)]
        conn.execute(
            'INSERT INTO product(category_id, sku, name) VALUES (%s, %s, %s)',
            (category_id, f'SKU-{n + 1:06d}', names.product_name(category_name, rng, n + 1))
        )

    for n in range(cfg.SUPPLIER_COUNT):
        conn.execute(
            'INSERT INTO supplier(name, tax_number) VALUES (%s, %s)',
            (names.supplier_name(rng, n + 1), f'SYN-TAX-{n + 1:06d}')
        )

    for n in range(cfg.STORAGE_COUNT):
        storage_name, address = names.storage_info(rng, n + 1)
        conn.execute('INSERT INTO storage(name, address) VALUES (%s, %s)',
                     (storage_name, address))


def get_balances(conn):
    return {(s,p): Decimal(q) for s,p,q in conn.execute('SELECT storage_id,product_id,quantity FROM inventory_balance')}


def load_reference(conn):
    products = ids(conn,'product')
    suppliers = ids(conn,'supplier')
    storages = ids(conn,'storage')
    if not products or not suppliers or len(storages) < 2:
        raise RuntimeError('Need products, suppliers and at least two storages')
    return products, suppliers, storages


def choose_operation(rng, balances, storages):
    if not any(q > 0 for q in balances.values()):
        return 'RECEIPT'
    return rng.choices(OP_TYPES, weights=[48, 35, 17], k=1)[0]


def add_operation(conn, rng, kind, when, products, suppliers, storages, balances, type_ids, remaining):
    # Restrict selection to stock that is already available for shipments/transfers.
    available = defaultdict(list)
    for (storage, product), q in balances.items():
        if q >= 1:
            available[storage].append(product)
    if kind != 'RECEIPT' and not available:
        kind = 'RECEIPT'
    if kind == 'RECEIPT':
        source = None
        dest = rng.choice(storages)
        supplier = rng.choice(suppliers)
        candidates = products
    else:
        source = rng.choice(list(available))
        candidates = available[source]
        dest = rng.choice([s for s in storages if s != source]) if kind == 'TRANSFER' else None
    n = min(remaining, rng.randint(1, 6), len(candidates))
    selected = rng.sample(candidates, n)
    op_id = conn.execute(
        'INSERT INTO storage_operation(operation_type_id,created_at) VALUES (%s,%s) RETURNING id',
        (type_ids[kind], when)).fetchone()[0]
    if kind == 'RECEIPT':
        conn.execute('INSERT INTO receipt(operation_id,supplier_id,storage_id,received_at) VALUES (%s,%s,%s,%s)',
                     (op_id, supplier, dest, when))
    elif kind == 'SHIPMENT':
        conn.execute('INSERT INTO shipment(operation_id,storage_id,shipped_at) VALUES (%s,%s,%s)',
                     (op_id, source, when))
    else:
        conn.execute('INSERT INTO transfer(operation_id,source_storage_id,destination_storage_id,transferred_at) VALUES (%s,%s,%s,%s)',
                     (op_id, source, dest, when))
    for product in selected:
        qty = Decimal(rng.randint(1, 100))
        if kind != 'RECEIPT':
            qty = min(qty, balances[(source,product)])
        price = Decimal(rng.randint(100, 50000)) / 100
        conn.execute('INSERT INTO operation_item(operation_id,product_id,quantity,unit_price) VALUES (%s,%s,%s,%s)',
                     (op_id, product, qty, price))
        if source is not None:
            balances[(source,product)] -= qty
            update_balance(conn, source, product, balances[(source,product)], when)
        if dest is not None:
            balances[(dest,product)] = balances.get((dest,product), Decimal(0)) + qty
            update_balance(conn, dest, product, balances[(dest,product)], when)
    return n


def update_balance(conn, storage, product, quantity, when):
    conn.execute('''INSERT INTO inventory_balance(storage_id,product_id,quantity,updated_at)
                    VALUES (%s,%s,%s,%s)
                    ON CONFLICT(storage_id,product_id)
                    DO UPDATE SET quantity=EXCLUDED.quantity,updated_at=EXCLUDED.updated_at''',
                 (storage,product,quantity,when))


def change_dimensions(conn, rng, when):
    categories = list(conn.execute('SELECT id, name FROM category ORDER BY id'))
    if not categories:
        raise RuntimeError('No categories found')

    # New products get meaningful names in their respective categories.
    for _ in range(5):
        new_id = conn.execute(
            "SELECT nextval(pg_get_serial_sequence('product', 'id'))"
        ).fetchone()[0]
        category_id, category_name = rng.choice(categories)
        conn.execute(
            'INSERT INTO product(id, category_id, sku, name, created_at, modified_at) '
            'VALUES (%s, %s, %s, %s, %s, %s)',
            (new_id, category_id, f'SKU-{new_id:06d}',
             names.product_name(category_name, rng, new_id), when, when)
        )

    products = list(conn.execute('SELECT id, name FROM product ORDER BY id'))
    for pid, old_name in rng.sample(products, min(10, len(products))):
        conn.execute('UPDATE product SET name=%s, modified_at=%s WHERE id=%s',
                     (names.updated_product_name(old_name, rng), when, pid))

    suppliers = list(conn.execute('SELECT id, name FROM supplier ORDER BY id'))
    for sid, old_name in rng.sample(suppliers, min(3, len(suppliers))):
        conn.execute('UPDATE supplier SET name=%s, modified_at=%s WHERE id=%s',
                     (names.updated_supplier_name(old_name), when, sid))


def run(mode, target):
    if target < 1:
        raise ValueError('Item count must be positive')
    rng = random.Random(cfg.SEED if mode == 'initial' else cfg.SEED + 1)
    with psycopg.connect(cfg.DB_DSN, row_factory=tuple_row) as conn:
        with conn.transaction():
            if mode == 'initial':
                create_reference_data(conn)
            type_ids = ensure_types(conn)
            products, suppliers, storages = load_reference(conn)
            balances = get_balances(conn)
            if mode == 'initial':
                start = datetime.now().replace(microsecond=0) - timedelta(days=cfg.HISTORY_DAYS)
                end = datetime.now().replace(microsecond=0)
            else:
                last = conn.execute('SELECT MAX(created_at) FROM storage_operation').fetchone()[0]
                start = max(datetime.now().replace(microsecond=0), (last or datetime.now()) + timedelta(seconds=1))
                end = start + timedelta(days=14)
            if mode == 'incremental':
                change_dimensions(conn, rng, start)
                products, suppliers, storages = load_reference(conn)
        # Keep historical timestamps nondecreasing for reproducible inventory snapshots.
        generated = 0
        while generated < target:
            with conn.transaction():
                batch_end = min(target, generated + cfg.BATCH_ITEMS)
                while generated < batch_end:
                    progress = generated / max(target - 1, 1)
                    when = start + (end - start) * progress
                    kind = choose_operation(rng, balances, storages)
                    generated += add_operation(conn, rng, kind, when, products, suppliers, storages,
                                               balances, type_ids, batch_end-generated)
            print(f'{mode}: {generated:,}/{target:,} items', end='\r', flush=True)
        print(f'\nCompleted: {generated:,} operation items')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['initial','incremental'])
    parser.add_argument('--items', type=int, help='Number of operation_item rows')
    args = parser.parse_args()
    run(args.mode, args.items or (cfg.INITIAL_ITEMS if args.mode == 'initial' else cfg.INCREMENTAL_ITEMS))
