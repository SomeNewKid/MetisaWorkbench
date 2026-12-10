"""Generate a synthetic clothing recommendation through the agent harness."""

from collections.abc import Sequence
from textwrap import dedent

from metisa_harness import AgentDefinition, AgentHarness
from metisa_harness.models import LlmMessage

from ._helper import get_recommendation
from ._models import ClothingReply
from ._tools import recommend_clothing

_INSTRUCTIONS = dedent("""
    Answer the user's question as simply as possible.

    Use the full conversation to determine the Australian capital city and
    person's gender. Carry forward values from earlier user messages unless the
    user changes them.

    If the city is missing, return kind="input_required" with one question
    asking for the city. If the city is known and the person's gender is missing,
    return kind="input_required" with one question asking for the gender.

    Once both values are known, your next action must be a call to recommend_clothing 
    with the city and gender. For example, if the user first asks for
    clothing for a female and later replies "Adelaide", call recommend_clothing
    with city="Adelaide" and gender="female". Send only the tool call on
    that turn.

    Return kind="answer" only after recommend_clothing succeeds and returns a
    recommendation. Copy the tool's recommendation field verbatim into text.

    Keep reasoning private. Do not include reasoning, a preamble, or a
    progress update such as "Finding clothing..." in any user-facing reply.
    The text field contains only the clarification question or the
    successful tool recommendation.
    """)


async def answer_clothing(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> ClothingReply:
    """Return the tool's recommendation or ask for one missing value."""
    agent = AgentDefinition(
        name="clothing_sidekick",
        description=(
            "Recommends clothing for someone living in an Australian capital city."
        ),
        model="gpt-4o",
        instructions=_INSTRUCTIONS,
        tools=[recommend_clothing],
        output_type=ClothingReply,
    )
    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        conversation_history=conversation_history,
        run_identifier=run_identifier,
        max_turns=5,
    )
    reply = result.final_output
    if not isinstance(reply, ClothingReply):
        raise RuntimeError("Expected a ClothingReply.")

    recommendation = get_recommendation(result.messages, recommend_clothing.__name__)
    if recommendation is not None:
        return ClothingReply(kind="answer", text=recommendation)
    if reply.kind == "input_required":
        return reply
    raise RuntimeError("The clothing agent did not call the recommendation tool.")
