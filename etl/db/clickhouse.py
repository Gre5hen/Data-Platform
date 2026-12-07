"""Подключение к ClickHouse через HTTP (порт 8123)."""
import clickhouse_connect
from config import CH_CONFIG


def connect():
    return clickhouse_connect.get_client(**CH_CONFIG)
