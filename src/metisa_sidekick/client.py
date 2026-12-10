"""Connect to a sidekick in the current process."""

from typing import Never

from a2a.client import Client, ClientConfig, ClientFactory
from a2a.client.client import ClientCallContext
from a2a.client.transports.base import ClientTransport
from a2a.server.context import ServerCallContext
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.types import (
    AgentCard,
    SendMessageRequest,
    SendMessageResponse,
    Task,
    UnsupportedOperationError,
)

from .execution import AnswerPrompt, create_request_handler

_IN_PROCESS_BINDING = "in-process"


class _InProcessTransport(ClientTransport):
    def __init__(self, handler: DefaultRequestHandler) -> None:
        self._handler = handler

    async def send_message(
        self,
        request: SendMessageRequest,
        *,
        context: ClientCallContext | None = None,
    ) -> SendMessageResponse:
        call_context = ServerCallContext()
        result = await self._handler.on_message_send(request, call_context)

        if isinstance(result, Task):
            return SendMessageResponse(task=result)
        return SendMessageResponse(message=result)

    async def close(self) -> None:
        await self._handler.aclose()

    async def _unsupported_call(
        self,
        request: object,
        *,
        context: ClientCallContext | None = None,
    ) -> Never:
        raise UnsupportedOperationError(
            message="This transport supports non-streaming SendMessage only."
        )

    def _unsupported_stream(
        self,
        request: object,
        *,
        context: ClientCallContext | None = None,
    ) -> Never:
        raise UnsupportedOperationError(
            message="This transport does not support streaming."
        )

    get_task = _unsupported_call
    list_tasks = _unsupported_call
    cancel_task = _unsupported_call
    get_extended_agent_card = _unsupported_call
    create_task_push_notification_config = _unsupported_call
    get_task_push_notification_config = _unsupported_call
    list_task_push_notification_configs = _unsupported_call
    delete_task_push_notification_config = _unsupported_call
    send_message_streaming = _unsupported_stream
    subscribe = _unsupported_stream


def create_in_process_client(
    agent_card: AgentCard,
    answer_prompt: AnswerPrompt,
) -> Client:
    """Connect a non-streaming A2A client to a local sidekick."""
    card = AgentCard()
    card.CopyFrom(agent_card)
    card.ClearField("supported_interfaces")
    card.supported_interfaces.add(
        protocol_binding=_IN_PROCESS_BINDING,
        protocol_version="1.0",
        url="inproc://sidekick",
    )
    card.capabilities.streaming = False
    card.capabilities.push_notifications = False
    card.capabilities.extended_agent_card = False

    handler = create_request_handler(card, answer_prompt)
    config = ClientConfig(
        streaming=False,
        supported_protocol_bindings=[_IN_PROCESS_BINDING],
    )
    factory = ClientFactory(config)
    factory.register(
        _IN_PROCESS_BINDING,
        lambda _card, _url, _config: _InProcessTransport(handler),
    )
    return factory.create(card)
