"""Provide the tool which describes database tables and views."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from jsonschema import ValidationError, validate
from pydantic import Field

from metisa_common.mcp_helper import with_output_schema

from .._errors import KnownSafeError
from .._mariadb import (
    connect_to_mariadb,
    read_mariadb_connection_settings,
)

_MAXIMUM_TABLE_COUNT = 5
_MAXIMUM_TABLE_NAME_LENGTH = 64

_COLUMNS_QUERY = """
SELECT
    t.TABLE_NAME AS table_name,
    t.TABLE_TYPE AS table_type,
    c.COLUMN_NAME AS column_name,
    c.COLUMN_TYPE AS column_type,
    c.IS_NULLABLE AS is_nullable
FROM information_schema.TABLES AS t
INNER JOIN information_schema.COLUMNS AS c
    ON c.TABLE_SCHEMA = t.TABLE_SCHEMA
    AND c.TABLE_NAME = t.TABLE_NAME
WHERE t.TABLE_SCHEMA = DATABASE()
    AND t.TABLE_TYPE IN ('BASE TABLE', 'VIEW')
    AND t.TABLE_NAME IN ({placeholders})
ORDER BY
    t.TABLE_NAME,
    c.ORDINAL_POSITION
"""

_KEYS_QUERY = """
SELECT
    TABLE_NAME AS table_name,
    CONSTRAINT_NAME AS constraint_name,
    COLUMN_NAME AS column_name,
    REFERENCED_TABLE_NAME AS referenced_table_name,
    REFERENCED_COLUMN_NAME AS referenced_column_name
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME IN ({placeholders})
    AND (
        CONSTRAINT_NAME = 'PRIMARY'
        OR REFERENCED_TABLE_SCHEMA = DATABASE()
    )
ORDER BY
    TABLE_NAME,
    CONSTRAINT_NAME,
    ORDINAL_POSITION
"""

_COLUMN_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "minLength": 1,
        },
        "type": {
            "type": "string",
            "minLength": 1,
        },
        "nullable": {
            "type": "boolean",
        },
    },
    "required": [
        "name",
        "type",
        "nullable",
    ],
    "additionalProperties": False,
}

_FOREIGN_KEY_SCHEMA = {
    "type": "object",
    "properties": {
        "columns": {
            "type": "array",
            "items": {
                "type": "string",
                "minLength": 1,
            },
            "minItems": 1,
            "uniqueItems": True,
        },
        "referenced_table": {
            "type": "string",
            "minLength": 1,
        },
        "referenced_columns": {
            "type": "array",
            "items": {
                "type": "string",
                "minLength": 1,
            },
            "minItems": 1,
            "uniqueItems": True,
        },
    },
    "required": [
        "columns",
        "referenced_table",
        "referenced_columns",
    ],
    "additionalProperties": False,
}

_TABLE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "minLength": 1,
        },
        "type": {
            "type": "string",
            "enum": [
                "table",
                "view",
            ],
        },
        "columns": {
            "type": "array",
            "items": _COLUMN_SCHEMA,
            "minItems": 1,
        },
        "primary_key": {
            "type": "array",
            "items": {
                "type": "string",
                "minLength": 1,
            },
            "uniqueItems": True,
        },
        "foreign_keys": {
            "type": "array",
            "items": _FOREIGN_KEY_SCHEMA,
        },
    },
    "required": [
        "name",
        "type",
        "columns",
        "primary_key",
        "foreign_keys",
    ],
    "additionalProperties": False,
}

_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "database": {
            "type": "string",
            "minLength": 1,
        },
        "tables": {
            "type": "array",
            "items": _TABLE_SCHEMA,
            "minItems": 1,
            "maxItems": _MAXIMUM_TABLE_COUNT,
        },
    },
    "required": [
        "database",
        "tables",
    ],
    "additionalProperties": False,
}


class _Column(TypedDict):
    name: str
    type: str
    nullable: bool


class _ForeignKey(TypedDict):
    columns: list[str]
    referenced_table: str
    referenced_columns: list[str]


class _Table(TypedDict):
    name: str
    type: str
    columns: list[_Column]
    primary_key: list[str]
    foreign_keys: list[_ForeignKey]


# Example tool call:
#   get_database_schema(
#       table_names=["actor", "film_actor"]
#   )
@with_output_schema(_TOOL_RESULT_SCHEMA)
def get_database_schema(
    table_names: Annotated[
        list[
            Annotated[
                str,
                Field(
                    min_length=1,
                    max_length=_MAXIMUM_TABLE_NAME_LENGTH,
                ),
            ]
        ],
        Field(
            description=(
                "The exact names of the tables and views whose schema "
                "is required. Use list_database_tables to discover "
                "the available names."
            ),
            min_length=1,
            max_length=_MAXIMUM_TABLE_COUNT,
        ),
    ],
) -> dict[str, object]:
    """Describe columns, data types, primary keys and foreign keys."""
    _validate_arguments(table_names)

    result = _execute_tool(table_names)

    _validate_result(result)

    return result


def _validate_arguments(
    table_names: list[str],
) -> None:
    if not table_names:
        raise KnownSafeError("At least one table name is required.")

    if len(table_names) > _MAXIMUM_TABLE_COUNT:
        raise KnownSafeError("Too many table names were supplied.")

    for table_name in table_names:
        if not table_name.strip():
            raise KnownSafeError("A table name cannot be empty.")

        if len(table_name) > _MAXIMUM_TABLE_NAME_LENGTH:
            raise KnownSafeError("A table name is too long.")

    unique_table_names = set(table_names)

    if len(unique_table_names) != len(table_names):
        raise KnownSafeError("Duplicate table names were supplied.")


def _execute_tool(
    table_names: list[str],
) -> dict[str, object]:
    try:
        return _get_database_schema(table_names)
    except KnownSafeError:
        raise
    except Exception as error:
        raise RuntimeError("Could not retrieve database schema.") from error


def _validate_result(
    result: dict[str, object],
) -> None:
    try:
        validate(result, _TOOL_RESULT_SCHEMA)
    except ValidationError as error:
        error_message = "Database schema has an unexpected format."
        raise RuntimeError(error_message) from error


# Expected shape of result:
#
#  {
#      "database": "sakila",
#      "tables": [
#          {
#              "name": "actor",
#              "type": "table",
#              "columns": [
#                  {
#                      "name": "actor_id",
#                      "type": "smallint(5) unsigned",
#                      "nullable": false
#                  },
#                  {
#                      "name": "first_name",
#                      "type": "varchar(45)",
#                      "nullable": false
#                  },
#                  {
#                      "name": "last_name",
#                      "type": "varchar(45)",
#                      "nullable": false
#                  },
#                  {
#                      "name": "last_update",
#                      "type": "timestamp",
#                      "nullable": false
#                  }
#              ],
#              "primary_key": [
#                  "actor_id"
#              ],
#              "foreign_keys": []
#          },
#          {
#              "name": "film_actor",
#              "type": "table",
#              "columns": [
#                  {
#                      "name": "actor_id",
#                      "type": "smallint(5) unsigned",
#                      "nullable": false
#                  },
#                  {
#                      "name": "film_id",
#                      "type": "smallint(5) unsigned",
#                      "nullable": false
#                  },
#                  {
#                      "name": "last_update",
#                      "type": "timestamp",
#                      "nullable": false
#                  }
#              ],
#              "primary_key": [
#                  "actor_id",
#                  "film_id"
#              ],
#              "foreign_keys": [
#                  {
#                      "columns": ["actor_id"],
#                      "referenced_table": "actor",
#                      "referenced_columns": ["actor_id"]
#                  },
#                  {
#                      "columns": ["film_id"],
#                      "referenced_table": "film",
#                      "referenced_columns": ["film_id"]
#                  }
#              ]
#          }
#      ]
#  }
def _get_database_schema(
    table_names: list[str],
) -> dict[str, object]:
    connection_settings = read_mariadb_connection_settings()
    connection = connect_to_mariadb(connection_settings)

    try:
        columns = _get_columns(connection, table_names)
        keys = _get_keys(connection, table_names)
    finally:
        connection.close()

    tables = _assemble_tables(
        table_names,
        columns,
        keys,
    )

    return {
        "database": connection_settings["database"],
        "tables": tables,
    }


def _get_columns(
    connection: Any,
    table_names: list[str],
) -> list[dict[str, Any]]:
    placeholders = ", ".join(["%s"] * len(table_names))

    query = _COLUMNS_QUERY.format(
        placeholders=placeholders,
    )

    parameters = tuple(table_names)

    with connection.cursor() as cursor:
        cursor.execute(query, parameters)
        rows = cursor.fetchall()

    return list(rows)


def _get_keys(
    connection: Any,
    table_names: list[str],
) -> list[dict[str, Any]]:
    placeholders = ", ".join(["%s"] * len(table_names))

    query = _KEYS_QUERY.format(
        placeholders=placeholders,
    )

    parameters = tuple(table_names)

    with connection.cursor() as cursor:
        cursor.execute(query, parameters)
        rows = cursor.fetchall()

    return list(rows)


def _assemble_tables(
    table_names: list[str],
    columns: list[dict[str, Any]],
    keys: list[dict[str, Any]],
) -> list[_Table]:
    tables: list[_Table] = []

    for table_name in table_names:
        table_columns = [row for row in columns if row["table_name"] == table_name]

        if not table_columns:
            raise KnownSafeError(
                "A requested table or view does not exist or is unavailable."
            )

        table_keys = [row for row in keys if row["table_name"] == table_name]

        table = _assemble_table(
            table_name,
            table_columns,
            table_keys,
        )

        tables.append(table)

    return tables


def _assemble_table(
    table_name: str,
    columns: list[dict[str, Any]],
    keys: list[dict[str, Any]],
) -> _Table:
    database_table_type = columns[0]["table_type"]

    if database_table_type == "BASE TABLE":
        table_type = "table"
    elif database_table_type == "VIEW":
        table_type = "view"
    else:
        raise RuntimeError("Database returned an unexpected table type.")

    table_columns = _assemble_columns(columns)
    primary_key = _assemble_primary_key(keys)
    foreign_keys = _assemble_foreign_keys(keys)

    return {
        "name": table_name,
        "type": table_type,
        "columns": table_columns,
        "primary_key": primary_key,
        "foreign_keys": foreign_keys,
    }


def _assemble_columns(
    rows: list[dict[str, Any]],
) -> list[_Column]:
    columns: list[_Column] = []

    for row in rows:
        is_nullable = row["is_nullable"]

        if is_nullable not in ("YES", "NO"):
            raise RuntimeError("Database returned invalid nullability.")

        column: _Column = {
            "name": row["column_name"],
            "type": row["column_type"],
            "nullable": is_nullable == "YES",
        }

        columns.append(column)

    return columns


def _assemble_primary_key(
    rows: list[dict[str, Any]],
) -> list[str]:
    primary_key: list[str] = []

    for row in rows:
        if row["constraint_name"] == "PRIMARY":
            primary_key.append(row["column_name"])

    return primary_key


def _assemble_foreign_keys(
    rows: list[dict[str, Any]],
) -> list[_ForeignKey]:
    foreign_keys: dict[str, _ForeignKey] = {}

    for row in rows:
        constraint_name = row["constraint_name"]

        if constraint_name == "PRIMARY":
            continue

        if constraint_name not in foreign_keys:
            foreign_keys[constraint_name] = {
                "columns": [],
                "referenced_table": row["referenced_table_name"],
                "referenced_columns": [],
            }

        foreign_key = foreign_keys[constraint_name]

        foreign_key["columns"].append(row["column_name"])

        foreign_key["referenced_columns"].append(row["referenced_column_name"])

    return list(foreign_keys.values())
