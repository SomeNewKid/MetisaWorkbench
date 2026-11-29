"""Shared fixtures for the Metisa Harness test modules."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from metisa_harness.models import (
    AgentDefinition,
)

from ._harness_helpers import (
    _completion,
)


@pytest.fixture
def agent() -> AgentDefinition:
    """Provide a valid agent definition for execution tests."""
    return AgentDefinition(
        name="Assistant",
        description="Test agent",
        model="test-model",
        instructions="Answer briefly.",
    )


@pytest.fixture(autouse=True)
def http_client_factory() -> Iterator[MagicMock]:
    """Prevent real HTTP clients from being opened and expose their configuration."""
    with patch("metisa_harness._chat_completions.httpx2.AsyncClient") as factory:
        yield factory


@pytest.fixture
def broker_endpoint() -> Iterator[tuple[MagicMock, AsyncMock]]:
    """Mock the broker factory where the model resolver looks it up."""
    client = AsyncMock()
    client.chat.completions.create.return_value = _completion("Broker answer.")
    with patch("metisa_harness._model_resolver.open_llm_broker") as factory:
        factory.return_value.__aenter__.return_value = client
        yield factory, client


@pytest.fixture
def custom_openai_endpoint() -> Iterator[tuple[MagicMock, AsyncMock]]:
    """Mock SDK construction for a directly configured endpoint."""
    client = AsyncMock()
    client.chat.completions.create.return_value = _completion("Custom endpoint answer.")
    with patch("metisa_harness._chat_completions.AsyncOpenAI") as factory:
        factory.return_value.__aenter__.return_value = client
        yield factory, client
