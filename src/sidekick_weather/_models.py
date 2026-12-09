"""Models for the Weather sidekick agent."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class WeatherReply(BaseModel):
    """Represent a weather answer or a request for the city."""

    kind: Literal["answer", "input_required"]
    text: str
