"""Provide MariaDB connection management for MCP Server tools."""

from __future__ import annotations

import importlib
import os
from typing import Any, TypedDict

from metisa_common.secrets_helper import load_secrets

_MARIADB_HOST_ENVIRONMENT_VARIABLE = "MARIADB_HOST"
_MARIADB_PORT_ENVIRONMENT_VARIABLE = "MARIADB_PORT"
_MARIADB_DATABASE_ENVIRONMENT_VARIABLE = "MARIADB_DATABASE"
_MARIADB_CREDENTIALS_SECRET_NAME = "SANDBOX_TESTER_MARIADB_CREDENTIALS"

_DEFAULT_MARIADB_HOST = "metisa-haproxy"
_DEFAULT_MARIADB_PORT = 3306
_DEFAULT_MARIADB_DATABASE = "sakila"


class MariaDBConnectionSettings(TypedDict):
    host: str
    port: int
    user: str
    password: str
    database: str


def read_mariadb_database_name() -> str:
    """Return the configured MariaDB database name."""
    return os.environ.get(
        _MARIADB_DATABASE_ENVIRONMENT_VARIABLE,
        _DEFAULT_MARIADB_DATABASE,
    )


def read_mariadb_connection_settings() -> MariaDBConnectionSettings:
    """Read the MariaDB connection settings and credentials."""
    username, password = _read_mariadb_credentials()

    host = os.environ.get(
        _MARIADB_HOST_ENVIRONMENT_VARIABLE,
        _DEFAULT_MARIADB_HOST,
    )

    port = _read_mariadb_port()

    database = read_mariadb_database_name()

    return {
        "host": host,
        "port": port,
        "user": username,
        "password": password,
        "database": database,
    }


def connect_to_mariadb(
    connection_settings: MariaDBConnectionSettings,
) -> Any:
    """Establish a connection to MariaDB using a dictionary cursor."""
    pymysql: Any = importlib.import_module("pymysql")

    return pymysql.connect(
        host=connection_settings["host"],
        port=connection_settings["port"],
        user=connection_settings["user"],
        password=connection_settings["password"],
        database=connection_settings["database"],
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
    )


def _read_mariadb_credentials() -> tuple[str, str]:
    secrets = load_secrets()

    value = secrets[_MARIADB_CREDENTIALS_SECRET_NAME]
    if value is None:
        raise RuntimeError(
            f"Secret '{_MARIADB_CREDENTIALS_SECRET_NAME}' is not configured."
        )

    username, separator, password = value.partition(",")

    if not separator or not username.strip() or not password:
        raise RuntimeError(
            f"Secret '{_MARIADB_CREDENTIALS_SECRET_NAME}' must use "
            "the format 'username,password'."
        )

    return username.strip(), password


def _read_mariadb_port() -> int:
    value = os.environ.get(_MARIADB_PORT_ENVIRONMENT_VARIABLE)

    if value is None:
        return _DEFAULT_MARIADB_PORT

    try:
        port = int(value)
    except ValueError as error:
        raise RuntimeError("MARIADB_PORT must be an integer TCP port.") from error

    if port < 1 or port > 65535:
        raise RuntimeError("MARIADB_PORT must be between 1 and 65535.")

    return port
