"""Serve a text-based sidekick over A2A."""

from collections.abc import Awaitable, Callable
from uuid import uuid4

import uvicorn
from a2a.helpers.proto_helpers import get_message_text
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.types import (
    AgentCard,
    InvalidParamsError,
    Message,
    Part,
    Role,
    Task,
    TaskNotCancelableError,
    TaskState,
    TaskStatus,
)
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from .models import ConversationTurn, InputRequired

AnswerPrompt = Callable[[str, list[ConversationTurn]], Awaitable[str | InputRequired]]


class _TextExecutor(AgentExecutor):
    def __init__(
        self, 
        answer_prompt: AnswerPrompt,
    ) -> None:
        self._answer_prompt = answer_prompt

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        """Handle one incoming A2A message."""
        current_message = context.message
        prompt = context.get_user_input()

        if current_message is None or not prompt.strip():
            raise InvalidParamsError(message="A text prompt is required.")

        # On a follow-up, the SDK supplies the saved task.
        # The helper reads the earlier messages and agent 
        # clarifications in order, leaving out this message
        # because we pass it separately as the prompt.
        task = context.current_task
        previous_turns = _get_previous_turns(task, current_message.message_id)

        # The sidekick collback returns either final answer text
        # or an InputRequired object with the clarification question.
        answer = await self._answer_prompt(prompt, previous_turns)

        # A new request that already has a final answer can 
        # return a plain A2A message.
        # Return here so that the SDK receives only that reply.
        if task is None and isinstance(answer, str):
            reply = Message(
                message_id=str(uuid4()),
                context_id=context.context_id or "",
                role=Role.ROLE_AGENT,
                parts=[Part(text=answer)],
            )
            await event_queue.enqueue_event(reply)
            return

        # From here, all events belong to a task.
        # TaskUpdater attaches the IDs so the SDK can apply
        # each event to the right task.
        task_id = context.task_id
        context_id = context.context_id
        if not task_id or not context_id:
            raise RuntimeError("A2A task identifiers are missing.")

        updater = TaskUpdater(event_queue, task_id, context_id)

        # If this is the first clarification, publish a task
        # before sending status updates.
        # Save the original user message so a later reply
        # such as "Perth" can be understood in context.
        if task is None:
            await event_queue.enqueue_event(
                Task(
                    id=task_id,
                    context_id=context_id,
                    status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED),
                    history=[current_message],
                )
            )

        # Move the new or resumed task to WORKING
        # before publishing its outcome.
        await updater.start_work()

        # Put the clarification in the task's status message and return.
        # The caller can resume the task by sending a new message
        # with the same task ID and context ID.
        if isinstance(answer, InputRequired):
            question = updater.new_agent_message(
                parts=[Part(text=answer.question)],
            )
            await updater.requires_input(question)
            return

        # The agent has resolved the existing task.
        # Attach the answer as an artifact before
        # marking the task COMPLETED.
        await updater.add_artifact(parts=[Part(text=answer)], name="answer")
        await updater.complete()

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        raise TaskNotCancelableError()


def serve(
    card: AgentCard,
    answer_prompt: AnswerPrompt,
) -> None:
    """Serve the agent's card, JSON-RPC endpoint, and health check."""
    handler = DefaultRequestHandler(
        agent_executor=_TextExecutor(answer_prompt),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    app = Starlette(
        routes=[
            Route("/health", _health, methods=["GET"]),
            *create_agent_card_routes(agent_card=card),
            *create_jsonrpc_routes(request_handler=handler, rpc_url="/a2a"),
        ],
    )
    uvicorn.run(app, host="0.0.0.0", port=8000)


async def _health(_request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


def _get_previous_turns(
    task: Task | None,
    current_message_id: str,
) -> list[ConversationTurn]:
    """Collection the earlier text turns for the sidekick callback."""
    if task is None:
        return []

    # The task history holds the earlier turns in order.
    # Work on a copy so adding a pending clarification
    # leaves the saved task untouched.
    messages = list(task.history)

    # While the task is waiting for input, the latest clarification
    # can still be in the status message.  
    # The SDK moves it into history as processes the follow-up. 
    # Add it only if its ID is absent. 
    if task.status.HasField("message"):
        status_message = task.status.message
        if all(message.message_id != status_message.message_id 
               for message in messages):
            messages.append(status_message)

    previous_turns: list[ConversationTurn] = []
    for message in messages:
        # execute() passes the current message separately as the prompt.
        # Skip it here in case the SDK has already added it to history.
        if message.message_id == current_message_id:
            continue

        text = get_message_text(message)
        if not text.strip():
            continue

        # Preserve who said what so a short reply like "Perth"
        # can be understood in light of the asssistant's
        # previous question.
        if message.role == Role.ROLE_USER:
            previous_turns.append(ConversationTurn(role="user", text=text))
        elif message.role == Role.ROLE_AGENT:
            previous_turns.append(ConversationTurn(role="assistant", text=text))

    return previous_turns
