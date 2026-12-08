"""Expose the weather agent through the shared A2A server."""

from functools import partial
from os import environ

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

from metisa_sidekick.server import serve

from .agent import answer_weather


def main() -> None:
    """Start the weather sidekick's HTTP server."""
    card = AgentCard(
        name="Weather sidekick",
        description="Answers questions about weather in Australian cities.",
        version="0.1.0",
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="australian-weather",
                name="Australian weather",
                description="Looks up current weather observations.",
                tags=["weather"],
            ),
        ],
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                protocol_version="1.0",
                url="http://metisa-weather_sidekick:8000/a2a",
            ),
        ],
    )

    run_id = environ["METISA_RUN_ID"]
    if not run_id:
        raise RuntimeError("METISA_RUN_ID environment variable is not set.")

    answer_prompt = partial(answer_weather, run_identifier=run_id)
    serve(card, answer_prompt)


if __name__ == "__main__":
    main()
