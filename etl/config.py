"""Настройки соединений; значения можно переопределить переменными окружения."""
import os

PG_CONFIG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", "6432")),
    "dbname": os.getenv("PG_DATABASE", "data-platform"),
    "user": os.getenv("PG_USER", "dp_user"),
    "password": os.getenv("PG_PASSWORD", "dp_password"),
}

CH_CONFIG = {
    "host": os.getenv("CH_HOST", "localhost"),
    "port": int(os.getenv("CH_PORT", "8123")),
    "username": os.getenv("CH_USER", "warehouse"),
    "password": os.getenv("CH_PASSWORD", "warehouse_dev_password"),
    "database": os.getenv("CH_DATABASE", "warehouse_dwh"),
}
