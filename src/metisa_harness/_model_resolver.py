"""Resolve a model alias to a model implementaton."""

from __future__ import annotations

from metisa_common.clients.llm_client import open_llm_broker

from ._chat_completions import (
    OpenAiLlmClient,
)
from .models import (
    AgentDefinition,
    LlmClient,
)


async def get_llm(
    agent: AgentDefinition,
) -> LlmClient | None:
    """Get the LLM client for the specified agent."""
    return OpenAiLlmClient(
        model=agent.model,
        client_factory=open_llm_broker,
    )
