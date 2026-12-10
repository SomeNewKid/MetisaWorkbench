"""Models for the Clothing sidekick agent."""

from typing import Literal

from pydantic import BaseModel


class ClothingReply(BaseModel):
    """Represent a clothing recommendation or a request for the person's gender."""

    kind: Literal["answer", "input_required"]
    text: str
