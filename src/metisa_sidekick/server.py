"""Serve a text-based sidekick over A2A."""

import uvicorn
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.types import (
    AgentCard,
)
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from .execution import AnswerPrompt, create_request_handler


def serve(
    agent_card: AgentCard,
    answer_prompt: AnswerPrompt,
) -> None:
    """Serve the agent's card, JSON-RPC endpoint, and health check."""
    handler = create_request_handler(agent_card, answer_prompt)
    app = Starlette(
        routes=[
            Route("/health", _health, methods=["GET"]),
            *create_agent_card_routes(agent_card=agent_card),
            *create_jsonrpc_routes(request_handler=handler, rpc_url="/a2a"),
        ],
    )
    uvicorn.run(app, host="0.0.0.0", port=8000)


async def _health(_request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")
