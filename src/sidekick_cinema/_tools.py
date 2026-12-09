"""Provide recommendation tools for the Cinema sidekick."""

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

_GENRE_DESCRIPTION = (
    "The movie's genre. "
    "Expected value is one of the following: "
    "'comedy', 'drama', 'thriller', 'horror'."
)


@with_output_schema(_RECOMMENDATION_SCHEMA)
def recommend_movie(
    city_name: Annotated[str, Field(min_length=1, description=_CITY_NAME_DESCRIPTION)],
    genre: Annotated[str, Field(min_length=1, description=_GENRE_DESCRIPTION)],
) -> dict[str, object]:
    """Find a movie in the specified genre and playing in the specified city."""
    recommendation = (
        f'"{genre.title()} in {city_name}" is playing at {city_name} Central Cinema.'
    )
    return {"recommendation": recommendation}
