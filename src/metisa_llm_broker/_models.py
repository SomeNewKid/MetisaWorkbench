"""Models for the Metisa LLM Broker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CallUsage:
    """Represent the token usage during a single LLM call."""

    exchange_id: str
    model_name: str
    input_tokens: int
    cached_tokens: int | None
    output_tokens: int
    timestamp: datetime
