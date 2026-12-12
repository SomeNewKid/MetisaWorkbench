"""Generate a synthetic cinema recommendation through the agent harness."""

from collections.abc import Sequence
from textwrap import dedent

from metisa_harness import AgentDefinition, AgentHarness
from metisa_harness.models import LlmMessage

from ._helper import get_recommendation
from ._models import CinemaReply
from ._tools import recommend_movie

# _INSTRUCTIONS = dedent("""
#     Help the user get one movie recommendation. Determine the
#     city and genre from all user turns, including the original request.
#     Keep earlier values unless the user changes them. For example, if
#     the user asks for a comedy, you ask for the city, and the user says
#     "Adelaide", call recommend_movie with city "Adelaide" and genre "comedy".
#
#     Use the city and genre choices in the tool schema. Do not guess a
#     missing, ambiguous, or unsupported value. If the city needs clarification,
#     return kind input_required with text "Which Australian capital city?"
#     Otherwise, if the genre needs clarification, return kind input_required
#     with text "Which genre would you like: comedy, drama, thriller, or horror?"
#     When both values are known, call recommend_movie exactly once and return
#     kind answer with the tool's recommendation as text.
#     """)

# _INSTRUCTIONS = dedent("""
#     Answer the user's question as simply as possible.
#
#     You must use the recommend_movie tool, providing the name of the
#     Australian city for which the user has asked a question, and the genre
#     of movie which the user wants to watch.
#
#     If you cannot determine the Australian city for which the user has asked
#     a question, return a result whose kind is input_required and whose text
#     asks for the name of an Australian city.
#
#     If you know the name of the Australian city,
#     but you cannot determine the genre of movie which the user wants to watch,
#     return a result whose kind is input_required and whose text asks for the
#     genre of movie.
#
#     When both values are known, use the recommend_movie tool and return
#     a result whose kind is answer and with its recommendation as text.
#
#     If the user has not asked a question about a movie recommendation,
#     explain that you can only provide movie recommendations.
#     """)

_INSTRUCTIONS = dedent("""
    Answer the user's question as simply as possible.

    Use the full conversation to determine the Australian capital city and
    movie genre. Carry forward values from earlier user messages unless the
    user changes them.

    If the city is missing, return kind="input_required" with one question
    asking for the city. If the city is known and the genre is missing,
    return kind="input_required" with one question asking for the genre.

    Once both values are known, your next action must be a call to
    recommend_movie with the city and genre. For example, if the user first
    asks for a comedy and later replies "Adelaide", call recommend_movie
    with city="Adelaide" and genre="comedy". Send only the tool call on
    that turn.

    Return kind="answer" only after recommend_movie succeeds and returns a
    recommendation. Copy the tool's recommendation field verbatim into text.

    Keep reasoning private. Do not include reasoning, a preamble, or a
    progress update such as "Finding a movie..." in any user-facing reply.
    The text field contains only the clarification question or the
    successful tool recommendation.
    """)


async def answer_cinema(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> CinemaReply:
    """Return the tool's recommendation or ask for one missing value."""
    agent = AgentDefinition(
        name="cinema_sidekick",
        description=(
            "Recommends a movie playing in an Australian capital "
            "city. State the city and the movie's genre explicitly. "
            "The recommendation uses those two details."
        ),
        model="gpt-4o",
        instructions=_INSTRUCTIONS,
        tools=[recommend_movie],
        output_type=CinemaReply,
    )
    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        conversation_history=conversation_history,
        run_identifier=run_identifier,
        max_turns=5,
    )
    reply = result.final_output
    if not isinstance(reply, CinemaReply):
        raise RuntimeError("Expected a CinemaReply.")

    recommendation = get_recommendation(result.messages, recommend_movie.__name__)
    if recommendation is not None:
        return CinemaReply(kind="answer", text=recommendation)
    if reply.kind == "input_required":
        return reply
    raise RuntimeError("The cinema agent did not call the recommendation tool.")
