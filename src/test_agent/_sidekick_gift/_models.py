"""Models for the Gift sidekick agent."""

from typing import Literal

from pydantic import BaseModel


class GiftReply(BaseModel):
    """Represent a gift recommendation or a request for the recipient's gender."""

    kind: Literal["answer", "input_required"]
    text: str
