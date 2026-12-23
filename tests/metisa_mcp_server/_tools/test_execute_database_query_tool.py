from __future__ import annotations

import pytest

from metisa_mcp_server._errors import KnownSafeError
from metisa_mcp_server._tools._execute_database_query_tool import (
    validate_retrieval_query,
)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT * FROM actor",
        "SELECT COUNT(*) FROM film",
        "SELECT first_name, last_name FROM actor",
        "SELECT * FROM film WHERE film_id = 123",
        "SELECT * FROM actor ORDER BY last_name LIMIT 10",
        """
        SELECT
            rating,
            COUNT(*) AS film_count
        FROM film
        GROUP BY rating
        """,
        """
        SELECT
            a.first_name,
            a.last_name,
            COUNT(*) AS film_count
        FROM actor AS a
        INNER JOIN film_actor AS fa
            ON fa.actor_id = a.actor_id
        GROUP BY
            a.actor_id,
            a.first_name,
            a.last_name
        ORDER BY film_count DESC
        LIMIT 5
        """,
    ],
)
def test_accept_retrieval_query(sql: str) -> None:
    approved_sql = validate_retrieval_query(sql)

    assert approved_sql


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   ",
        "DELETE FROM film",
        "UPDATE film SET title = 'Example'",
        "INSERT INTO actor (actor_id) VALUES (123)",
        "DROP TABLE film",
        "TRUNCATE TABLE actor",
        "CREATE TABLE example (id INT)",
        "ALTER TABLE film ADD example INT",
        "START TRANSACTION",
        "COMMIT",
        "ROLLBACK",
        "SET @example = 1",
        "SELECT 1 INTO @example",
        "SELECT * FROM film FOR UPDATE",
        "SELECT SLEEP(10)",
        "SELECT 1; SELECT 2",
    ],
)
def test_reject_non_retrieval_query(sql: str) -> None:
    with pytest.raises(KnownSafeError) as error:
        validate_retrieval_query(sql)

    assert str(error.value) == "Only retrieval queries are allowed."
