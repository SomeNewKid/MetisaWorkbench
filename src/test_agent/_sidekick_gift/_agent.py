"""Generate a synthetic gift recommendation through the agent harness."""

from collections.abc import Sequence
from textwrap import dedent

from metisa_harness import AgentDefinition, AgentHarness
from metisa_harness.models import LlmMessage

from ._helper import get_recommendation
from ._models import GiftReply
from ._tools import recommend_gift

_INSTRUCTIONS = dedent("""
    Answer the user's question as simply as possible.

    Use the full conversation to determine the Australian capital city and
    recipient's gender. Carry forward values from earlier user messages unless the
    user changes them.

    If the city is missing, return kind="input_required" with one question
    asking for the city. If the city is known and the recipient's gender is missing,
    return kind="input_required" with one question asking for the gender.

    Once both values are known, your next action must be a call to recommend_gift 
    with the city and gender. For example, if the user first asks for
    a gift for a female and later replies "Adelaide", call recommend_gift
    with city="Adelaide" and gender="female". Send only the tool call on
    that turn.

    Return kind="answer" only after recommend_gift succeeds and returns a
    recommendation. Copy the tool's recommendation field verbatim into text.

    Keep reasoning private. Do not include reasoning, a preamble, or a
    progress update such as "Finding a gift..." in any user-facing reply.
    The text field contains only the clarification question or the
    successful tool recommendation.
    """)


async def answer_gift(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> GiftReply:
    """Return the tool's recommendation or ask for one missing value."""
    agent = AgentDefinition(
        name="gift_sidekick",
        description=(
            "Recommends a gift for someone living in an Australian capital city."
        ),
        model="gpt-4o",
        instructions=_INSTRUCTIONS,
        tools=[recommend_gift],
        output_type=GiftReply,
    )
    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        conversation_history=conversation_history,
        run_identifier=run_identifier,
        max_turns=5,
    )
    reply = result.final_output
    if not isinstance(reply, GiftReply):
        raise RuntimeError("Expected a GiftReply.")

    recommendation = get_recommendation(result.messages, recommend_gift.__name__)
    if recommendation is not None:
        return GiftReply(kind="answer", text=recommendation)
    if reply.kind == "input_required":
        return reply
    raise RuntimeError("The gift agent did not call the recommendation tool.")
