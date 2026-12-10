"""Models for the Restaurant sidekick agent."""

from typing import Literal

from pydantic import BaseModel


class RestaurantReply(BaseModel):
    """Represent a restaurant recommendation or a request for the city or cuisine."""

    kind: Literal["answer", "input_required"]
    text: str
