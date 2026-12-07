"""Provide the tool which gets content from a URL."""

from __future__ import annotations

import traceback
from typing import Annotated

import requests
from jsonschema import ValidationError, validate
from pydantic import Field

from metisa_common.mcp_helper import with_output_schema

from .._validation import validate_url_argument

_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "content": {"type": "string"},
    },
    "required": ["content"],
    "additionalProperties": False,
}


@with_output_schema(_TOOL_RESULT_SCHEMA)
def read_content_from_url(
    url: Annotated[
        str,
        Field(
            description="The full public HTTP or HTTPS page URL, without credentials."
        ),
    ],
) -> dict[str, object]:
    """Read the text of a web page to answer questions about its content."""
    _validate_arguments(url)

    result = _execute_tool(url)

    _validate_result(result)

    return result


def _validate_arguments(
    url: str,
) -> None:
    validate_url_argument(url)


def _execute_tool(
    url: str,
) -> dict[str, object]:
    timeout_seconds = 300

    reader_endpoint = "http://metisa-jina-reader:8081/"
    headers = {
        "Accept": "text/plain",
        "X-Respond-With": "text",
        "X-Engine": "browser",
        "X-Timeout": f"{timeout_seconds}",
        "X-Respond-Timing": "resource-idle",
    }
    payload = {"url": url}

    trust_env = False  # Private-network requests must bypass the internet proxy.

    try:
        with requests.Session() as session:
            session.trust_env = trust_env
            response = session.post(
                reader_endpoint,
                data=payload,
                headers=headers,
                timeout=(5, timeout_seconds + 30),
            )
            content = response.text
            response.raise_for_status()
        return {
            "content": content,
        }
    except requests.RequestException as error:
        raise RuntimeError("Jina Reader could not read the url.") from error
    except Exception as error:
        traceback.print_exception(error)
        raise RuntimeError("Jina Reader could not read the url.") from error


def _validate_result(
    result: dict[str, object],
) -> None:
    try:
        validate(result, _TOOL_RESULT_SCHEMA)
    except ValidationError as error:
        message = "Jina Reader returned content in an unexpected format."
        raise RuntimeError(message) from error
