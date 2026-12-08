"""Tools for the weather sidekick."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import Field

from metisa_common.clients.mcp_client import get_mcp_server_tool_result
from metisa_common.mcp_helper import with_output_schema

_WEATHER_STATION_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "product_identifier": {"type": "string"},
        "station_identifier": {"type": "string"},
    },
    "required": [
        "product_identifier",
        "station_identifier",
    ],
    "additionalProperties": False,
}

_WEATHER_STATION_REPORT_SCHEMA = {
    "type": "object",
    "description": (
        "The latest recorded weather observations for an Australian city. "
        "These are observations, not forecasts. "
        "Null indicates that a measurement is unavailable."
    ),
    "properties": {
        "city": {
            "type": "string",
            "description": "The city for which weather observations were requested.",
        },
        "observed_at": {
            "type": "string",
            "format": "date-time",
            "description": (
                "The observation timestamp in ISO 8601 format, "
                "including the local UTC offset."
            ),
        },
        "air_temperature_celsius": {
            "type": ["number", "null"],
            "description": "The measured air temperature in degrees Celsius.",
        },
        "apparent_temperature_celsius": {
            "type": ["number", "null"],
            "description": (
                "The perceived air temperature in degrees Celsius, "
                "accounting for wind and humidity."
            ),
        },
        "relative_humidity_percent": {
            "type": ["number", "null"],
            "minimum": 0,
            "maximum": 100,
            "description": "The relative humidity as a percentage.",
        },
        "cloud_cover": {
            "type": ["string", "null"],
            "description": (
                "A description of observed cloud coverage, such as Clear, "
                "Partly cloudy or Cloudy. "
                "Null does not indicate clear skies."
            ),
        },
        "weather_conditions": {
            "type": ["string", "null"],
            "description": (
                "A description of observed weather conditions, "
                "such as Rain, Drizzle, Fog or Thunderstorm. "
                "Null indicates that weather conditions are unknown, "
                "not that the weather is fine."
            ),
        },
        "rainfall_since_9am_mm": {
            "type": ["number", "null"],
            "minimum": 0,
            "description": (
                "Accumulated precipitation in millimetres since 9 am "
                "at the start of the current reporting period. "
                "This does not establish whether it is currently raining."
            ),
        },
        "wind_direction": {
            "type": ["string", "null"],
            "description": (
                "The compass direction from which the wind originates, "
                "such as N, NE or SE. "
                "May also indicate calm or variable winds."
            ),
        },
        "wind_speed_kmh": {
            "type": ["number", "null"],
            "minimum": 0,
            "description": "The average wind speed in kilometres per hour.",
        },
        "wind_gust_kmh": {
            "type": ["number", "null"],
            "minimum": 0,
            "description": "The reported peak wind gust speed in kilometres per hour.",
        },
    },
    "required": [
        "city",
        "observed_at",
        "air_temperature_celsius",
        "apparent_temperature_celsius",
        "relative_humidity_percent",
        "cloud_cover",
        "weather_conditions",
        "rainfall_since_9am_mm",
        "wind_direction",
        "wind_speed_kmh",
        "wind_gust_kmh",
    ],
    "additionalProperties": False,
}

_CITY_NAME_DESCRIPTION = (
    "The specific city's name, resolved from the request or conversation. "
    "Expected value is one of the following: "
    "'Canberra', 'Sydney', 'Melbourne', 'Brisbane', "
    "'Perth', 'Adelaide', 'Hobart', 'Darwin'."
)

_PRODUCT_IDENTIFIER_DESCRIPTION = (
    "Identifies a collection of weather observation products. "
    "Found by calling the get_weather_station_details tool and "
    "providing the name of an Australian city."
)

_STATION_IDENTIFIER_DESCRIPTION = (
    "Identifies an individual weather station within that collection. "
    "Found by calling the get_weather_station_details tool and "
    "providing the name of an Australian city."
)


# Use only the capital cities, and hard-code their product and station IDs.
# This is just to minimize network activity and to omit persistence requirements,
# so that the focus is on how the sidekick agent is used by other agents.
@with_output_schema(_WEATHER_STATION_RESULT_SCHEMA)
def get_weather_station_details(
    city_name: Annotated[str, Field(min_length=1, description=_CITY_NAME_DESCRIPTION)],
) -> dict[str, object]:
    """Return the details of the weather station."""
    original_city = city_name.strip()
    city_name = original_city.lower()
    if not city_name:
        raise ValueError("City name must be provided.")

    product_id: str | None = None
    station_id: str | None = None
    if city_name == "canberra":
        product_id = "IDN60903"
        station_id = "94926"
    elif city_name == "sydney":
        product_id = "IDN60901"
        station_id = "94768"
    elif city_name == "melbourne":
        product_id = "IDV60901"
        station_id = "95936"
    elif city_name == "brisbane":
        product_id = "IDQ60901"
        station_id = "94576"
    elif city_name == "perth":
        product_id = "IDW60901"
        station_id = "94608"
    elif city_name == "adelaide":
        product_id = "IDS60901"
        station_id = "94648"
    elif city_name == "hobart":
        product_id = "IDT60901"
        station_id = "94970"
    elif city_name == "darwin":
        product_id = "IDD60901"
        station_id = "94120"

    valid = (product_id is not None and product_id) and (
        station_id is not None and station_id
    )
    if valid:
        return {
            "product_identifier": product_id,
            "station_identifier": station_id,
        }

    raise RuntimeError(f"No weather station available for '{original_city}'.")


@with_output_schema(_WEATHER_STATION_REPORT_SCHEMA)
def get_weather_station_report(
    product_identifier: Annotated[
        str, Field(min_length=1, description=_PRODUCT_IDENTIFIER_DESCRIPTION)
    ],
    station_identifier: Annotated[
        str, Field(min_length=1, description=_STATION_IDENTIFIER_DESCRIPTION)
    ],
) -> dict[str, object]:
    """
    Retrieve the latest recorded weather observations for identified weather station.

    Returns temperature, apparent temperature, humidity,
    cloud coverage, weather conditions, accumulated
    rainfall and wind conditions.

    Measurements may be unavailable and are represented
    by null. Accumulated rainfall does not establish
    whether it is currently raining.

    This tool provides observations, not forecasts.
    """
    product_identifier = product_identifier.upper()
    station_identifier = station_identifier.upper()
    if not product_identifier:
        raise ValueError("Product identifier must be provided.")
    if not station_identifier:
        raise ValueError("Station identifier must be provided.")

    result = get_mcp_server_tool_result(
        tool_name="get_bom_station_observation",
        params={
            "product_identifier": product_identifier,
            "station_identifier": station_identifier,
        },
    )

    header = result.get("header")
    data = result.get("data")
    if not header or not isinstance(header, dict):
        raise ValueError("Station report could not be obtained.")
    if not data or not isinstance(data, dict):
        raise ValueError("Station report could not be obtained.")

    return {
        "city": header.get("name"),
        "observed_at": _to_utc_datetime(data.get("aifstime_utc")),
        "air_temperature_celsius": data.get("air_temp"),
        "apparent_temperature_celsius": data.get("apparent_t"),
        "relative_humidity_percent": data.get("rel_hum"),
        "cloud_cover": data.get("cloud"),
        "weather_conditions": data.get("weather"),
        "rainfall_since_9am_mm": _to_number(data.get("rain_trace")),
        "wind_direction": data.get("wind_dir"),
        "wind_speed_kmh": data.get("wind_spd_kmh"),
        "wind_gust_kmh": data.get("gust_kmh"),
    }


def _to_utc_datetime(
    value: str | None,
) -> str:
    if value is None:
        return ""
    parsed = datetime.strptime(value, "%Y%m%d%H%M%S")
    return str(parsed.replace(tzinfo=UTC))


def _to_number(
    value: str | None,
) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except ValueError:  # such as value="-"
        return 0.0
