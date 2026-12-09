from __future__ import annotations

import json
import logging
from collections.abc import Callable
from copy import deepcopy

import httpx2
from mcp.types import Tool
from openai import AsyncOpenAI, omit
from openai.types.chat import (
    ChatCompletionFunctionToolParam,
    ChatCompletionMessageFunctionToolCallParam,
    ChatCompletionMessageParam,
)
from openai.types.shared_params import ResponseFormatJSONSchema

from metisa_common.mcp_helper import MODEL_REASONING_FIELD_NAME

from .models import (
    LlmMessage,
    ModelContext,
    ToolCall,
)

_LOGGER = logging.getLogger(__name__)


class OpenAiLlmClient:
    """Adapt an OpenAI-compatible Chat Completions endpoint."""

    def __init__(
        self,
        *,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        trust_env: bool = True,
        supports_tool_choice: bool = True,
        client_factory: Callable[[], AsyncOpenAI] | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url
        self._api_key = api_key
        self._trust_env = trust_env
        self._supports_tool_choice = supports_tool_choice
        self._client_factory = client_factory

    async def complete(
        self,
        *,
        model_context: ModelContext,
    ) -> LlmMessage:
        tool_definitions = await self._create_tool_definitions(model_context.tools)

        output_schema = model_context.output_schema
        response_format = None
        if output_schema is not None:
            response_format = _reply_response_format(output_schema)

        instructions = model_context.instructions

        # Support a none-standard JSON response schema.
        if output_schema is not None and response_format is None:
            schema_json = json.dumps(model_context.output_schema, ensure_ascii=False)
            instructions += (
                "\n\n"
                "When giving your final answer, return only JSON "
                "matching the following following schema. "
                "Do not include Markdown fences or  explanatory prose."
                "\n"
                f"{schema_json}"
            )

        request_messages: list[ChatCompletionMessageParam] = [
            {
                "role": "system",
                "content": instructions,
            }
        ]
        converted_messages = self._create_messages(model_context.messages)
        request_messages.extend(converted_messages)

        tool_choice_label = "omitted"
        if tool_definitions and self._supports_tool_choice:
            tool_choice_label = "auto"

        if self._client_factory is None:
            sdk_client = AsyncOpenAI(
                base_url=self._base_url,
                api_key=self._api_key,
                http_client=httpx2.AsyncClient(trust_env=self._trust_env),
            )
        else:
            sdk_client = self._client_factory()

        request_details = {
            "model": self._model,
            "base_url": str(sdk_client.base_url),
            "messages": request_messages,
            "tools": tool_definitions,
            "tool_choice": tool_choice_label,
        }

        _LOGGER.debug(
            "LLM request: %s",
            json.dumps(request_details, ensure_ascii=False, indent=2),
        )

        async with sdk_client as client:
            completion = await client.chat.completions.create(
                model=self._model,
                messages=request_messages,
                tools=tool_definitions if tool_definitions else omit,
                tool_choice=(
                    "auto" if tool_definitions and self._supports_tool_choice else omit
                ),
                response_format=(
                    response_format if response_format is not None else omit
                ),
            )

            _LOGGER.debug(
                "LLM response request_id=%s: %s",
                completion._request_id,
                completion.model_dump_json(),
            )

        if not completion.choices:
            raise RuntimeError("OpenAI returned no completion choices.")

        choice = completion.choices[0]

        if choice.finish_reason not in ("stop", "tool_calls"):
            raise RuntimeError(f"OpenAI completion ended with: {choice.finish_reason}")

        message = choice.message
        tool_calls: list[ToolCall] = []

        for requested in message.tool_calls or []:
            if requested.type != "function":
                raise RuntimeError("Unsupported tool call type.")

            tool_calls.append(
                ToolCall(
                    id=requested.id,
                    name=requested.function.name,
                    arguments=requested.function.arguments,
                )
            )

        if choice.finish_reason == "tool_calls" and not tool_calls:
            raise RuntimeError("OpenAI returned no tool calls.")

        return LlmMessage(
            role="assistant",
            content=message.content,
            tool_calls=tool_calls,
        )

    @staticmethod
    async def _create_tool_definitions(
        tools: list[Tool],
    ) -> list[ChatCompletionFunctionToolParam]:
        definitions: list[ChatCompletionFunctionToolParam] = []

        for tool in tools:
            input_schema = deepcopy(tool.input_schema)
            input_properties = input_schema.setdefault("properties", {})
            input_properties.setdefault(
                MODEL_REASONING_FIELD_NAME,
                {
                    "type": "string",
                    "description": "Briefly explain the reason for calling this tool.",
                },
            )
            definition: ChatCompletionFunctionToolParam = {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": input_schema,
                    "strict": False,
                },
            }
            definitions.append(definition)

        return definitions

    @staticmethod
    def _create_messages(
        messages: list[LlmMessage],
    ) -> list[ChatCompletionMessageParam]:
        converted: list[ChatCompletionMessageParam] = []

        for message in messages:
            if message.role == "user":
                converted.append(
                    {
                        "role": "user",
                        "content": message.content or "",
                    }
                )

            elif message.role == "assistant":
                tool_calls: list[ChatCompletionMessageFunctionToolCallParam] = [
                    {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": tool_call.name,
                            "arguments": tool_call.arguments,
                        },
                    }
                    for tool_call in message.tool_calls
                ]
                if tool_calls:
                    converted.append(
                        {
                            "role": "assistant",
                            "content": message.content,
                            "tool_calls": tool_calls,
                        }
                    )
                else:
                    converted.append(
                        {
                            "role": "assistant",
                            "content": message.content,
                        }
                    )

            else:
                if message.tool_call_id is None:
                    raise ValueError("Tool results require a tool call ID.")

                converted.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.tool_call_id,
                        "content": message.content or "",
                    }
                )

        return converted


def _reply_response_format(
    schema: dict[str, object],
) -> ResponseFormatJSONSchema | None:
    """Build a strict response format for a flat string-valued reply."""
    if schema.get("type") != "object" or schema.keys() - {
        "type",
        "title",
        "description",
        "properties",
        "required",
        "additionalProperties",
    }:
        return None

    properties = schema.get("properties")
    required = schema.get("required")
    if not isinstance(properties, dict) or not isinstance(required, list):
        return None
    if required != list(properties):
        if len(required) != len(properties) or not all(
            name in required for name in properties
        ):
            return None
    if schema.get("additionalProperties", False) is not False:
        return None

    for field in properties.values():
        if not isinstance(field, dict) or field.get("type") != "string":
            return None
        if field.keys() - {"type", "title", "description", "enum"}:
            return None

    strict_schema = {**schema, "additionalProperties": False}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "agent_reply",
            "strict": True,
            "schema": strict_schema,
        },
    }
