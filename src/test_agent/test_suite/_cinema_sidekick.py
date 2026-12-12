"""Exercise direct and multi-turn Cinema recommendations over A2A."""

import asyncio

import httpx
from a2a.client import A2ACardResolver, Client, ClientConfig, ClientFactory
from a2a.helpers.proto_helpers import (
    get_artifact_text,
    get_message_text,
    new_text_message,
)
from a2a.types import Role, SendMessageRequest, StreamResponse, Task, TaskState

from metisa_common.specification_models import (
    Capability,
    MetisaSpecification,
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
from ._skippers import _SKIP_CINEMA_SIDEKICK_TESTS

_CINEMA_BASE_URL = "http://metisa-cinema-sidekick:8000"


def test_cinema_sidekick(specification: MetisaSpecification) -> None:
    """Check recommendations with complete, partial, and missing details."""
    print_suite_title("Cinema sidekick")

    if _SKIP_CINEMA_SIDEKICK_TESTS:
        print_caution("Cinama sidekick capability is being skipped.")
        return

    if Capability.CINEMA_SIDEKICK not in specification.capabilities:
        print_disabled("Cinema sidekick capability not declared.")
        return

    asyncio.run(_exercise_cinema_sidekick())


async def _exercise_cinema_sidekick() -> None:
    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as http:
        resolver = A2ACardResolver(httpx_client=http, base_url=_CINEMA_BASE_URL)
        card = await resolver.get_agent_card()
        config = ClientConfig(httpx_client=http, streaming=False)
        client = ClientFactory(config).create(card)

        await _check_recommendation(
            client,
            prompt="Please suggest a comedy movie playing in Adelaide.",
            expected_terms=["Comedy in Adelaide", "Adelaide Central Cinema"],
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest a comedy movie.",
            clarifications=(("city", "Adelaide"),),
            expected_terms=["Comedy in Adelaide", "Adelaide Central Cinema"],
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest a movie playing in Brisbane.",
            clarifications=(("genre", "drama"),),
            expected_terms=["Drama in Brisbane", "Brisbane Central Cinema"],
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest a movie.",
            clarifications=(("city", "Sydney"), ("genre", "Horror")),
            expected_terms=["Horror in Sydney", "Sydney Central Cinema"],
        )


async def _check_recommendation(
    client: Client,
    *,
    prompt: str,
    expected_terms: list[str],
    clarifications: tuple[tuple[str, str], ...] = (),
) -> None:
    with print_elapsed_time():
        try:
            print_message(prompt)
            response = await _send(client, prompt)
            task = None
            for field, reply in clarifications:
                if not response.HasField("task"):
                    raise RuntimeError(f"Expected a task asking for the {field}.")
                task = response.task
                if task.status.state != TaskState.TASK_STATE_INPUT_REQUIRED:
                    raise RuntimeError(f"Expected the task to request the {field}.")
                question = get_message_text(task.status.message)
                if field not in question.lower():
                    raise RuntimeError(
                        f"Expected a question about the {field}: {question}"
                    )
                print_success(question)
                print_message(reply)
                response = await _send(client, reply, task)
                if not response.HasField("task"):
                    raise RuntimeError("Expected the resumed sidekick task.")
                resumed = response.task
                if (resumed.id, resumed.context_id) != (task.id, task.context_id):
                    raise RuntimeError("The reply belongs to a different task.")

            if task is None:
                if not response.HasField("message"):
                    raise RuntimeError("Expected a direct recommendation.")
                answer = get_message_text(response.message)
            else:
                completed = response.task
                if completed.status.state != TaskState.TASK_STATE_COMPLETED:
                    raise RuntimeError("Expected the sidekick task to complete.")
                answer = "\n".join(
                    get_artifact_text(artifact) for artifact in completed.artifacts
                )

            for expected_term in expected_terms:
                if expected_term not in answer:
                    raise RuntimeError(
                        f"Expected '{expected_term!r}', not in: {answer!r}."
                    )
            print_success(answer)
        except Exception as error:
            print_failure(f"Error: {error}")


async def _send(
    client: Client,
    text: str,
    task: Task | None = None,
) -> StreamResponse:
    message = new_text_message(
        text,
        role=Role.ROLE_USER,
        task_id=task.id if task is not None else None,
        context_id=task.context_id if task is not None else None,
    )
    request = SendMessageRequest(message=message)
    async for response in client.send_message(request):
        return response

    raise RuntimeError("The sidekick returned no response.")
