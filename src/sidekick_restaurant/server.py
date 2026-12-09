"""Expose the Restaurant sidekick through the shared A2A server."""

from os import environ

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill

from metisa_harness.models import LlmMessage
from metisa_sidekick.models import ConversationTurn, InputRequired
from metisa_sidekick.server import serve

from ._agent import answer_restaurant


def main() -> None:
    """Start the Restaurant sidekick's HTTP server."""
    run_id = environ.get("METISA_RUN_ID")
    if not run_id:
        raise RuntimeError("METISA_RUN_ID environment variable is not set.")

    card = AgentCard(
        name="Restaurant sidekick",
        description="Recommends a fictional restaurant in an Australian capital city.",
        version="0.1.0",
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="restaurant-recommendation",
                name="Restaurant recommendation",
                description="Suggests one fictional restaurant by city and cuisine.",
                tags=["restaurants", "cuisine"],
            ),
        ],
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                protocol_version="1.0",
                url="http://metisa-restaurant_sidekick:8000/a2a",
            ),
        ],
    )

    async def answer_prompt(
        prompt: str,
        previous_turns: list[ConversationTurn],
    ) -> str | InputRequired:
        conversation_history = [
            LlmMessage(role=turn.role, content=turn.text) for turn in previous_turns
        ]
        reply = await answer_restaurant(
            prompt=prompt,
            conversation_history=conversation_history,
            run_identifier=run_id,
        )

        if reply.kind == "input_required":
            return InputRequired(question=reply.text)

        return reply.text

    serve(card, answer_prompt)


if __name__ == "__main__":
    main()
