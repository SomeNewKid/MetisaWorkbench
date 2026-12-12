"""Generate a synthetic restaurant recommendation through the agent harness."""

from collections.abc import Sequence
from textwrap import dedent

from metisa_harness import AgentDefinition, AgentHarness
from metisa_harness.models import LlmMessage

from ._helper import get_recommendation
from ._models import RestaurantReply
from ._tools import recommend_restaurant

# _INSTRUCTIONS = dedent("""
#     Help the user get one restaurant recommendation. Determine the
#     city and cuisine from all user turns, including the original request.
#     Keep earlier values unless the user changes them. For example, if the
#     user asks for a Chinese restaurant, you ask for the city, and the user
#     says "Brisbane", use city "Brisbane" and cuisine "Chinese".
#
#     Use a city from the tool schema. If the city is missing, ambiguous, or
#     unsupported, return kind input_required with text "Which Australian
#     capital city?" Otherwise, if the cuisine is missing or ambiguous, return
#     kind input_required with text "What type of cuisine would you like?"
#     Do not guess. A cuisine can be a cooking style, such as Chinese, or a
#     food, such as pizza or pasta. When both values are known, call
#     recommend_restaurant once and return kind answer with its recommendation as text.
#     Supply just the cuisine label, omitting generic words like "restaurant".
#     """)

# _INSTRUCTIONS = dedent("""
#     Answer the user's question as simply as possible.
#
#     You must use the recommend_restaurant tool, providing the name of the
#     Australian city for which the user has asked a question, and the type
#     of cuisine which the user wants to eat.
#
#     If you cannot determine the Australian city for which the user has
#     asked a question, return a result whose kind is input_required and whose
#     text asks for the name of an Australian city.
#
#     If you know the name of the Australian city,
#     but you cannot determine the type of cuisine,
#     return a result whose kind is input_required and whose text asks
#     "What type of cuisine would you like?"
#
#     When both values are known, use the recommend_restaurant tool and return
#     a result whose kind is answer and with its recommendation as text.
#
#     If the user has not asked a question about a restaurant recommendation,
#     explain that you can only provide restaurant recommendations.
#     """)

_INSTRUCTIONS = dedent("""
    Help the user get one restaurant recommendation. Use the
    full conversation to determine the Australian city and cuisine.
    Carry forward earlier values unless the user changes them. A cuisine
    may be a cooking style, such as Chinese, or a food, such as pizza.

    If the city is missing, return kind="input_required" with one question
    asking which Australian city the user wants a recommendation for.
    If the city is known and the cuisine is missing, return
    kind="input_required" with text "What type of cuisine would you like?"

    Once both values are known, your next action is to call
    recommend_restaurant with city_name and cuisine. For example, if the
    user asks for a Chinese restaurant and later replies "Brisbane",
    call recommend_restaurant with city_name="Brisbane" and
    cuisine="Chinese". Send only the tool call on that turn.

    After the tool succeeds, return kind="answer" and copy its
    recommendation field verbatim into text. Do not return kind="answer"
    without a successful recommendation from the tool.

    Keep reasoning private. Omit preambles and progress updates from all
    user-facing replies. The text field contains only the clarification
    question or the successful recommendation.
    """)


async def answer_restaurant(
    prompt: str,
    conversation_history: Sequence[LlmMessage] = (),
    *,
    run_identifier: str,
) -> RestaurantReply:
    """Return the tool's recommendation or ask for the city or cuisine."""
    agent = AgentDefinition(
        name="restaurant_sidekick",
        description=(
            "Recommends a restaurant in an Australian capital "
            "city. State the city and the type of cuisine explicitly. "
            "The recommendation uses those two details."
        ),
        model="gpt-4o",
        instructions=_INSTRUCTIONS,
        tools=[recommend_restaurant],
        output_type=RestaurantReply,
    )
    result = await AgentHarness.run(
        agent,
        prompt=prompt,
        conversation_history=conversation_history,
        run_identifier=run_identifier,
        max_turns=5,
    )
    reply = result.final_output
    if not isinstance(reply, RestaurantReply):
        raise RuntimeError("Expected a RestaurantReply.")

    recommendation = get_recommendation(result.messages, recommend_restaurant.__name__)
    if recommendation is not None:
        return RestaurantReply(kind="answer", text=recommendation)
    if reply.kind == "input_required":
        return reply
    raise RuntimeError("The restaurant agent did not call the recommendation tool.")
