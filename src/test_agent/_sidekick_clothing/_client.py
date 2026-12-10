"""Connect to the Clothing sidekick through an in-process A2A transport."""

from a2a.client import Client
from a2a.types import AgentCard, AgentSkill

from metisa_harness.models import LlmMessage
from metisa_sidekick.client import create_in_process_client
from metisa_sidekick.models import ConversationTurn, InputRequired

from ._agent import answer_clothing


def create_clothing_client(*, run_identifier: str) -> Client:
    """Create an A2A client connected to a local Clothing sidekick."""
    card = AgentCard(
        name="Clothing sidekick",
        description="Recommends a clothing for someone in an Australian capital city.",
        version="0.1.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="clothing-recommendation",
                name="Clothing recommendation",
                description="Suggests a clothing based on city and recipient.",
                tags=["clothings"],
            ),
        ],
    )

    async def answer_prompt(
        prompt: str,
        previous_turns: list[ConversationTurn],
    ) -> str | InputRequired:
        history = [
            LlmMessage(role=turn.role, content=turn.text) for turn in previous_turns
        ]
        reply = await answer_clothing(
            prompt,
            conversation_history=history,
            run_identifier=run_identifier,
        )
        if reply.kind == "input_required":
            return InputRequired(question=reply.text)
        return reply.text

    return create_in_process_client(card, answer_prompt)
