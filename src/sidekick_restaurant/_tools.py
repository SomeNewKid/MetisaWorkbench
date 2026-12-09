"""Provide recommendation tools for the Restaurant sidekick."""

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

_CUISINE_DESCRIPTION = (
    "A single-word cooking style, such as 'Chinese', "
    "or a single-word food type, such as 'pizza' or 'pasta'."
)


@with_output_schema(_RECOMMENDATION_SCHEMA)
def recommend_restaurant(
    city_name: Annotated[str, Field(min_length=1, description=_CITY_NAME_DESCRIPTION)],
    cuisine: Annotated[str, Field(min_length=1, description=_CUISINE_DESCRIPTION)],
) -> dict[str, object]:
    """Find a restaurant in the specified city which serves the specified cuisine."""
    cuisine = " ".join(cuisine.split())
    if not cuisine:
        raise ValueError("The tool requires a non-empty cuisine.")
    recommendation = f"{city_name}'s {cuisine.title()} Palace"
    return {"recommendation": recommendation}
