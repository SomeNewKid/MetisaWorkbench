"""Test a sidekick team."""

import asyncio
import os
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from functools import partial
from typing import Protocol

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import AgentCard

from metisa_common.specification_models import (
    Capability,
    MetisaSpecification,
)
from metisa_sidekick.manager import (
    ManagerPolicy,
)
from metisa_sidekick.models import (
    AskUser,
    CoordinationDecision,
    Delegate,
    DelegationResult,
    Finish,
    InputRequired,
    Sidekick,
    SidekickConnection,
    Task,
    TeamCompleted,
    TeamInputRequired,
)
from metisa_sidekick.team import (
    Team,
)

from .._helper import (
    print_caution,
    print_disabled,
    print_elapsed_time,
    print_failure,
    print_message,
    print_success,
    print_suite_title,
)
from .._sidekick_clothing._client import (
    create_clothing_connection,
)
from .._sidekick_gift._client import (
    create_gift_connection,
)
from ._skippers import _SKIP_SIDEKICK_TEAM_TESTS

_CINEMA_BASE_URL = "http://metisa-cinema-sidekick:8000"
_RESTAURANT_BASE_URL = "http://metisa-restaurant-sidekick:8000"
_WEATHER_BASE_URL = "http://metisa-weather-sidekick:8000"


class _LocalConnectionFactory(Protocol):
    def __call__(
        self,
        *,
        run_identifier: str,
    ) -> SidekickConnection:
        """Create a connection for the given run."""
        ...


def test_sidekick_team(specification: MetisaSpecification) -> None:
    """Check recommendations with complete, partial, and missing details."""
    print_suite_title("Sidekick team")

    if _SKIP_SIDEKICK_TEAM_TESTS:
        print_caution("Sidekick team capability is being skipped.")
        return

    if Capability.CINEMA_SIDEKICK not in specification.capabilities:
        print_disabled("Cinema sidekick capability not declared.")
        return

    if Capability.RESTAURANT_SIDEKICK not in specification.capabilities:
        print_disabled("Restaurant sidekick capability not declared.")
        return

    if Capability.WEATHER_SIDEKICK not in specification.capabilities:
        print_disabled("Weather sidekick capability not declared.")
        return

    asyncio.run(_exercise_sidekick_team())


async def _exercise_sidekick_team() -> None:
    cinema_sidekick = Sidekick(
        name="cinema",
        open_connection=partial(_open_remote, base_url=_CINEMA_BASE_URL),
    )
    restaurant_sidekick = Sidekick(
        name="restaurant",
        open_connection=partial(_open_remote, base_url=_RESTAURANT_BASE_URL),
    )
    weather_sidekick = Sidekick(
        name="weather",
        open_connection=partial(_open_remote, base_url=_WEATHER_BASE_URL),
    )
    clothing_sidekick = Sidekick(
        name="clothing",
        open_connection=partial(_open_local, factory=create_clothing_connection),
    )
    gift_sidekick = Sidekick(
        name="gift",
        open_connection=partial(_open_local, factory=create_gift_connection),
    )

    sidekicks = (
        cinema_sidekick,
        restaurant_sidekick,
        weather_sidekick,
        clothing_sidekick,
        gift_sidekick,
    )

    await _run_scripted_policy(sidekicks)

    print(flush=True)
    await _run_manager_policy(sidekicks)

    print(flush=True)
    await _run_resume_policy(clothing_sidekick)

    print(flush=True)
    await _run_manager_policy_with_replies(sidekicks)


async def _run_scripted_policy(
    sidekicks: Sequence[Sidekick],
) -> None:
    team = Team(
        sidekicks=sidekicks,
        policy=_ScriptedPolicy(),
    )

    with print_elapsed_time():
        goal = "Suggest a comedy movie and something to wear to it."
        print_message(goal)
        try:
            result = await team.run(
                Task(
                    goal=goal,
                    context="Adelaide",
                )
            )

            assert isinstance(result, TeamCompleted), (
                f"Expected completion, got {result!r}"
            )
            assert "Adelaide Central Cinema" in result.answer, (
                f"Expected Adelaide Central Cinema, got {result.answer!r}"
            )
            assert "Dress from Adelaide's Dressmaker" in result.answer, (
                f"Expected a dress from Adelaide's Dressmaker, got {result.answer!r}"
            )
            print_success(result.answer)
        except Exception as error:
            print_failure(f"Team failed: {error}")


async def _run_manager_policy(
    sidekicks: Sequence[Sidekick],
) -> None:
    team = Team(
        sidekicks=sidekicks,
        policy=ManagerPolicy(
            model="gpt-4o",
            run_identifier=os.environ["METISA_RUN_ID"],
        ),
    )

    with print_elapsed_time():
        goal = (
            "Suggest a pizza restaurant in Sydney "
            "and something a man should wear to it."
        )
        print_message(goal)
        try:
            result = await team.run(
                Task(goal=goal),
            )

            assert isinstance(result, TeamCompleted), (
                f"Expected completion, got {result!r}"
            )
            assert "Sydney's Pizza Palace" in result.answer, (
                f"Expected Sydney's Pizza Palace, got {result.answer!r}"
            )
            assert "uit from Sydney's Couturier" in result.answer, (
                f"Expected a suit from Sydney's Couturier, got {result.answer!r}"
            )
            print_success(result.answer)
        except Exception as error:
            print_failure(f"Team failed: {error}")


async def _run_manager_policy_with_replies(
    sidekicks: Sequence[Sidekick],
) -> None:
    """Check that both preferences are used, whoever asks for them."""
    team = Team(
        sidekicks=sidekicks,
        policy=ManagerPolicy(
            model="gpt-4o",
            run_identifier=os.environ["METISA_RUN_ID"],
        ),
    )

    goal = "Suggest a restaurant in Sydney and something to wear to it."
    print_message(goal)
    with print_elapsed_time():
        result = await team.run(Task(goal=goal))
        run_id = result.run_id
        replies = {"cuisine": "pizza", "gender": "male"}

        try:
            for _ in range(2):
                assert isinstance(result, TeamInputRequired), (
                    f"Expected a question about {sorted(replies)}, got {result!r}"
                )
                assert result.run_id == run_id, (
                    f"Expected run {run_id!r}, got {result.run_id!r}"
                )

                question = result.question.casefold()
                asks_cuisine = any(
                    term in question
                    for term in ("cuisine", "type of food", "kind of food")
                )
                asks_gender = "gender" in question or (
                    "male" in question and "female" in question
                )
                assert asks_cuisine != asks_gender, (
                    f"Expected a question about one preference, got {result.question!r}"
                )
                field = "cuisine" if asks_cuisine else "gender"

                assert field in replies, (
                    f"Repeated question about {field}: {result.question!r}"
                )
                reply = replies.pop(field)
                print_message(result.question)
                print_message(reply)
                result = await team.resume(run_id, reply=reply)

            assert isinstance(result, TeamCompleted), (
                f"Expected completion after both replies, got {result!r}"
            )
            assert result.run_id == run_id, (
                f"Expected run {run_id!r}, got {result.run_id!r}"
            )
            assert "Sydney's Pizza Palace" in result.answer, (
                f"Expected Sydney's Pizza Palace, got {result.answer!r}"
            )
            assert "suit from sydney's couturier" in result.answer.casefold(), (
                f"Expected a suit from Sydney's Couturier, got {result.answer!r}"
            )
            print_success(result.answer)
        finally:
            await team.discard(run_id)


async def _run_resume_policy(
    clothing_sidekick: Sidekick,
) -> None:
    goal = "Please suggest clothing for a woman."
    print_message(goal)

    with print_elapsed_time():
        team = Team(sidekicks=(clothing_sidekick,), policy=_ResumePolicy())
        paused = await team.run(Task(goal=goal))

        assert isinstance(paused, TeamInputRequired), (
            f"Expected the run to pause for a city, got {paused!r}"
        )
        try:
            assert "city" in paused.question.lower(), (
                f"Expected a question about the city, got {paused.question!r}"
            )
            completed = await team.resume(paused.run_id, reply="Adelaide")

            assert isinstance(completed, TeamCompleted), (
                f"Expected the resumed run to complete, got {completed!r}"
            )
            assert completed.run_id == paused.run_id, (
                f"Expected run {paused.run_id!r}, got {completed.run_id!r}"
            )
            assert completed.answer == "Dress from Adelaide's Dressmaker", (
                f"Expected Adelaide's Dressmaker, got {completed.answer!r}"
            )
            print_success(completed.answer)
        finally:
            await team.discard(paused.run_id)


@asynccontextmanager
async def _open_remote(
    _run_identifier: str,
    *,
    base_url: str,
) -> AsyncGenerator[SidekickConnection, None]:
    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as http:
        resolver = A2ACardResolver(httpx_client=http, base_url=base_url)
        card = await resolver.get_agent_card()
        config = ClientConfig(httpx_client=http, streaming=False)

        async with ClientFactory(config).create(card) as client:
            yield SidekickConnection(card=card, client=client)


@asynccontextmanager
async def _open_local(
    run_identifier: str,
    *,
    factory: _LocalConnectionFactory,
) -> AsyncGenerator[SidekickConnection, None]:
    connection = factory(run_identifier=run_identifier)
    async with connection.client:
        yield connection


class _ScriptedPolicy:
    """Exercise two delegations and combine the recorded answers."""

    async def decide(
        self,
        task: Task,
        *,
        members: Mapping[str, AgentCard],
        history: Sequence[DelegationResult],
    ) -> CoordinationDecision:
        """Choose the next step and check the replies already received."""
        assert {"cinema", "clothing"} <= members.keys(), (
            f"Expected cinema and clothing in the roster, got {sorted(members)}"
        )

        if not history:
            return Delegate(
                sidekick_name="cinema",
                prompt="Please suggest a comedy movie playing in Adelaide.",
            )

        cinema = history[0]
        assert cinema.delegation.sidekick_name == "cinema", (
            f"Expected cinema to be delegated to first, got "
            f"{cinema.delegation.sidekick_name!r}"
        )
        assert isinstance(cinema.outcome, str), f"Cinema returned {cinema.outcome!r}"
        assert "Adelaide Central Cinema" in cinema.outcome, (
            f"Expected Adelaide Central Cinema, got {cinema.outcome!r}"
        )

        if len(history) == 1:
            return Delegate(
                sidekick_name="clothing",
                prompt=f"Suggest clothing for a woman living in {task.context}.",
            )

        assert len(history) == 2, f"Expected two delegation results, got {len(history)}"
        clothing = history[1]
        assert clothing.delegation.sidekick_name == "clothing", (
            f"Expected clothing to be delegated to second, got "
            f"{clothing.delegation.sidekick_name!r}"
        )
        assert isinstance(clothing.outcome, str), (
            f"Clothing returned {clothing.outcome!r}"
        )
        assert clothing.outcome == "Dress from Adelaide's Dressmaker", (
            f"Expected a dress from Adelaide's Dressmaker, got {clothing.outcome!r}"
        )

        return Finish(answer=f"{cinema.outcome}\n{clothing.outcome}")


class _ResumePolicy:
    """Forward a Clothing Sidekick question and finish after its reply."""

    async def decide(
        self,
        task: Task,
        *,
        members: Mapping[str, AgentCard],
        history: Sequence[DelegationResult],
    ) -> CoordinationDecision:
        """Delegate the request and relay a clarification if needed."""
        if not history:
            return Delegate(sidekick_name="clothing", prompt=task.goal)

        outcome = history[-1].outcome
        if isinstance(outcome, InputRequired):
            return AskUser(question=outcome.question, reply_to_sidekick=True)

        assert isinstance(outcome, str), f"Expected a clothing answer, got {outcome!r}"
        assert len(history) == 2, f"Expected two delegation results, got {history!r}"
        assert history[-1].delegation.prompt == "Adelaide", (
            f"Expected the short reply to be forwarded, got {history[-1]!r}"
        )
        return Finish(answer=outcome)
