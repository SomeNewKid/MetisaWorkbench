"""Read recommendation tool results from an agent run."""

import json
from collections.abc import Sequence

from metisa_harness.models import LlmMessage


def get_recommendation(messages: Sequence[LlmMessage], tool_name: str) -> str | None:
    """Return the last recommendation produced by the named tool."""
    call_ids = {
        call.id
        for message in messages
        if message.role == "assistant"
        for call in message.tool_calls
        if call.name == tool_name
    }
    for message in reversed(messages):
        if message.role != "tool" or message.tool_call_id not in call_ids:
            continue
        if not message.content:
            continue
        result = json.loads(message.content)
        if isinstance(result, dict):
            recommendation = result.get("recommendation")
            if isinstance(recommendation, str) and recommendation.strip():
                return recommendation
    return None
