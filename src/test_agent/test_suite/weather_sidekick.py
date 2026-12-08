"""Check the weather sidekick over A2A."""

import asyncio

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers.proto_helpers import get_message_text, new_text_message
from a2a.types import Role, SendMessageRequest

from metisa_common.specification_models import Capability, MetisaSpecification

from .._helper import print_disabled, print_success, print_suite_title

_WEATHER_BASE_URL = "http://metisa-weather_sidekick:8000"


def test_weather_sidekick(specification: MetisaSpecification) -> None:
    """Discover the weather agent and print its answer."""
    print_suite_title("Weather sidekick")
    if Capability.WEATHER_SIDEKICK not in specification.capabilities:
        print_disabled("Weather sidekick capability not declared.")
        return

    answer = asyncio.run(_ask_weather("What is the weather in Perth right now?"))
    print_success("Weather sidekick:", answer)


async def _ask_weather(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=60.0, trust_env=False) as http:
        resolver = A2ACardResolver(httpx_client=http, base_url=_WEATHER_BASE_URL)
        card = await resolver.get_agent_card()
        print(f"Discovered {card.name} ({card.version})")

        config = ClientConfig(httpx_client=http, streaming=False)
        client = ClientFactory(config).create(card)
        message = new_text_message(prompt, role=Role.ROLE_USER)
        request = SendMessageRequest(message=message)

        async for event in client.send_message(request):
            if event.HasField("message"):
                answer = get_message_text(event.message)
                if answer.strip():
                    return answer

    raise RuntimeError("The weather sidekick returned no text message.")
