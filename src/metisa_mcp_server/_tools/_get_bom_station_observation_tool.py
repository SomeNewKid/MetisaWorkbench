"""Provide the tool which gets content from a URL."""

from __future__ import annotations

from itertools import chain
from typing import Annotated

import ijson
import requests
from pydantic import Field

from metisa_common.mcp_helper import with_output_schema

_TOOL_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "header": {"type": "object"},
        "data": {"type": "object"},
    },
    "required": ["header", "data"],
    "additionalProperties": False,
}


@with_output_schema(_TOOL_RESULT_SCHEMA)
def get_bom_station_observation(
    product_identifier: Annotated[str, Field(pattern=r"^ID[A-Z][0-9]{5}$")],
    station_identifier: Annotated[str, Field(pattern=r"^[0-9]{5}$")],
) -> dict[str, object]:
    """Return the BoM header and latest observation for a station."""
    url = (
        f"https://www.bom.gov.au/fwo/{product_identifier}/"
        f"{product_identifier}.{station_identifier}.json"
    )
    return _read_station_observation(url)


def _read_station_observation(
    url: str,
) -> dict[str, object]:
    result: dict[str, object] = {}
    headers = {
        "User-Agent": "Mozilla/5.0",
    }

    with requests.get(
        url, 
        headers=headers,
        stream=True, 
        timeout=(5, 30),
    ) as response:
        response.raise_for_status()
        response.raw.decode_content = True

        events = ijson.parse(response.raw, buf_size=4096, use_float=True)
        for item_start in events:
            path, event, _ = item_start
            if event != "start_map":
                continue

            if path == "observations.header.item" and "header" not in result:
                item_events = chain((item_start,), events)
                result["header"] = next(ijson.items(item_events, path))
            elif path == "observations.data.item" and "data" not in result:
                item_events = chain((item_start,), events)
                observation = next(ijson.items(item_events, path))
                if observation.get("sort_order") == 0:
                    result["data"] = observation

            if "header" in result and "data" in result:
                return result

    raise ValueError("Weather response is missing the header or observation 0.")
