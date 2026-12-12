"""Exercise the Clothing sidekick's direct and multi-turn A2A replies."""

import asyncio
import os

from a2a.client import Client
from a2a.helpers.proto_helpers import (
    get_artifact_text,
    get_message_text,
    new_text_message,
)
from a2a.types import Role, SendMessageRequest, StreamResponse, Task, TaskState

from metisa_common.specification_models import (
    MetisaSpecification,
)

from .._helper import (
    print_caution,
    print_elapsed_time,
    print_failure,
    print_message,
    print_success,
    print_suite_title,
)
from .._sidekick_clothing._client import create_clothing_connection
from ._skippers import _SKIP_CLOTHING_SIDEKICK_TESTS


def test_clothing_sidekick(specification: MetisaSpecification) -> None:
    """Check direct replies and clarification through the local A2A client."""
    print_suite_title("Clothing sidekick")

    if _SKIP_CLOTHING_SIDEKICK_TESTS:
        print_caution("Clothing sidekick capability is being skipped.")
        return

    run_identifier = os.getenv("METISA_RUN_ID")
    if not run_identifier:
        print_failure("Run identifier not in environment variables.")
        return
    try:
        asyncio.run(_exercise_clothing_sidekick(run_identifier))
    except Exception as error:
        print_failure(f"Error: {error}")


async def _exercise_clothing_sidekick(run_identifier: str) -> None:
    async with create_clothing_connection(
        run_identifier=run_identifier
    ).client as client:
        await _check_recommendation(
            client,
            prompt="Please suggest clothing for a woman living in Sydney",
            expected="Dress from Sydney's Dressmaker",
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest clothing for someone in Darwin",
            clarifications=(("gender", "male"),),
            expected="Suit from Darwin's Couturier",
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest clothing for a woman",
            clarifications=(("city", "Adelaide"),),
            expected="Dress from Adelaide's Dressmaker",
        )

        print(flush=True)
        await _check_recommendation(
            client,
            prompt="Please suggest clothing",
            clarifications=(("city", "Perth"), ("gender", "female")),
            expected="Dress from Perth's Dressmaker",
        )


async def _check_recommendation(
    client: Client,
    *,
    prompt: str,
    expected: str,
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

            if answer != expected:
                raise RuntimeError(f"Expected {expected!r}, got {answer!r}.")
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
