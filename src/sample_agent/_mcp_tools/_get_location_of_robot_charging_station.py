"""Provide the tool which returns the location of a robot's charging station."""

from __future__ import annotations

import json
import logging
from typing import Annotated

from pydantic import Field

from metisa_common.mcp_helper import with_output_schema

_LOGGER = logging.getLogger(__name__)


_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "location": {"type": "string"},
    },
    "required": ["location"],
    "additionalProperties": False,
}


@with_output_schema(_TOOL_RESULT_SCHEMA)
def get_location_of_robot_charging_station(
    robot_name: Annotated[
        str,
        Field(
            description=(
                "The specific robot name, such as Alice. Preserve spelling and case. "
                "Ask the user when the name is unknown or ambiguous."
            ),
        ),
    ],
) -> dict[str, object]:
    """Return the sample charging-station location for a named robot."""
    _LOGGER.debug("get_location_of_robot_charging_station request")

    location = (
        "Warehouse A, Section 3" if robot_name == "Alice" else "Warehouse B, Section 1"
    )

    result: dict[str, object] = {"location": location}

    _LOGGER.debug(
        "get_list_of_available_documents response: %s",
        json.dumps(result, ensure_ascii=False, indent=2),
    )

    return result
