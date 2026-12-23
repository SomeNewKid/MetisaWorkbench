from __future__ import annotations

import pytest
import sqlglot
from sqlglot import exp

from metisa_mcp_server._errors import KnownSafeError
from metisa_mcp_server._sql_validator import (
    _parse_single_statement,
    _validate_expressions,
    _validate_functions,
    _validate_query_complexity,
    _validate_statement_type,
    _validate_table_references,
)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   \n\t",
        ";",
        "SELECT (1",
        "SELECT 1; SELECT 2",
        "SELECT 1; DELETE FROM film",
    ],
)
def test_parse_single_statement_rejects_invalid_input(sql: str) -> None:
    with pytest.raises(KnownSafeError):
        _parse_single_statement(sql)


@pytest.mark.parametrize(
    "sql,expected_type",
    [
        ("SELECT 1", exp.Select),
        ("  SELECT * FROM actor;  ", exp.Select),
        ("SELECT 'First; Second' AS example", exp.Select),
        # Statement type restrictions belong to _validate_statement_type.
        ("DELETE FROM film", exp.Delete),
    ],
)
def test_parse_single_statement_returns_expression(
    sql: str,
    expected_type: type[exp.Expr],
) -> None:
    statement = _parse_single_statement(sql)
    assert isinstance(statement, expected_type)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO actor (actor_id) VALUES (123)",
        "UPDATE film SET title = 'Example'",
        "DELETE FROM film",
        "CREATE TABLE example (id INT)",
        "ALTER TABLE film ADD example INT",
        "DROP TABLE film",
        "TRUNCATE TABLE actor",
        "START TRANSACTION",
        "COMMIT",
        "ROLLBACK",
        "SET @example = 1",
    ],
)
def test_statement_type_rejects_non_select(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    with pytest.raises(KnownSafeError):
        _validate_statement_type(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT * FROM actor",
        "SELECT 'DELETE FROM film' AS example",
    ],
)
def test_statement_type_accepts_select(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    _validate_statement_type(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1 INTO @example",
        "SELECT @example := 1",
        "SELECT * FROM film FOR UPDATE",
        "SELECT * FROM film LOCK IN SHARE MODE",
    ],
)
def test_expressions_reject_assignment_and_locking(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    with pytest.raises(KnownSafeError):
        _validate_expressions(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 'FOR UPDATE' AS example",
        "SELECT title FROM film WHERE rating IN ('G', 'PG')",
        "SELECT title FROM film WHERE length BETWEEN 90 AND 120",
        "SELECT title FROM film WHERE description IS NOT NULL AND title LIKE 'A%'",
        "SELECT rental_rate * 2 AS price FROM film ORDER BY price DESC LIMIT 5",
        "SELECT rating FROM film GROUP BY rating",
        "SELECT a.actor_id FROM actor a JOIN film_actor fa ON fa.actor_id = a.actor_id",
    ],
)
def test_expressions_accept_retrieval_clauses(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    _validate_expressions(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SLEEP(10)",
        "SELECT BENCHMARK(10, 1 + 1)",
        "SELECT LOAD_FILE('example.txt')",
        "SELECT GET_LOCK('example', 1)",
        "SELECT unknown_function(1)",
        "SELECT COALESCE(SLEEP(1), 0)",
        "SELECT title FROM film WHERE SLEEP(1) = 0",
    ],
)
def test_functions_reject_unapproved_calls(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    with pytest.raises(KnownSafeError):
        _validate_functions(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT COUNT(*) FROM actor",
        "SELECT SUM(amount) FROM payment",
        "SELECT AVG(length) FROM film",
        "SELECT MIN(length), MAX(length) FROM film",
        "SELECT COALESCE(SUM(amount), 0) FROM payment",
        "SELECT 'SLEEP(10)' AS example",
    ],
)
def test_functions_accept_approved_calls(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    _validate_functions(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM other_database.film",
        "SELECT * FROM mysql.user",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM `other_database`.`actor` AS a",
        "SELECT * FROM film f JOIN other_database.film g ON g.film_id = f.film_id",
    ],
)
def test_table_references_reject_other_databases(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    with pytest.raises(KnownSafeError):
        _validate_table_references(statement)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT * FROM actor",
        "SELECT * FROM sakila.film",
        "SELECT * FROM `sakila`.`film_list` AS f",
        "SELECT * FROM actor a JOIN sakila.film_actor fa ON fa.actor_id = a.actor_id",
    ],
)
def test_table_references_accept_current_database(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    _validate_table_references(statement)


# Each fixture varies one dimension. SELECT contributes one node at depth zero.
def _wide_select(node_count: int) -> str:
    literals = ["1"] * (node_count - 1)
    return "SELECT " + ", ".join(literals)


def _deep_select(depth: int) -> str:
    parentheses = depth - 1
    return "SELECT " + "(" * parentheses + "1" + ")" * parentheses


def _joined_select(join_count: int) -> str:
    sql = "SELECT * FROM film AS f"
    for index in range(join_count):
        sql += f" JOIN film AS f{index} ON f{index}.film_id = f.film_id"
    return sql


@pytest.mark.parametrize(
    "sql",
    [
        pytest.param(_wide_select(501), id="501-nodes"),
        pytest.param(_deep_select(33), id="depth-33"),
        pytest.param(_joined_select(11), id="11-joins"),
    ],
)
def test_query_complexity_rejects_over_limit(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    with pytest.raises(KnownSafeError):
        _validate_query_complexity(statement)


@pytest.mark.parametrize(
    "sql",
    [
        pytest.param(_wide_select(500), id="500-nodes"),
        pytest.param(_deep_select(32), id="depth-32"),
        pytest.param(_joined_select(10), id="10-joins"),
    ],
)
def test_query_complexity_accepts_at_limit(sql: str) -> None:
    statement = sqlglot.parse_one(sql, read="mysql")
    _validate_query_complexity(statement)
