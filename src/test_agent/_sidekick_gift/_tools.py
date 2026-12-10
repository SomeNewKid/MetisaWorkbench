"""Provide recommendation tools for the Gift sidekick."""

from typing import Annotated

from pydantic import Field

from metisa_common.mcp_helper import with_output_schema

_RECOMMENDATION_SCHEMA = {
    "type": "object",
    "properties": {"recommendation": {"type": "string"}},
    "required": ["recommendation"],
    "additionalProperties": False,
}

_CITY_NAME_DESCRIPTION = (
    "The specific city's name, resolved from the request or conversation. "
    "Expected value is one of the following: "
    "'Canberra', 'Sydney', 'Melbourne', 'Brisbane', "
    "'Perth', 'Adelaide', 'Hobart', 'Darwin'."
)

_GENDER_DESCRIPTION = (
    "The recipient's gnder. Expected value is one of the following: 'male', 'female'."
)


@with_output_schema(_RECOMMENDATION_SCHEMA)
def recommend_gift(
    city_name: Annotated[str, Field(min_length=1, description=_CITY_NAME_DESCRIPTION)],
    gender: Annotated[str, Field(min_length=1, description=_GENDER_DESCRIPTION)],
) -> dict[str, object]:
    """Recommend a gift for a person of specified gender living in a specified city."""
    if gender.lower() == "female":
        recommendation = f"Gift card to {city_name}'s Gallery"
    elif gender.lower() == "male":
        recommendation = f"Gift card to {city_name}'s Speedway"
    else:
        recommendation = f"Gift card to {city_name}'s Unknown"
    return {"recommendation": recommendation}
