"""Models for an A2A agent sidekick."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ConversationTurn:
    """A user or assistant text turn passed to a sidekick."""

    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class InputRequired:
    """Signal that input is required."""

    question: str
