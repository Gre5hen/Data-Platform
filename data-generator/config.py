import os

DB_DSN = os.getenv('DATABASE_URL', 'postgresql://dp_user:dp_password@localhost:6432/data-platform')
SEED = int(os.getenv('GEN_SEED', '42'))
HISTORY_DAYS = int(os.getenv('GEN_HISTORY_DAYS', '730'))
CATEGORY_COUNT = int(os.getenv('GEN_CATEGORIES', '15'))
PRODUCT_COUNT = int(os.getenv('GEN_PRODUCTS', '500'))
SUPPLIER_COUNT = int(os.getenv('GEN_SUPPLIERS', '50'))
STORAGE_COUNT = int(os.getenv('GEN_STORAGES', '10'))
INITIAL_ITEMS = int(os.getenv('GEN_INITIAL_ITEMS', '500000'))
INCREMENTAL_ITEMS = int(os.getenv('GEN_INCREMENTAL_ITEMS', '10000'))
BATCH_ITEMS = int(os.getenv('GEN_BATCH_ITEMS', '1000'))
