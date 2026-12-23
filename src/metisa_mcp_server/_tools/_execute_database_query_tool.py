"""Execute SQL against the configured MariaDB database."""

from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal
from typing import Annotated

from pydantic import Field
from pymysql.cursors import Cursor
from pymysql.err import OperationalError

from metisa_common.mcp_helper import with_output_schema

from .._errors import KnownSafeError
from .._mariadb import connect_to_mariadb, read_mariadb_connection_settings
from .._sql_validator import (
    _apply_row_limit,
    _generate_sql,
    _parse_single_statement,
    _validate_expressions,
    _validate_functions,
    _validate_query_complexity,
    _validate_statement_type,
    _validate_table_references,
)

_MAXIMUM_QUERY_EXECUTION_SECONDS = 5
_MARIADB_STATEMENT_TIMEOUT_ERROR = 1969
_MAXIMUM_RETURNED_ROWS = 100

_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "columns": {
            "type": "array",
            "items": {"type": "string"},
        },
        "rows": {
            "type": "array",
            "items": {
                "type": "array",
                "items": {"type": ["string", "number", "boolean", "null"]},
            },
        },
        "row_count": {"type": "integer"},
        "truncated": {"type": "boolean"},
    },
    "required": ["columns", "rows", "row_count", "truncated"],
    "additionalProperties": False,
}


@with_output_schema(_TOOL_RESULT_SCHEMA)
def execute_database_query(
    sql: Annotated[str, Field(description="A MariaDB SQL statement to execute.")],
) -> dict[str, object]:
    """Execute a read-only MariaDB retrieval query.

    Use get_database_schema to check table names, columns and relationships.

    Only SELECT queries are permitted. Queries have a maximum execution
    time of 5 seconds and return at most 100 rows.

    The row_count property gives the number of rows returned.

    If truncated is true, additional rows were available. Use a deterministic
    ORDER BY clause with LIMIT and OFFSET to retrieve subsequent rows.

    Rows contain values in the order specified by the columns collection.
    Decimal and temporal values are strings. Binary values are hexadecimal.
    """
    approved_sql = validate_retrieval_query(sql)

    executable_sql = _apply_execution_timeout(approved_sql)

    settings = read_mariadb_connection_settings()
    connection = connect_to_mariadb(settings)
    try:
        # A positional cursor preserves duplicate column names in joins.
        with connection.cursor(Cursor) as cursor:
            cursor.execute(executable_sql)

            if cursor.description is None:
                raise RuntimeError("Database query did not return a result set.")

            columns = [field[0] for field in cursor.description]

            records = cursor.fetchall()

    except OperationalError as error:
        if error.args and error.args[0] == _MARIADB_STATEMENT_TIMEOUT_ERROR:
            raise KnownSafeError(
                "Database query exceeded the maximum execution time."
            ) from error
        raise
    finally:
        connection.close()

    truncated = len(records) > _MAXIMUM_RETURNED_ROWS
    records = records[:_MAXIMUM_RETURNED_ROWS]

    rows = []

    for record in records:
        row = [_serialize_value(value) for value in record]
        rows.append(row)

    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }


def validate_retrieval_query(
    sql: str,
) -> str:
    """Validate the SQL and return the approved SQL."""
    statement = _parse_single_statement(sql)

    _validate_statement_type(statement)
    _validate_expressions(statement)
    _validate_functions(statement)
    _validate_table_references(statement)
    _validate_query_complexity(statement)

    _apply_row_limit(statement, _MAXIMUM_RETURNED_ROWS)

    approved_sql = _generate_sql(statement)

    return approved_sql


def _serialize_value(value: object) -> object:
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, (Decimal, timedelta)):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def _apply_execution_timeout(
    approved_sql: str,
) -> str:
    return (
        f"SET STATEMENT max_statement_time = "
        f"{_MAXIMUM_QUERY_EXECUTION_SECONDS} FOR\n"
        f"{approved_sql}"
    )
