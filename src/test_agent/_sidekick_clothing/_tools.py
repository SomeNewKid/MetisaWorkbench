"""Provide recommendation tools for the Clothing sidekick."""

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
def recommend_clothing(
    city_name: Annotated[str, Field(min_length=1, description=_CITY_NAME_DESCRIPTION)],
    gender: Annotated[str, Field(min_length=1, description=_GENDER_DESCRIPTION)],
) -> dict[str, object]:
    """Recommend clothing for a person of specified gender living in specified city."""
    if gender.lower() == "female":
        recommendation = f"Dress from {city_name}'s Dressmaker"
    elif gender.lower() == "male":
        recommendation = f"Suit from {city_name}'s Couturier"
    else:
        recommendation = f"Jeans to {city_name}'s store"
    return {"recommendation": recommendation}
