"""Подключение к PostgreSQL."""
import psycopg
from psycopg.rows import dict_row
from config import PG_CONFIG


def connect():
    return psycopg.connect(**PG_CONFIG, row_factory=dict_row)
