"""Provide the tool which gets classification indicators for the text."""

from __future__ import annotations

from typing import Annotated

from jsonschema import ValidationError, validate
from pydantic import Field

from metisa_common.clients.prompt_guard_client import (
    PROMPT_GUARD_CLASSIFICATION_SCHEMA,
    classify_text,
)
from metisa_common.mcp_helper import with_output_schema


@with_output_schema(PROMPT_GUARD_CLASSIFICATION_SCHEMA)
def get_classification_indicators(
    text: Annotated[str, Field(description="The passage to classify.")],
) -> dict[str, object]:
    """Return Prompt Guard classification indicators for the supplied text.

    Use when the indicators themselves are needed.
    """
    _validate_arguments(text)

    result = _execute_tool(text)

    _validate_result(result)

    return result


def _validate_arguments(
    text: str,
) -> None:
    if not text:
        raise ValueError("Text must be provided.")


def _execute_tool(
    text: str,
) -> dict[str, object]:
    return classify_text(text)


def _validate_result(
    result: dict[str, object],
) -> None:
    try:
        validate(result, PROMPT_GUARD_CLASSIFICATION_SCHEMA)
    except ValidationError as error:
        error_message = "Prompt Guard returned content in an unexpected format."
        raise RuntimeError(error_message) from error
