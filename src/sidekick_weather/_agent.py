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

# _INSTRUCTIONS = dedent("""
#     Answer the user's question as simply as possible.

#     First use the get_weather_station_details tool, providing the name of the
#     Australian city for which the user has asked a question.  This tool will
#     return the product identifier and station identifier which you need for
#     the get_weather_station_report.

#     Then use the get_weather_station_report tool, providing the product identifier
#     and station identifier.  This tool will return observations abotu the current
#     weather in the Australian city.

#     Use the report from the get_weather_station_report tool to answer the user's
#     question.

#     If you cannot determine the Australian city for which the user has
#     asked a question, return a result whose kind is input_required and
#     whose text asks for the name of an Australian city.

#     If the user's prompt only provides the name of a city, interpret the reply
#     in light of the preceding whether question.

#     If the user has not asked a question about the weather, explain that you can only
#     answer questions about the weather.
#     """)

_INSTRUCTIONS = dedent("""
    Answer questions about current weather observations for supported
    Australian cities. Use the full conversation to identify the city
    and the original weather question. A short reply such as "Perth"
    can supply the city for the earlier question.

    If the city is missing or unclear, return kind="input_required"
    with one question asking for a supported Australian city.

    Once the city is known, first call get_weather_station_details
    with city_name. After it returns, call get_weather_station_report
    with the product_identifier and station_identifier it supplied.
    Send only the relevant tool call on each of those turns.

    After the report tool succeeds, return kind="answer" and put a
    concise, plain-text answer in text. Use the report to answer what
    the user asked. Do not invent unavailable observations or infer
    that it is currently raining from accumulated rainfall.

    For unrelated requests, briefly explain in text that you can
    answer questions about current weather observations and use
    kind="answer". Do not provide weather claims without a report.

    Keep reasoning private. Omit preambles and progress updates from
    all user-facing replies.
    """)


async def answer_weather(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> WeatherReply:
    """Answer the user's prompt concerning the weather."""
    if not run_identifier:
        raise ValueError("Run identifier must be provided.")
    agent = AgentDefinition(
        name="weather_sidekick",
        description=(
            "Answers a user's question about the weather in an Australian capital "
            "city. State the city explicitly. "
            "The weather observation requires that detail."
        ),
        model=_AGENT_MODEL,
        instructions=_INSTRUCTIONS,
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
