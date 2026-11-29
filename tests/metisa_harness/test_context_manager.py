"""Tests for building the model context from the conversation history."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from mcp.types import Tool

from metisa_harness._context_manager import FullHistoryContextBuilder
from metisa_harness.models import AgentDefinition, LlmMessage, RegisteredTool, ToolCall


@pytest.fixture
def skill_tool_registry() -> dict[str, RegisteredTool]:
    """Provide ordinary and skill tools without invoking their handlers."""
    tool_names = (
        "get_motor_temperature",
        "load_skill",
        "get_skill_document",
        "execute_skill_script",
    )
    return {
        name: RegisteredTool(tool=Tool(name=name, input_schema={}), invoke=AsyncMock())
        for name in tool_names
    }


def test_build_preserves_instructions_and_history_before_loading_a_skill(
    agent: AgentDefinition,
    skill_tool_registry: dict[str, RegisteredTool],
) -> None:
    """The initial context exposes ordinary tools and the skill loader."""
    messages = [LlmMessage(role="user", content="Is my robot ready for storage?")]

    context = FullHistoryContextBuilder().build(
        agent=agent, tool_registry=skill_tool_registry, messages=messages
    )

    assert context.instructions == agent.instructions
    assert context.messages == messages
    assert context.tools == [
        skill_tool_registry["get_motor_temperature"].tool,
        skill_tool_registry["load_skill"].tool,
    ]


@pytest.mark.parametrize(
    ("result_call_id", "expected_tool_names"),
    [
        pytest.param(
            None,
            ["get_motor_temperature", "load_skill"],
            id="pending-load",
        ),
        pytest.param(
            "other-call",
            ["get_motor_temperature", "load_skill"],
            id="unrelated-result",
        ),
        pytest.param(
            "load-call",
            [
                "get_motor_temperature",
                "load_skill",
                "get_skill_document",
                "execute_skill_script",
            ],
            id="completed-load",
        ),
    ],
)
def test_build_exposes_follow_up_tools_after_a_matching_load_result(
    agent: AgentDefinition,
    skill_tool_registry: dict[str, RegisteredTool],
    result_call_id: str | None,
    expected_tool_names: list[str],
) -> None:
    """Only a result for the skill loader unlocks the follow-up tools."""
    messages = [
        LlmMessage(role="user", content="Is my robot ready for storage?"),
        LlmMessage(
            role="assistant",
            content=None,
            tool_calls=[
                ToolCall(
                    id="load-call",
                    name="load_skill",
                    arguments='{"skill_name": "robot-storage-inspection"}',
                ),
                ToolCall(
                    id="other-call",
                    name="get_motor_temperature",
                    arguments='{"robot_name": "Alice"}',
                ),
            ],
        ),
    ]
    if result_call_id is not None:
        content = (
            '{"content": "Read references/checklist.md."}'
            if result_call_id == "load-call"
            else '{"temperature": 25}'
        )
        messages.append(
            LlmMessage(role="tool", content=content, tool_call_id=result_call_id)
        )

    context = FullHistoryContextBuilder().build(
        agent=agent, tool_registry=skill_tool_registry, messages=messages
    )

    expected_tools = [skill_tool_registry[name].tool for name in expected_tool_names]
    assert context.tools == expected_tools
