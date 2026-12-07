"""Команды проверки, staging, Data Quality, загрузки DWH и витрин."""
import argparse
from db import postgres, clickhouse
from extract import references, movements
from transform.quality import run_quality
from load.warehouse import rebuild
from load.marts import build as build_marts
from state.incremental_run import bootstrap, run as incremental_run
from state.initial_run import run as initial_run


def check(limit):
    with postgres.connect() as pg:
        print("PostgreSQL: соединение установлено")
        with pg.cursor() as cursor:
            for table in ("product", "supplier", "storage", "operation_item"):
                cursor.execute(f"SELECT count(*) AS n FROM {table}")
                print(f"  {table}: {cursor.fetchone()['n']} строк")
        for name, rows in references.preview(pg, limit).items():
            print(f"\n{name} - примеры ({len(rows)}):")
            for row in rows:
                print(" ", row)
        print("\nmovement - примеры:")
        for row in movements.preview(pg, limit):
            print(" ", row)
    ch = clickhouse.connect()
    try:
        print("\nClickHouse: соединение установлено")
        for database in ("warehouse_dwh", "warehouse_staging"):
            n = ch.query("SELECT count() FROM system.tables WHERE database = {db:String}",
                         parameters={"db": database}).result_rows[0][0]
            print(f"  {database}: {n} таблиц")
    finally:
        ch.close()
    print("\nПроверка Extract завершена. Данные не изменялись.")


def main():
    parser = argparse.ArgumentParser(description="Warehouse ETL")
    sub = parser.add_subparsers(dest="command", required=True)
    check_parser = sub.add_parser("check", help="Проверка чтения без записи")
    check_parser.add_argument("--limit", type=int, default=3)
    stage_parser = sub.add_parser("stage-initial", help="Полное извлечение только в staging")
    stage_parser.add_argument("--batch-size", type=int, default=10000)
    quality_parser = sub.add_parser("validate", help="Проверка качества существующей staging-партии")
    quality_parser.add_argument("--batch-id", type=int, required=True)
    quality_parser.add_argument("--chunk-size", type=int, default=10000)
    load_parser = sub.add_parser("load-initial", help="Пересобрать DWH из проверенной staging-партии")
    load_parser.add_argument("--batch-id", type=int, required=True)
    sub.add_parser("build-marts", help="Полностью пересобрать аналитические витрины из DWH")
    boot = sub.add_parser("bootstrap-watermarks", help="Зафиксировать начальную партию после восстановления source_item_id")
    boot.add_argument("--batch-id", type=int, required=True)
    initial = sub.add_parser("initial", help="Полная первичная загрузка (пересборка DWH и витрин)")
    initial.add_argument("--batch-size", type=int, default=10000)
    inc = sub.add_parser("incremental", help="Полная инкрементальная загрузка")
    inc.add_argument("--batch-size", type=int, default=10000)
    args = parser.parse_args()
    if args.command == "bootstrap-watermarks":
        bootstrap(args.batch_id)
    elif args.command == "initial":
        if not 100 <= args.batch_size <= 100000:
            parser.error("--batch-size должен быть от 100 до 100000")
        initial_run(args.batch_size)
    elif args.command == "incremental":
        if not 100 <= args.batch_size <= 100000:
            parser.error("--batch-size должен быть от 100 до 100000")
        incremental_run(args.batch_size)
    elif args.command == "check":
        if not 1 <= args.limit <= 100:
            parser.error("--limit должен быть от 1 до 100")
        check(args.limit)
    elif args.command == "load-initial":
        if args.batch_id < 1:
            parser.error("--batch-id должен быть положительным")
        ch = clickhouse.connect()
        try:
            print("Внимание: DWH будет полностью пересобрано; витрины пока не изменятся.")
            print("Проверяем staging и Data Quality...")
            stats = run_quality(ch, args.batch_id)
            if any(invalid for total, invalid in stats.values()):
                raise ValueError("Есть ошибки Data Quality; загрузка DWH отменена")
            rebuild(ch, args.batch_id)
        finally:
            ch.close()
    elif args.command == "build-marts":
        ch = clickhouse.connect()
        try:
            print("Пересборка аналитических витрин...")
            build_marts(ch)
        finally:
            ch.close()
    elif args.command == "validate":
        if args.batch_id < 1 or not 100 <= args.chunk_size <= 100000:
            parser.error("batch-id должен быть положительным, chunk-size от 100 до 100000")
        ch = clickhouse.connect()
        try:
            run_quality(ch, args.batch_id, args.chunk_size)
        finally:
            ch.close()
    else:
        if not 100 <= args.batch_size <= 100000:
            parser.error("--batch-size должен быть от 100 до 100000")
        initial_run(args.batch_size, staging_only=True)


if __name__ == "__main__":
    main()
