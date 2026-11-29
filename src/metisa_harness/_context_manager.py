"""Manages the building of model contexts."""

from __future__ import annotations

from mcp import Tool

from ._tools import (
    EXECUTE_SKILL_SCRIPT_TOOL_NAME,
    GET_SKILL_DOCUMENT_TOOL_NAME,
    LOAD_SKILL_TOOL_NAME,
)
from .models import (
    AgentDefinition,
    ContextBuilder,
    LlmMessage,
    ModelContext,
    RegisteredTool,
)


class FullHistoryContextBuilder(ContextBuilder):
    """Use the full history to build the model context."""

    def build(
        self,
        *,
        agent: AgentDefinition,
        tool_registry: dict[str, RegisteredTool],
        messages: list[LlmMessage],
    ) -> ModelContext:
        """Build the context for presentation to the model."""
        tools = [
            registered.tool
            for registered in tool_registry.values()
            if _tool_permitted_to_be_used(registered.tool, messages)
        ]
        return ModelContext(
            instructions=agent.instructions,
            messages=messages,
            tools=tools,
        )


def _tool_permitted_to_be_used(
    tool: Tool,
    messages: list[LlmMessage],
) -> bool:
    tool_name = tool.name
    gated_skill_tool_names = (
        EXECUTE_SKILL_SCRIPT_TOOL_NAME,
        GET_SKILL_DOCUMENT_TOOL_NAME,
    )
    if tool_name not in gated_skill_tool_names:
        return True

    return _tool_call_was_completed(LOAD_SKILL_TOOL_NAME, messages)


def _tool_call_was_completed(
    tool_name: str,
    messages: list[LlmMessage],
) -> bool:
    tool_call_id_for_tool_name = None
    for message in messages:
        if message.role != "assistant":
            continue
        for tool_call in message.tool_calls:
            if tool_call.name == tool_name:
                tool_call_id_for_tool_name = tool_call.id
                break

    if tool_call_id_for_tool_name is None:
        return False

    for message in messages:
        if message.role != "tool":
            continue
        if message.tool_call_id == tool_call_id_for_tool_name:
            return True

    return False
