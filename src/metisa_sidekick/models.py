"""Models for an A2A agent sidekick."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Literal, Protocol, TypeAlias

from a2a.client import Client
from a2a.types import AgentCard


@dataclass(frozen=True)
class ConversationTurn:
    """A user or assistant text turn passed to a sidekick."""

    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class InputRequired:
    """Signal that input is required."""

    question: str


@dataclass(frozen=True, kw_only=True)
class Task:
    """Describe the output a caller wants the team to achieve."""

    goal: str
    context: str = ""
    constraints: tuple[str, ...] = ()
    success_criteria: tuple[str, ...] = ()


@dataclass(frozen=True)
class TeamCompleted:
    """Represent the final answer from the team."""

    run_id: str
    answer: str


@dataclass(frozen=True)
class TeamInputRequired:
    """Represent the question which the team needs answered."""

    run_id: str
    question: str


@dataclass(frozen=True)
class TeamFailed:
    """Represent the failure of the team to complete the task."""

    run_id: str
    reason: str


TeamRunResult: TypeAlias = TeamCompleted | TeamFailed | TeamInputRequired


@dataclass(frozen=True, kw_only=True)
class SidekickConnection:
    """Hold the Agent Card and client for an open A2A connection."""

    card: AgentCard
    client: Client


@dataclass(frozen=True, kw_only=True)
class Sidekick:
    """Describe a named team member and how to open its A2A connection."""

    name: str
    open_connection: Callable[[str], AbstractAsyncContextManager[SidekickConnection]]


@dataclass(frozen=True, kw_only=True)
class Delegate:
    """Delegation of work to a sidekick."""

    sidekick_name: str
    prompt: str


@dataclass(frozen=True, kw_only=True)
class AskUser:
    """Prompt the user for an answer."""

    question: str
    reply_to_sidekick: bool = False


@dataclass(frozen=True, kw_only=True)
class Finish:
    """End the team run with a final answer."""

    answer: str


CoordinationDecision: TypeAlias = Delegate | AskUser | Finish


@dataclass(frozen=True, kw_only=True)
class DelegationFailed:
    """Represent a failed delegation."""

    reason: str


@dataclass(frozen=True, kw_only=True)
class DelegationResult:
    """Record a delegation and its answer, clarification request, or failure."""

    delegation: Delegate
    outcome: str | InputRequired | DelegationFailed


class CoordinationPolicy(Protocol):
    """Policy by which a decision is made."""

    async def decide(
        self,
        task: Task,
        *,
        members: Mapping[str, AgentCard],
        history: Sequence[DelegationResult],
    ) -> CoordinationDecision:
        """Choose the next action using the available members and prior outcomes."""
        ...
