"""The weather sidekick agent."""

from __future__ import annotations

from collections.abc import Sequence
from textwrap import dedent

from metisa_harness import (
    AgentDefinition,
    AgentHarness,
)
from metisa_harness.models import (
    LlmMessage,
)

from ._models import (
    WeatherReply,
)
from ._tools import (
    get_weather_station_details,
    get_weather_station_report,
)

_AGENT_MODEL = "gpt-4o"


async def answer_weather(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> WeatherReply:
    """Answer the user's prompt concerning the weather."""
    if not run_identifier:
        raise ValueError("Run identifier must be provided.")

    instructions = dedent("""
    Answer the user's question as simply as possible.

    Provide the answer as plain text, and not as Markdown or JSON.

    First use the get_weather_station_details tool, providing the name of the
    Australian city for which the user has asked a question.  This tool will
    return the product identifier and station identifier which you need for
    the get_weather_station_report.

    Then use the get_weather_station_report tool, providing the product identifier 
    and station identifier.  This tool will return observations abotu the current
    weather in the Australian city.

    Use the report from the get_weather_station_report tool to answer the user's
    question.

    If you cannot determine the Australian city for which the user has asked a question,
    return a result whose kind is input_required and whose text asks for the name of
    an Australian city.

    If the user's prompt only provides the name of a city, interpret the reply in light
    of the preceding whether question.

    If the user has not asked a question about the weather, explain that you can only
    answer questions about the weather.
    """)
    agent = AgentDefinition(
        name="weather_sidekick",
        description="Answers a user's question about the weather in an Australian city",
        model=_AGENT_MODEL,
        instructions=instructions,
        tools=[
            get_weather_station_details,
            get_weather_station_report,
        ],
        output_type=WeatherReply,
    )

    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        run_identifier=run_identifier,
        conversation_history=conversation_history,
        max_turns=5,
    )

    reply = result.final_output
    if not isinstance(reply, WeatherReply):
        raise RuntimeError("Expected a WeatherReply.")

    return reply
