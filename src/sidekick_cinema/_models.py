"""Models for the Cinema sidekick agent."""

from typing import Literal

from pydantic import BaseModel


class CinemaReply(BaseModel):
    """Represent a movie recommendation or a request for the city or genre."""

    kind: Literal["answer", "input_required"]
    text: str
