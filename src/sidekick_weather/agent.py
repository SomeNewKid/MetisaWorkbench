"""The weather sidekick agent."""

from __future__ import annotations

from textwrap import dedent

from metisa_harness import (
    AgentDefinition,
    AgentHarness,
)

from ._tools import (
    get_weather_station_details,
    get_weather_station_report,
)

_AGENT_MODEL = "gpt-4o"


async def answer_weather(
    prompt: str,
    run_identifier: str,
) -> str:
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
    explain that the user must state the Australian city.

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
    )

    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        run_identifier=run_identifier,
        max_turns=5,
    )

    answer = result.final_output
    if not answer:
        raise RuntimeError("No answer provided.")
    if not isinstance(answer, str):
        raise RuntimeError("The answer was not a string.")

    return answer.strip()
