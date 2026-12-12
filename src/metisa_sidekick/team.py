"""Represent a team of sidekicks."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass, field, replace
from uuid import uuid4

from a2a.client import Client
from a2a.helpers.proto_helpers import (
    get_artifact_text,
    get_message_text,
    new_text_message,
)
from a2a.types import (
    Role,
    SendMessageRequest,
    TaskState,
)
from a2a.types import Task as A2ATask

from .models import (
    AskUser,
    CoordinationPolicy,
    Delegate,
    DelegationFailed,
    DelegationResult,
    Finish,
    InputRequired,
    Sidekick,
    SidekickConnection,
    Task,
    TeamCompleted,
    TeamFailed,
    TeamInputRequired,
    TeamRunResult,
)

_MAX_COORDINATION_STEPS = 10


@dataclass
class _SidekickQuestion:
    task: A2ATask
    question: str


@dataclass
class _TeamRun:
    run_id: str
    task: Task
    connections: dict[str, SidekickConnection]
    history: list[DelegationResult] = field(default_factory=list)
    steps_left: int = _MAX_COORDINATION_STEPS
    pending_task: A2ATask | None = None

    def record(
        self,
        delegation: Delegate,
        outcome: str | DelegationFailed | _SidekickQuestion,
    ) -> None:
        self.pending_task = None
        if isinstance(outcome, _SidekickQuestion):
            self.pending_task = outcome.task
            self.history.append(
                DelegationResult(
                    delegation=delegation,
                    outcome=InputRequired(question=outcome.question),
                )
            )
        else:
            self.history.append(
                DelegationResult(
                    delegation=delegation,
                    outcome=outcome,
                )
            )


@dataclass
class _PausedRun:
    run: _TeamRun
    stack: AsyncExitStack
    request: AskUser


class Team:
    """Coordinate a roster of sidekicks."""

    def __init__(
        self,
        *,
        sidekicks: Sequence[Sidekick],
        policy: CoordinationPolicy,
    ) -> None:
        """Initialize a new instance of the Team class."""
        sidekick_names: list[str] = []
        for sidekick in sidekicks:
            if sidekick.name in sidekick_names:
                raise RuntimeError("Duplicate named sidekicks")
            sidekick_names.append(sidekick.name)

        self._sidekicks = tuple(sidekicks)
        self._policy = policy
        self._paused_runs: dict[str, _PausedRun] = {}

    @property
    def sidekicks(
        self,
    ) -> tuple[Sidekick, ...]:
        """Return the collection of sidekicks."""
        return self._sidekicks

    @property
    def policy(
        self,
    ) -> CoordinationPolicy:
        """Return the coordination policy."""
        return self._policy

    async def run(
        self,
        task: Task,
    ) -> TeamRunResult:
        """Run the team until it finishes, needs input, or reaches its limit."""
        run_id = str(uuid4())

        async with AsyncExitStack() as stack:
            connections: dict[str, SidekickConnection] = {}
            for sidekick in self._sidekicks:
                try:
                    connection = await stack.enter_async_context(
                        sidekick.open_connection(run_id)
                    )
                except Exception as error:
                    return TeamFailed(
                        run_id=run_id,
                        reason=f"COuld not connection to {sidekick.name}: {error}",
                    )
                connections[sidekick.name] = connection

            run = _TeamRun(
                run_id=run_id,
                task=task,
                connections=connections,
            )

            return await self._advance(run, stack)

    async def resume(
        self,
        run_id: str,
        *,
        reply: str,
    ) -> TeamRunResult:
        """Continue a paused run with the user's reply."""
        reply = reply.strip()
        if not reply:
            raise ValueError("A reply is required.")

        paused = self._paused_runs.pop(run_id, None)
        if paused is None:
            return TeamFailed(run_id=run_id, reason="No paused run with that ID.")

        run = paused.run
        async with paused.stack:
            context = (
                f"{run.task.context}\n\n"
                f"Clarification: {paused.request.question}\n"
                f"User reply: {reply}"
            ).strip()

            run.task = replace(run.task, context=context)

            if paused.request.reply_to_sidekick:
                pending_task = run.pending_task
                if pending_task is None:
                    return TeamFailed(
                        run_id=run_id,
                        reason="No Sidekick task is waiting for a reply.",
                    )

                sidekick_name = run.history[-1].delegation.sidekick_name
                delegation = Delegate(sidekick_name=sidekick_name, prompt=reply)
                connection = run.connections[sidekick_name]
                outcome = await _send_delegation(
                    connection.client,
                    delegation,
                    pending_task=pending_task,
                )
                run.record(delegation, outcome)

            return await self._advance(run, paused.stack)

    async def discard(
        self,
        run_id: str,
    ) -> None:
        """Close a paused run after the caller has abandoned."""
        paused = self._paused_runs.pop(run_id, None)
        if paused is not None:
            await paused.stack.aclose()

    async def _advance(
        self,
        run: _TeamRun,
        stack: AsyncExitStack,
    ) -> TeamRunResult:
        members = {
            name: connection.card for name, connection in run.connections.items()
        }

        while run.steps_left:
            run.steps_left -= 1
            decision = await self._policy.decide(
                run.task,
                members=members,
                history=tuple(run.history),
            )

            if isinstance(decision, Finish):
                return TeamCompleted(run_id=run.run_id, answer=decision.answer)

            if isinstance(decision, AskUser):
                if decision.reply_to_sidekick and run.pending_task is None:
                    return TeamFailed(
                        run_id=run.run_id,
                        reason="The latest delegation is not waiting for input.",
                    )

                self._paused_runs[run.run_id] = _PausedRun(
                    run=run,
                    stack=stack.pop_all(),
                    request=decision,
                )
                return TeamInputRequired(run_id=run.run_id, question=decision.question)

            connection = run.connections.get(decision.sidekick_name)
            if connection is None:
                return TeamFailed(
                    run_id=run.run_id,
                    reason=f"Unknown sidekick: {decision.sidekick_name}",
                )

            outcome = await _send_delegation(connection.client, decision)
            run.record(decision, outcome)

        return TeamFailed(
            run_id=run.run_id,
            reason=(
                "Coordination reached its limit of "
                f"{_MAX_COORDINATION_STEPS} decisions."
            ),
        )


async def _send_delegation(
    client: Client,
    delegation: Delegate,
    *,
    pending_task: A2ATask | None = None,
) -> str | DelegationFailed | _SidekickQuestion:
    """Send a new request or continue a pending Sidekick task."""
    message = new_text_message(
        delegation.prompt,
        role=Role.ROLE_USER,
        task_id=pending_task.id if pending_task is not None else None,
        context_id=pending_task.context_id if pending_task is not None else None,
    )
    request = SendMessageRequest(message=message)

    try:
        responses = [response async for response in client.send_message(request)]
    except Exception as error:
        return DelegationFailed(reason=f"{type(error).__name__}: {error}")

    if len(responses) != 1:
        return DelegationFailed(
            reason=f"Expected one non-streaming reply, got {len(responses)}."
        )

    response = responses[0]
    if pending_task is not None:
        if not response.HasField("task") or (
            response.task.id,
            response.task.context_id,
        ) != (pending_task.id, pending_task.context_id):
            return DelegationFailed(
                reason="The reply did not continue the pending Sidekick task."
            )

    if response.HasField("message"):
        answer = get_message_text(response.message)
    elif response.HasField("task"):
        task = response.task
        if task.status.state == TaskState.TASK_STATE_INPUT_REQUIRED:
            question = get_message_text(task.status.message)
            if not question.strip():
                return DelegationFailed(
                    reason="Sidekick asked for input without a question."
                )
            return _SidekickQuestion(task=task, question=question)

        if task.status.state != TaskState.TASK_STATE_COMPLETED:
            return DelegationFailed(
                reason=f"Unexpected task state: {task.status.state}."
            )

        answer = "\n".join(get_artifact_text(artifact) for artifact in task.artifacts)
    else:
        return DelegationFailed(
            reason="Sidekick returned neither a message nor a task."
        )

    if not answer.strip():
        return DelegationFailed(reason="Sidekick returned an empty answer.")

    return answer
