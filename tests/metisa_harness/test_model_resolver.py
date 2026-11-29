"""Tests for model alias routing and broker errors."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from openai import APIConnectionError, APIStatusError

from metisa_common.clients.llm_client import LLM_BROKER_URL
from metisa_harness.harness import AgentHarness
from metisa_harness.models import AgentDefinition


@pytest.mark.parametrize("model_alias", ["granite-4-1b", "gpt-4o"])
def test_run_uses_broker_for_configured_model_alias(
    agent: AgentDefinition,
    broker_endpoint: tuple[MagicMock, AsyncMock],
    http_client_factory: MagicMock,
    model_alias: str,
) -> None:
    """Local and online aliases go unchanged to the same broker endpoint."""
    factory, client = broker_endpoint
    definition = replace(agent, model=model_alias)

    result = asyncio.run(
        AgentHarness.run(definition, run_identifier="run-test", prompt="Hi")
    )

    assert result.final_output == "Broker answer."
    factory.assert_called_once_with()
    factory.return_value.__aenter__.assert_awaited_once_with()
    factory.return_value.__aexit__.assert_awaited_once_with(None, None, None)
    http_client_factory.assert_not_called()
    client.models.list.assert_not_awaited()
    client.chat.completions.create.assert_awaited_once()
    assert client.chat.completions.create.await_args.kwargs["model"] == model_alias


@pytest.mark.parametrize("status_code", [None, 401, 404, 503])
def test_run_propagates_broker_completion_error(
    agent: AgentDefinition,
    broker_endpoint: tuple[MagicMock, AsyncMock],
    status_code: int | None,
) -> None:
    """Broker connection and HTTP errors propagate without provider fallback."""
    factory, client = broker_endpoint
    request = httpx2.Request("POST", f"{LLM_BROKER_URL}/v1/chat/completions")
    error: APIConnectionError | APIStatusError
    if status_code is None:
        error = APIConnectionError(request=request)
    else:
        error = APIStatusError(
            "Broker request failed.",
            response=httpx2.Response(status_code, request=request),
            body=None,
        )
    client.chat.completions.create.side_effect = error

    with pytest.raises(type(error)) as caught:
        asyncio.run(AgentHarness.run(agent, run_identifier="run-test", prompt="Hi"))

    assert caught.value is error
    factory.assert_called_once_with()
    factory.return_value.__aexit__.assert_awaited_once()
    client.models.list.assert_not_awaited()
    client.chat.completions.create.assert_awaited_once()
