"""Validate a SQL statement."""

from __future__ import annotations

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from ._errors import KnownSafeError
from ._mariadb import read_mariadb_database_name

_REJECTION_MESSAGE = "Only retrieval queries are allowed."

_ALLOWED_EXPRESSION_TYPES = frozenset(
    {
        # Query structure
        exp.Select,
        exp.Distinct,
        exp.From,
        exp.Join,
        exp.Where,
        exp.Group,
        exp.Having,
        exp.Order,
        exp.Ordered,
        exp.Limit,
        exp.Offset,
        # Tables, columns and identifiers
        exp.Table,
        exp.TableAlias,
        exp.Column,
        exp.Identifier,
        exp.Alias,
        exp.Star,
        # Literal values and parentheses
        exp.Literal,
        exp.Boolean,
        exp.Null,
        exp.Paren,
        # Comparison operators
        exp.EQ,
        exp.NEQ,
        exp.GT,
        exp.GTE,
        exp.LT,
        exp.LTE,
        # Logical operators
        exp.And,
        exp.Or,
        exp.Not,
        # Predicates
        exp.Is,
        exp.In,
        exp.Between,
        exp.Like,
        # Arithmetic operators
        exp.Add,
        exp.Sub,
        exp.Mul,
        exp.Div,
        exp.Mod,
        exp.Neg,
    }
)

_ALLOWED_SELECT_ARGUMENTS = frozenset(
    {
        "expressions",
        "distinct",
        "from_",
        "joins",
        "where",
        "group",
        "having",
        "order",
        "limit",
        "offset",
    }
)

_ALLOWED_FUNCTION_TYPES = frozenset(
    {
        # Aggregate functions
        exp.Count,
        exp.Sum,
        exp.Avg,
        exp.Min,
        exp.Max,
        # Null handling
        exp.Coalesce,
    }
)

_MAXIMUM_NODE_COUNT = 500
_MAXIMUM_NODE_DEPTH = 32
_MAXIMUM_JOIN_COUNT = 10


def _parse_single_statement(
    sql: str,
) -> exp.Expr:
    try:
        statements = sqlglot.parse(sql, read="mysql")
    except ParseError as error:
        raise KnownSafeError(_REJECTION_MESSAGE) from error

    if len(statements) != 1:
        raise KnownSafeError(_REJECTION_MESSAGE)

    statement = statements[0]

    if statement is None:
        raise KnownSafeError(_REJECTION_MESSAGE)

    return statement


def _validate_statement_type(
    statement: exp.Expr,
) -> None:
    if not isinstance(statement, exp.Select):
        raise KnownSafeError(_REJECTION_MESSAGE)


def _validate_expressions(
    statement: exp.Expr,
) -> None:
    for node in statement.walk():
        if isinstance(node, exp.Select):
            for name, value in node.args.items():
                if value is not None and name not in _ALLOWED_SELECT_ARGUMENTS:
                    raise KnownSafeError(_REJECTION_MESSAGE)

        # use type() rather than isinstance to disallow subclasses
        # which may introduce additional SQL semantics.
        if type(node) in _ALLOWED_EXPRESSION_TYPES:
            continue

        # Function approval is handled by _validate_functions()
        if isinstance(node, exp.Func):
            continue

        raise KnownSafeError(_REJECTION_MESSAGE)


def _validate_functions(
    statement: exp.Expr,
) -> None:
    for node in statement.find_all(exp.Func):
        if type(node) in _ALLOWED_EXPRESSION_TYPES:
            continue

        if type(node) not in _ALLOWED_FUNCTION_TYPES:
            raise KnownSafeError(_REJECTION_MESSAGE)


def _validate_table_references(
    statement: exp.Expr,
) -> None:
    database = read_mariadb_database_name()

    if not database:
        raise KnownSafeError(_REJECTION_MESSAGE)

    for table in statement.find_all(exp.Table):
        # Require a conventional table or view identifier
        if not isinstance(table.this, exp.Identifier):
            raise KnownSafeError(_REJECTION_MESSAGE)

        # Catalog-qualified references are not supported
        if table.catalog:
            raise KnownSafeError(_REJECTION_MESSAGE)

        # Explicit database references must match the database
        if table.db and table.db != database:
            raise KnownSafeError(_REJECTION_MESSAGE)


def _validate_query_complexity(
    statement: exp.Expr,
) -> None:
    join_count = 0

    for node_count, node in enumerate(statement.walk(), start=1):
        if node_count > _MAXIMUM_NODE_COUNT:
            raise KnownSafeError(_REJECTION_MESSAGE)

        if node.depth > _MAXIMUM_NODE_DEPTH:
            raise KnownSafeError(_REJECTION_MESSAGE)

        if isinstance(node, exp.Join):
            join_count += 1

            if join_count > _MAXIMUM_JOIN_COUNT:
                raise KnownSafeError(_REJECTION_MESSAGE)


def _generate_sql(
    statement: exp.Expr,
) -> str:
    return statement.sql(
        dialect="mysql",
        comments=False,
    )


def _apply_row_limit(
    statement: exp.Expr,
    maximum_rows: int,
) -> None:
    fetch_limit = maximum_rows + 1

    limit = statement.args.get("limit")

    if limit is not None:
        if not isinstance(limit, exp.Limit):
            raise KnownSafeError(_REJECTION_MESSAGE)

        count = limit.expression

        if not isinstance(count, exp.Literal):
            raise KnownSafeError(_REJECTION_MESSAGE)

        if not count.is_int:
            raise KnownSafeError(_REJECTION_MESSAGE)

        if len(count.this) > 20:
            raise KnownSafeError(_REJECTION_MESSAGE)

        requested_rows = int(count.this)

        if requested_rows < 0:
            raise KnownSafeError(_REJECTION_MESSAGE)

        if requested_rows <= fetch_limit:
            return

    row_count = exp.Literal.number(fetch_limit)

    new_limit = exp.Limit(this=None, expression=row_count)

    statement.set("limit", new_limit)
