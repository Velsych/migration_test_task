import copy
from dataclasses import dataclass
from typing import Any, Optional

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, Engine, Inspector, MetaData, Table, create_engine, inspect

ColumnInfo = dict[str, Any]


@dataclass(frozen=True)
class TableDiff:
    added: list[str]
    deleted: list[str]
    altered: list[str]


@dataclass(frozen=True)
class ColumnDiff:
    name: str
    added: list[ColumnInfo]
    deleted: list[ColumnInfo]
    altered: list[tuple[ColumnInfo, ColumnInfo]]


class MigrationTool:

    def __init__(
        self,
        source_url: str,
        target_url: str,
        *,
        schema: str = "public",
        alter_existing_columns: bool = True,
        delete_extra_columns: bool = False,
        deprecated_suffix: str = "_deprecated",
        pool_pre_ping: bool = True,
    ) -> None:
        self.source_url = source_url
        self.target_url = target_url
        self.schema = schema
        self.alter_existing_columns = alter_existing_columns
        self.delete_extra_columns = delete_extra_columns
        self.deprecated_suffix = deprecated_suffix

        self.source_engine: Engine = create_engine(
            self.source_url,
            pool_pre_ping=pool_pre_ping,
        )
        self.target_engine: Engine = create_engine(
            self.target_url,
            pool_pre_ping=pool_pre_ping,
        )

        self.source_inspect: Inspector = inspect(self.source_engine)
        self.target_inspect: Inspector = inspect(self.target_engine)

    def migrate(self) -> None:
        table_diff = self.get_diff_tables()

        self.add_tables(table_diff.added)

        column_diffs = self.get_diff_columns(table_diff.altered)

        with self.target_engine.begin() as connection:
            operations = self.make_operations(connection)
            self.alterator(operations, column_diffs)

    def make_operations(self, connection: Any) -> Operations:
        context = MigrationContext.configure(connection)
        return Operations(context)

    def get_diff_tables(self) -> TableDiff:
        source_tables = set(
            self.source_inspect.get_table_names(schema=self.schema))
        target_tables = set(
            self.target_inspect.get_table_names(schema=self.schema))

        overall_tables = source_tables | target_tables

        added: list[str] = []
        deleted: list[str] = []
        altered: list[str] = []

        for table_name in overall_tables:
            if table_name not in target_tables:
                added.append(table_name)
            elif table_name not in source_tables:
                deleted.append(table_name)
            else:
                altered.append(table_name)

        return TableDiff(
            added=added,
            deleted=deleted,
            altered=altered,
        )

    def add_tables(self, table_names: list[str]) -> None:
        if not table_names:
            return

        metadata = MetaData()
        tables: list[Table] = []

        for table_name in table_names:
            table = Table(
                table_name,
                metadata,
                schema=self.schema,
                autoload_with=self.source_engine,
            )
            tables.append(table)

        metadata.create_all(
            bind=self.target_engine,
            tables=tables,
            checkfirst=True,
        )

    def get_diff_columns(self, alter_tables: list[str]) -> list[ColumnDiff]:
        result: list[ColumnDiff] = []

        for table_name in alter_tables:
            added: list[ColumnInfo] = []
            deleted: list[ColumnInfo] = []
            altered: list[tuple[ColumnInfo, ColumnInfo]] = []

            source_table_columns = self.source_inspect.get_columns(
                table_name,
                schema=self.schema,
            )
            target_table_columns = self.target_inspect.get_columns(
                table_name,
                schema=self.schema,
            )

            source_column_names = {
                column["name"]: column
                for column in source_table_columns
            }
            target_column_names = {
                column["name"]: column
                for column in target_table_columns
            }

            unified_column_names = (source_column_names.keys()
                                    | target_column_names.keys())

            for column_name in unified_column_names:
                if column_name not in target_column_names:
                    added.append(source_column_names[column_name])
                elif column_name not in source_column_names:
                    deleted.append(target_column_names[column_name])
                else:
                    source_column = source_column_names[column_name]
                    target_column = target_column_names[column_name]

                    if self.columns_are_different(source_column,
                                                  target_column):
                        altered.append((source_column, target_column))

            result.append(
                ColumnDiff(
                    name=table_name,
                    added=added,
                    deleted=deleted,
                    altered=altered,
                ))

        return result

    def add_columns(
        self,
        column_names: list[ColumnInfo],
        batch_op: Any,
    ) -> None:
        for column_info in column_names:
            new_column = self.make_column(column_info)
            batch_op.add_column(new_column)

    def delete_columns(
        self,
        column_names: list[ColumnInfo],
        batch_op: Any,
    ) -> None:
        if not self.delete_extra_columns:
            return
        for column_info in column_names:
            column_name = column_info["name"]

            if column_name.endswith(self.deprecated_suffix):
                continue

            deprecated_name = self.make_deprecated_column_name(column_name)

            batch_op.alter_column(
                column_name,
                new_column_name=deprecated_name,
                existing_type=column_info["type"],
                existing_nullable=column_info.get("nullable", True),
                existing_server_default=self.to_server_default(
                    column_info.get("default")),
                existing_comment=column_info.get("comment"),
            )

    def alter_columns(
        self,
        column_pairs: list[tuple[ColumnInfo, ColumnInfo]],
        batch_op: Any,
    ) -> None:
        if not self.alter_existing_columns:
            return

        for source_column, target_column in column_pairs:
            column_name = source_column["name"]

            if self.type_changed(source_column, target_column):
                deprecated_name = self.make_deprecated_column_name(column_name)

                batch_op.alter_column(
                    column_name,
                    new_column_name=deprecated_name,
                    existing_type=target_column["type"],
                    existing_nullable=target_column.get("nullable", True),
                    existing_server_default=self.to_server_default(
                        target_column.get("default")),
                    existing_comment=target_column.get("comment"),
                )

                new_column = self.make_column(source_column,
                                              force_nullable=True)
                batch_op.add_column(new_column)
                continue

            kwargs = self.get_alter_column_kwargs(
                source_column=source_column,
                target_column=target_column,
            )

            if not kwargs:
                continue

            batch_op.alter_column(
                column_name,
                **kwargs,
            )

    def alterator(
        self,
        operations: Operations,
        diffs: list[ColumnDiff],
    ) -> None:
        for diff in diffs:
            with operations.batch_alter_table(
                    diff.name,
                    schema=self.schema,
            ) as batch_op:
                self.add_columns(diff.added, batch_op)
                self.alter_columns(diff.altered, batch_op)
                self.delete_columns(diff.deleted, batch_op)

    def make_column(
        self,
        column_info: ColumnInfo,
        force_nullable: bool = False,
    ) -> Column[Any]:
        args: list[Any] = [
            column_info["name"],
            copy.copy(column_info["type"]),
        ]

        identity = self.make_identity(column_info)
        if identity is not None:
            args.append(identity)

        computed = self.make_computed(column_info)
        if computed is not None:
            args.append(computed)

        kwargs: dict[str, Any] = {
            "nullable":
            True if force_nullable else column_info.get("nullable", True),
            "primary_key":
            bool(column_info.get("primary_key", False)),
        }

        default = column_info.get("default")
        if default is not None and identity is None and computed is None:
            kwargs["server_default"] = self.to_server_default(default)

        comment = column_info.get("comment")
        if comment is not None:
            kwargs["comment"] = comment

        return Column(*args, **kwargs)

    def make_identity(self, column_info: ColumnInfo) -> Optional[sa.Identity]:
        identity_info = column_info.get("identity")

        if not identity_info:
            return None

        allowed_keys = {
            "always",
            "start",
            "increment",
            "minvalue",
            "maxvalue",
            "cycle",
            "cache",
            "order",
        }

        kwargs = {
            key: value
            for key, value in identity_info.items()
            if key in allowed_keys and value is not None
        }

        return sa.Identity(**kwargs)

    def make_computed(self, column_info: ColumnInfo) -> Optional[sa.Computed]:
        computed_info = column_info.get("computed")

        if not computed_info:
            return None

        sqltext = computed_info.get("sqltext")

        if not sqltext:
            return None

        return sa.Computed(
            sqltext,
            persisted=computed_info.get("persisted"),
        )

    def columns_are_different(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> bool:
        return (self.type_changed(source_column, target_column)
                or self.nullable_changed(source_column, target_column)
                or self.default_changed(source_column, target_column)
                or self.comment_changed(source_column, target_column))

    def get_alter_column_kwargs(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "existing_type":
            target_column["type"],
            "existing_nullable":
            target_column.get("nullable", True),
            "existing_server_default":
            self.to_server_default(target_column.get("default")),
            "existing_comment":
            target_column.get("comment"),
        }

        changed = False

        if self.type_changed(source_column, target_column):
            kwargs["type_"] = source_column["type"]
            changed = True

        if self.nullable_changed(source_column, target_column):
            kwargs["nullable"] = source_column.get("nullable", True)
            changed = True

        if self.default_changed(source_column, target_column):
            kwargs["server_default"] = self.to_server_default(
                source_column.get("default"))
            changed = True

        if self.comment_changed(source_column, target_column):
            kwargs["comment"] = source_column.get("comment")
            changed = True

        return kwargs if changed else {}

    def type_changed(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> bool:
        return self.type_as_string(source_column) != self.type_as_string(
            target_column)

    def nullable_changed(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> bool:
        return source_column.get("nullable", True) != target_column.get(
            "nullable",
            True,
        )

    def default_changed(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> bool:
        return self.default_as_string(source_column) != self.default_as_string(
            target_column)

    def comment_changed(
        self,
        source_column: ColumnInfo,
        target_column: ColumnInfo,
    ) -> bool:
        return source_column.get("comment") != target_column.get("comment")

    def type_as_string(self, column_info: ColumnInfo) -> str:
        return column_info["type"].compile(dialect=self.target_engine.dialect)

    def default_as_string(self, column_info: ColumnInfo) -> Optional[str]:
        value = column_info.get("default")
        return None if value is None else str(value).strip()

    def to_server_default(self, value: Any) -> Any:
        if value is None:
            return None

        return sa.text(str(value))

    def make_deprecated_column_name(self, column_name: str) -> str:
        return f"{column_name}{self.deprecated_suffix}"
