"""Serve a text-based sidekick over A2A."""

from collections.abc import Awaitable, Callable
from uuid import uuid4

import uvicorn
from a2a.server.agent_execution.agent_executor import AgentExecutor
from a2a.server.agent_execution.context import RequestContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from a2a.types import (
    AgentCard,
    InvalidParamsError,
    Message,
    Part,
    Role,
    TaskNotCancelableError,
)
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

AnswerPrompt = Callable[[str], Awaitable[str]]


class _TextExecutor(AgentExecutor):
    def __init__(self, answer_prompt: AnswerPrompt) -> None:
        self._answer_prompt = answer_prompt

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        prompt = context.get_user_input()
        if not prompt.strip():
            raise InvalidParamsError(message="A text prompt is required.")

        answer = await self._answer_prompt(prompt)
        reply = Message(
            message_id=str(uuid4()),
            context_id=context.context_id or "",
            role=Role.ROLE_AGENT,
            parts=[Part(text=answer)],
        )
        await event_queue.enqueue_event(reply)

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
