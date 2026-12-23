"""Provide the tool which gets a list of the tables in the database."""

from __future__ import annotations

from jsonschema import ValidationError, validate

from metisa_common.mcp_helper import with_output_schema

from .._mariadb import (
    connect_to_mariadb,
    read_mariadb_connection_settings,
)

_LIST_DATABASE_TABLES_QUERY = """
SELECT
    TABLE_NAME AS table_name,
    TABLE_TYPE as table_type
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_TYPE IN ('BASE TABLE', 'VIEW')
ORDER BY TABLE_NAME
"""

_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "database": {
            "type": "string",
            "minLength": 1,
        },
        "tables": {
            "type": "array",
            "items": {
                "type": "string",
                "minLength": 1,
            },
            "uniqueItems": True,
        },
        "views": {
            "type": "array",
            "items": {
                "type": "string",
                "minLength": 1,
            },
            "uniqueItems": True,
        },
    },
    "required": [
        "database",
        "tables",
        "views",
    ],
    "additionalProperties": False,
}


@with_output_schema(_TOOL_RESULT_SCHEMA)
def list_database_tables() -> dict[str, object]:
    """Get the list of database tables."""
    _validate_arguments()

    result = _execute_tool()

    _validate_result(result)

    return result


def _validate_arguments() -> None:
    pass


def _execute_tool() -> dict[str, object]:
    try:
        return _list_database_tables()
    except Exception as error:
        raise RuntimeError("Could not list database tables and views.") from error


def _validate_result(
    result: dict[str, object],
) -> None:
    try:
        validate(result, _TOOL_RESULT_SCHEMA)
    except ValidationError as error:
        error_message = "Database returned content in an unexpected format."
        raise RuntimeError(error_message) from error


# Expected result:
#  {
#      "database": "sakila",
#      "tables": [
#          "actor",
#          "address",
#          "category",
#          "city",
#          "country",
#          "customer",
#          "film",
#          "film_actor",
#          "film_category",
#          "film_text",
#          "inventory",
#          "language",
#          "payment",
#          "rental",
#          "staff",
#          "store"
#      ],
#      "views": [
#          "actor_info",
#          "customer_list",
#          "film_list",
#          "nicer_but_slower_film_list",
#          "sales_by_film_category",
#          "sales_by_store",
#          "staff_list"
#      ]
#  }
def _list_database_tables() -> dict[str, object]:
    connection_settings = read_mariadb_connection_settings()
    connection = connect_to_mariadb(connection_settings)

    try:
        with connection.cursor() as cursor:
            cursor.execute(_LIST_DATABASE_TABLES_QUERY)
            rows = cursor.fetchall()
    finally:
        connection.close()

    tables: list[str] = []
    views: list[str] = []

    for row in rows:
        table_name = row["table_name"]
        table_type = row["table_type"]

        if table_type == "BASE TABLE":
            tables.append(table_name)
        elif table_type == "VIEW":
            views.append(table_name)
        else:
            raise RuntimeError("Database returned an unexpected table type.")

    return {
        "database": connection_settings["database"],
        "tables": tables,
        "views": views,
    }
