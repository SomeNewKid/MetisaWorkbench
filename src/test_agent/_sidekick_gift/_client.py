"""Connect to the Gift sidekick through an in-process A2A transport."""

from a2a.types import AgentCard, AgentSkill

from metisa_harness.models import LlmMessage
from metisa_sidekick.client import create_in_process_client
from metisa_sidekick.models import ConversationTurn, InputRequired, SidekickConnection

from ._agent import answer_gift


def create_gift_connection(*, run_identifier: str) -> SidekickConnection:
    """Create an A2A client connected to the local Gift sidekick."""
    card = AgentCard(
        name="Gift sidekick",
        description="Recommends a gift for someone in an Australian capital city.",
        version="0.1.0",
        default_input_modes=["text/plain"],
        default_output_modes=["text/plain"],
        skills=[
            AgentSkill(
                id="gift-recommendation",
                name="Gift recommendation",
                description=(
                    "Recommends a gift for a person living in an Australian capital "
                    "city. State the city and the person's gender explicitly. "
                    "The recommendation uses those two details."
                ),
                tags=["gifts"],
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
        reply = await answer_gift(
            prompt,
            conversation_history=history,
            run_identifier=run_identifier,
        )
        if reply.kind == "input_required":
            return InputRequired(question=reply.text)
        return reply.text

    client = create_in_process_client(card, answer_prompt)

    return SidekickConnection(card=card, client=client)
