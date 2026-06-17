import argparse

from migration import MigrationTool


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Утилита для синхронизации структуры PostgreSQL базы данных. "
            "Структура целевой БД приводится к структуре исходной БД."
        )
    )

    parser.add_argument(
        "--source-url",
        required=True,
        help=(
            "URL исходной/эталонной PostgreSQL базы данных. "
            "Пример: postgresql+psycopg://user:password@localhost:5432/test_db"
        ),
    )

    parser.add_argument(
        "--target-url",
        required=True,
        help=(
            "URL целевой PostgreSQL базы данных, структуру которой нужно изменить. "
            "Пример: postgresql+psycopg://user:password@localhost:5432/prod_db"
        ),
    )

    parser.add_argument(
        "--schema",
        default="public",
        help="Название PostgreSQL-схемы. По умолчанию: public.",
    )

    parser.add_argument(
        "--no-alter-existing-columns",
        action="store_true",
        help=(
            "Не изменять существующие столбцы, даже если отличаются тип, "
            "nullable, default или comment."
        ),
    )

    parser.add_argument(
        "--delete-extra-columns",
        action="store_true",
        help=(
            "Лишние столбцы, которые есть только в целевой БД, переименовывает в _depricated"
        ),
    )

    parser.add_argument(
        "--deprecated-suffix",
        default="_deprecated",
        help=(
            "Суффикс для переименования лишних столбцов. "
            "По умолчанию: _deprecated."
        ),
    )

    return parser.parse_args()


def main() -> None:
    print(r"Наверно, только наверно база случайно удалилась ¯\_(ツ)_/¯")
    args = parse_args()

    migrator = MigrationTool(
        source_url=args.source_url,
        target_url=args.target_url,
        schema=args.schema,
        alter_existing_columns=not args.no_alter_existing_columns,
        delete_extra_columns=args.delete_extra_columns,
        deprecated_suffix=args.deprecated_suffix,
    )

    migrator.migrate()
    print("Ладно, я пошутил")


if __name__ == "__main__":
    main()