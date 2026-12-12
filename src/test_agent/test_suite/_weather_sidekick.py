"""Check the weather sidekick over A2A."""

import asyncio

import httpx
from a2a.client import A2ACardResolver, Client, ClientConfig, ClientFactory
from a2a.helpers.proto_helpers import (
    get_artifact_text,
    get_message_text,
    new_text_message,
)
from a2a.types import Role, SendMessageRequest, StreamResponse, TaskState

from metisa_common.specification_models import Capability, MetisaSpecification

from .._helper import (
    print_caution,
    print_disabled,
    print_elapsed_time,
    print_failure,
    print_message,
    print_success,
    print_suite_title,
)
from ._skippers import _SKIP_WEATHER_SIDEKICK_TESTS

_WEATHER_BASE_URL = "http://metisa-weather-sidekick:8000"


def test_weather_sidekick(specification: MetisaSpecification) -> None:
    """Discover the weather agent and print its answer."""
    print_suite_title("Weather sidekick")

    if _SKIP_WEATHER_SIDEKICK_TESTS:
        print_caution("Weather sidekick capability is being skipped.")
        return

    if Capability.WEATHER_SIDEKICK not in specification.capabilities:
        print_disabled("Weather sidekick capability not declared.")
        return

    with print_elapsed_time():
        try:
            prompt = "What is the weather in Perth right now?"
            print_message(prompt)
            answer = asyncio.run(_ask_weather(prompt))
            print_success(answer)
        except Exception as error:
            print_failure(f"Error: {error}")

    print(flush=True)
    with print_elapsed_time():
        try:
            prompt = "What is the weather right now?"
            print_message(prompt)
            answer = asyncio.run(_ask_weather(prompt, clarification_city="Perth"))
            print_success(answer)
        except Exception as error:
            print_failure(f"Error: {error}")


async def _ask_weather(
    prompt: str,
    *,
    clarification_city: str | None = None,
) -> str:
    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as http:
        resolver = A2ACardResolver(httpx_client=http, base_url=_WEATHER_BASE_URL)
        card = await resolver.get_agent_card()
        config = ClientConfig(httpx_client=http, streaming=False)
        client = ClientFactory(config).create(card)

        first = await _send(client, prompt)
        if clarification_city is None:
            if not first.HasField("message"):
                raise RuntimeError("Expected a direct weather reply.")
            answer = get_message_text(first.message)
        else:
            if not first.HasField("task"):
                raise RuntimeError("Expected a task requesting a city.")

            task = first.task
            if task.status.state != TaskState.TASK_STATE_INPUT_REQUIRED:
                raise RuntimeError("Expected the weather task to request input.")

            question = get_message_text(task.status.message)
            if not question.strip():
                raise RuntimeError("The task did not include a question.")
            print_success(question)
            print_message(clarification_city)

            second = await _send(
                client,
                clarification_city,
                task_id=task.id,
                context_id=task.context_id,
            )
            if not second.HasField("task"):
                raise RuntimeError("Expected the resumed weather task.")

            completed = second.task
            if (completed.id, completed.context_id) != (task.id, task.context_id):
                raise RuntimeError("The reply belongs to a different task.")
            if completed.status.state != TaskState.TASK_STATE_COMPLETED:
                raise RuntimeError("Expected the weather task to complete.")

            answer = "\n".join(
                get_artifact_text(artifact) for artifact in completed.artifacts
            )

    if not answer.strip():
        raise RuntimeError("The weather sidekick returned no text.")
    return answer


async def _send(
    client: Client,
    text: str,
    *,
    task_id: str | None = None,
    context_id: str | None = None,
) -> StreamResponse:
    message = new_text_message(
        text,
        role=Role.ROLE_USER,
        task_id=task_id,
        context_id=context_id,
    )
    request = SendMessageRequest(message=message)
    async for response in client.send_message(request):
        return response

    raise RuntimeError("The weather sidekick returned no response.")
