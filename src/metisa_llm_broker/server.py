"""Implememnt the LLM Broker."""

from __future__ import annotations

import http.client
import json
import logging
import os
from collections.abc import Mapping, Set
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from metisa_common.clients.prompt_guard_client import classify_text
from metisa_common.secrets_helper import load_secrets
from metisa_common.utilities.type_models import (
    sanitize_content,
    sanitize_json_object,
    validate_json_object,
)

from ._authentication import (
    RunTokenMiddleware,
)
from ._models import (
    CallUsage,
)
from ._utilities import (
    get_chat_completions_call_usage,
    get_responses_call_usage,
)

root_directory = Path(__file__).parent
metisa_json_file = root_directory.with_name("metisa.json")

if not metisa_json_file.exists():
    raise RuntimeError("Metisa JSON file not found.")

with metisa_json_file.open("r", encoding="utf-8") as file:
    metisa_json = json.load(file)

if not isinstance(metisa_json, dict):
    raise RuntimeError("Invalid Metisa JSON file.")

local_models = metisa_json.get("local_models")
if not isinstance(local_models, list):
    raise RuntimeError("Metisa JSON local_models must be an array.")

for alias in local_models:
    if not isinstance(alias, str) or not alias:
        raise RuntimeError("Metisa JSON model aliases must be non-empty strings.")

online_models = metisa_json.get("online_models")
if not isinstance(online_models, list):
    raise RuntimeError("Metisa JSON online_models must be an array.")

for alias in online_models:
    if not isinstance(alias, str) or not alias:
        raise RuntimeError("Metisa JSON model aliases must be non-empty strings.")

_VERBOSE_LOGGING = True
_EXCHANGE_LOG_DIR = Path("/broker-exchanges")
_USAGES_LOG_DIR = Path("/broker-usages")
_LOGGER = logging.getLogger("uvicorn.error")

_LOCAL_MODEL_ALIASES = frozenset(local_models)
_ONLINE_MODEL_ALIASES = frozenset(online_models)
_LLM_SERVER_PREFIX = "metisa-llm-"
_LLM_SERVER_PORT = 8080
_SQUID_PROXY_HOST = "metisa-squid"
_SQUID_PROXY_PORT = 3128
_HEALTH_TIMEOUT_SECONDS = 30
_MAX_HEALTH_RESPONSE_BYTES = 64 * 1024

_CHAT_TIMEOUT_SECONDS = 600
_MAX_CHAT_REQUEST_BYTES = 1024 * 1024
_MAX_CHAT_RESPONSE_BYTES = 4 * 1024 * 1024

_CHAT_REQUEST_FIELDS = frozenset(
    {
        "model",
        "messages",
        "stream",
        "max_tokens",
        "max_completion_tokens",
        "response_format",
        "temperature",
        "tools",
        "tool_choice",
        "top_p",
        "stop",
        "seed",
    }
)
_LLAMA_CPP_REQUEST_FIELDS = frozenset(
    {
        "chat_template_kwargs",
    }
)

_CHAT_MESSAGE_ROLES = frozenset(
    {
        "system",
        "developer",
        "user",
        "assistant",
        "tool",
    }
)

_RESPONSES_TIMEOUT_SECONDS = 600
_MAX_RESPONSES_REQUEST_BYTES = 1024 * 1024
_MAX_RESPONSES_RESPONSE_BYTES = 4 * 1024 * 1024

_RESPONSES_REQUEST_FIELDS = frozenset(
    {
        "model",
        "input",
        "instructions",
        "stream",
        "store",
        "max_output_tokens",
        "temperature",
        "top_p",
    }
)

_RESPONSES_MESSAGE_ROLES = frozenset({"system", "developer", "user", "assistant"})


async def _health(
    _request: Request,
) -> PlainTextResponse:
    return PlainTextResponse("OK", status_code=200)


def _model_health(
    request: Request,
) -> JSONResponse:
    model_alias = request.path_params["alias"]

    if model_alias not in _LOCAL_MODEL_ALIASES:
        if model_alias in _ONLINE_MODEL_ALIASES:
            return JSONResponse(
                {
                    "model": model_alias,
                    "error": (
                        "Online model aliases are not supported for health checks."
                    ),
                },
                status_code=400,
            )
        return JSONResponse(
            {"model": model_alias, "error": "Unknown model alias."},
            status_code=404,
        )

    hostname = f"{_LLM_SERVER_PREFIX}{model_alias}"
    connection = http.client.HTTPConnection(
        hostname,
        _LLM_SERVER_PORT,
        timeout=_HEALTH_TIMEOUT_SECONDS,
    )

    try:
        connection.request("GET", "/health")
        response = connection.getresponse()

        if response.status != 200:
            return JSONResponse(
                {"model": model_alias, "status": "unavailable"},
                status_code=503,
            )

        body = response.read(_MAX_HEALTH_RESPONSE_BYTES + 1)
        if len(body) > _MAX_HEALTH_RESPONSE_BYTES:
            return JSONResponse(
                {"model": model_alias, "error": "Health response is too large."},
                status_code=502,
            )

        payload = json.loads(body)
        if not isinstance(payload, dict):
            return JSONResponse(
                {"model": model_alias, "error": "Invalid health response."},
                status_code=502,
            )

        if payload.get("status") != "ok":
            return JSONResponse(
                {"model": model_alias, "status": "unavailable"},
                status_code=503,
            )

        payload["model"] = model_alias
        return JSONResponse(payload, status_code=200)

    except (OSError, http.client.HTTPException):
        return JSONResponse(
            {"model": model_alias, "status": "unavailable"},
            status_code=503,
        )

    except (ValueError, UnicodeDecodeError):
        return JSONResponse(
            {"model": model_alias, "error": "Invalid health response."},
            status_code=502,
        )

    finally:
        connection.close()


# https://developers.openai.com/api/reference/resources/models/methods/list
async def _v1_models(
    _request: Request,
) -> JSONResponse:
    data = []
    for alias in _LOCAL_MODEL_ALIASES | _ONLINE_MODEL_ALIASES:
        data.append(
            {
                "id": alias,
                "object": "model",
                "created": 0,  # Creation time as a Unix timestamp in seconds
                "owned_by": "metisa",  # Okay for internal broker catalog
            }
        )
    payload = {
        "object": "list",
        "data": data,
    }
    return JSONResponse(payload, status_code=200)


# https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
async def _v1_chat_completions(
    request: Request,
) -> JSONResponse:
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";")[0].strip().lower()
    if media_type != "application/json":
        return _chat_error("Expected application/json.", 415)

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > _MAX_CHAT_REQUEST_BYTES:
            return _chat_error("Request body is too large.", 413)
        body.extend(chunk)

    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return _chat_error("Expected valid JSON.", 400)

    if not isinstance(payload, dict):
        return _chat_error("Expected a JSON object.", 400)

    model_alias = payload.get("model")
    if not isinstance(model_alias, str) or not model_alias:
        return _chat_error("model must be a non-empty string.", 400)

    if model_alias not in _LOCAL_MODEL_ALIASES | _ONLINE_MODEL_ALIASES:
        return _chat_error("Unknown model alias.", 404)

    allowed_fields = _CHAT_REQUEST_FIELDS | _LLAMA_CPP_REQUEST_FIELDS
    unknown_fields = payload.keys() - allowed_fields

    if unknown_fields:
        return _chat_error("Request contains unsupported fields.", 400)

    if payload.get("stream", False) is not False:
        return _chat_error("Only non-streaming requests are supported.", 400)

    if "chat_template_kwargs" in payload:
        options = payload["chat_template_kwargs"]
        if not isinstance(options, dict):
            return _chat_error("chat_template_kwargs must be an object.", 400)

        keys_validation_error = _validate_chat_template_kwargs(model_alias, options)
        if keys_validation_error is not None:
            return _chat_error(keys_validation_error, 400)

    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        return _chat_error("messages must be a non-empty array.", 400)

    pending_tool_call_ids: set[str] = set()
    texts_to_inspect: list[str] = []

    for message in messages:
        if not isinstance(message, dict):
            return _chat_error("Each message must be an object.", 400)

        role = message.get("role")
        if not isinstance(role, str) or role not in _CHAT_MESSAGE_ROLES:
            return _chat_error("Unsupported message role.", 400)

        keys_validation_error = _validate_chat_message_keys(role, message.keys())
        if keys_validation_error is not None:
            return _chat_error(keys_validation_error, 400)

        values_validation_error = _validate_chat_message_values(role, message)
        if values_validation_error is not None:
            return _chat_error(values_validation_error, 400)

        content = message.get("content")
        if isinstance(content, str):
            sanitized_content = sanitize_content(content)
            message["content"] = sanitized_content
            texts_to_inspect.append(sanitized_content)

        if role == "tool":
            tool_call_id = message.get("tool_call_id")
            if (
                not isinstance(tool_call_id, str)
                or tool_call_id not in pending_tool_call_ids
            ):
                return _chat_error("Tool result does not match a pending call.", 400)

            pending_tool_call_ids.remove(tool_call_id)

        elif pending_tool_call_ids:
            return _chat_error("Expected results for all pending tool calls.", 400)

        elif role == "assistant":
            tool_calls = message.get("tool_calls")
            if isinstance(tool_calls, list):
                for tool_call in tool_calls:
                    if not isinstance(tool_call, dict):
                        return _chat_error("Each tool call must be an object.", 400)

                    tool_call_id = tool_call.get("id")
                    if not isinstance(tool_call_id, str) or not tool_call_id.strip():
                        return _chat_error("Each tool call requires an id.", 400)

                    if tool_call_id in pending_tool_call_ids:
                        return _chat_error("Duplicate tool call id.", 400)

                    pending_tool_call_ids.add(tool_call_id)

                    function = tool_call.get("function")
                    if not isinstance(function, dict):
                        return _chat_error("Each tool call requires a function", 400)

                    tool_arguments = function.get("arguments")
                    try:
                        cleaned_tool_arguments = _clean_tool_arguments(tool_arguments)
                    except ValueError:
                        return _chat_error("Invalid tool arguments", 400)
                    function["arguments"] = cleaned_tool_arguments
                    texts_to_inspect.append(cleaned_tool_arguments)

    if pending_tool_call_ids:
        return _chat_error("Missing results for pending tool calls.", 400)

    for text in texts_to_inspect:
        if not text.strip():
            continue

        try:
            classification = await run_in_threadpool(classify_text, text)
        except RuntimeError:
            return _chat_error(
                "Prompt Guard classification could not be completed.",
                503,
            )

        indicators = classification["indicators"]
        if indicators:
            return _chat_error(
                "Prompt Guard returned indicators for request content.",
                400,
            )

    payload["stream"] = False

    try:
        serialized_payload = json.dumps(payload, allow_nan=False)
        downstream_body = serialized_payload.encode("utf-8")
    except ValueError:
        return _chat_error("Request contains invalid JSON values.", 400)

    return await run_in_threadpool(
        _get_downstream_chat_completion_response,
        model_alias,
        downstream_body,
    )


def _clean_tool_arguments(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Tool arguments must be a JSON string.")

    arguments = json.loads(value)
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must encode an object.")

    validate_json_object(arguments, name="tool arguments")
    cleaned = sanitize_json_object(arguments)
    return json.dumps(cleaned, ensure_ascii=False, allow_nan=False)


def _validate_chat_message_keys(
    role: str,
    keys: Set[str],
) -> str | None:
    allowed_keys = {"role", "content"}

    if role == "assistant":
        allowed_keys.add("tool_calls")
    elif role == "tool":
        allowed_keys.add("tool_call_id")

    if keys - allowed_keys:
        return "Message contains unsupported fields."

    return None


def _validate_chat_message_values(
    role: str,
    message: Mapping[str, object],
) -> str | None:
    content = message.get("content")

    if role == "assistant":
        tool_calls = message.get("tool_calls", [])
        if not isinstance(tool_calls, list):
            return "Assistant tool_calls must be an array."
        if tool_calls and content is None:
            return None

    if not isinstance(content, str):
        return "Message content must be text."

    if role == "tool":
        tool_call_id = message.get("tool_call_id")
        if not isinstance(tool_call_id, str) or not tool_call_id.strip():
            return "Tool messages require a non-empty tool_call_id."

    return None


def _get_downstream_chat_completion_response(
    model_alias: str,
    downstream_body: bytes,
) -> JSONResponse:
    connection = _create_connection(model_alias, _CHAT_TIMEOUT_SECONDS)

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    authorization_bearer = _get_authorization_bearer(model_alias)
    if authorization_bearer is not None:
        headers["Authorization"] = f"Bearer {authorization_bearer}"

    started_at = datetime.now(UTC) if _VERBOSE_LOGGING else None
    upstream_status: int | None = None
    response_body: bytes | None = None
    call_usage = None

    try:
        connection.request(
            "POST",
            "/v1/chat/completions",
            body=downstream_body,
            headers=headers,
        )
        response = connection.getresponse()

        upstream_status = response.status

        if upstream_status != 200:
            if started_at is not None:
                try:
                    response_body = response.read(_MAX_CHAT_RESPONSE_BYTES + 1)
                except (OSError, http.client.HTTPException):
                    _LOGGER.warning("Could not capture upstream HTTP error body")

            if upstream_status in {400, 413, 422, 429, 503}:
                return _chat_error(
                    "Model server rejected the request.", upstream_status
                )
            return _chat_error("Model server returned an error.", 502)

        response_body = response.read(_MAX_CHAT_RESPONSE_BYTES + 1)
        if len(response_body) > _MAX_CHAT_RESPONSE_BYTES:
            return _chat_error("Model response is too large.", 502)

        payload = json.loads(response_body)
        if not isinstance(payload, dict):
            return _chat_error("Invalid model response.", 502)

        if payload.get("object") != "chat.completion":
            return _chat_error("Unexpected model response type.", 502)

        try:
            call_usage = get_chat_completions_call_usage(payload)
        except ValueError:
            _LOGGER.warning("Could not record call usage.")

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return _chat_error("Model response has no completion choices.", 502)

        texts_to_inspect: list[str] = []

        for choice in choices:
            if not isinstance(choice, dict):
                return _chat_error("Invalid completion choice", 502)

            message = choice.get("message")
            if not isinstance(message, dict):
                return _chat_error("Invalid completion message", 502)

            tool_calls = message.get("tool_calls", [])
            if not isinstance(tool_calls, list):
                return _chat_error("Invalid tool calls", 502)

            for tool_call in tool_calls:
                if not isinstance(tool_call, dict):
                    return _chat_error("Invalid tool call", 502)

                function = tool_call.get("function")
                if not isinstance(function, dict):
                    return _chat_error("Invalid tool call function", 502)

                tool_arguments = function.get("arguments")
                try:
                    cleaned_tool_arguments = _clean_tool_arguments(tool_arguments)
                except ValueError:
                    return _chat_error("Invalid tool arguments", 502)
                function["arguments"] = cleaned_tool_arguments
                texts_to_inspect.append(cleaned_tool_arguments)

            for field_name in ("content", "reasoning_content", "refusal"):
                content = message.get(field_name)
                if content is None:
                    continue

                if not isinstance(content, str):
                    return _chat_error(
                        f"Unsupported completion field: {field_name}",
                        502,
                    )

                sanitized_content = sanitize_content(content)
                message[field_name] = sanitized_content

                if not sanitized_content.strip():
                    continue

                try:
                    classification = classify_text(sanitized_content)
                except RuntimeError:
                    return _chat_error(
                        "Prompt Guard classification could not be completed.",
                        503,
                    )

                indicators = classification["indicators"]
                if indicators:
                    return _chat_error(
                        "Prompt Guard returned indicators for model output.",
                        502,
                    )

        for text in texts_to_inspect:
            if not text.strip():
                continue

            try:
                classification = classify_text(text)
            except RuntimeError:
                return _chat_error(
                    "Prompt Guard classification could not be completed.",
                    503,
                )

            indicators = classification["indicators"]
            if indicators:
                return _chat_error(
                    "Prompt Guard returned indicators for request content.",
                    400,
                )

        payload["model"] = model_alias
        return JSONResponse(payload, status_code=200)

    except TimeoutError:
        return _chat_error("Model request timed out.", 504)

    except (OSError, http.client.HTTPException):
        return _chat_error("Could not communicate with model server.", 502)

    except (ValueError, UnicodeDecodeError):
        return _chat_error("Invalid JSON response from model server.", 502)

    finally:
        connection.close()
        if started_at is not None:
            _write_model_exchange(
                started_at=started_at,
                endpoint="/v1/chat/completions",
                request_body=downstream_body,
                status=upstream_status,
                response_body=response_body,
                response_limit=_MAX_CHAT_RESPONSE_BYTES,
            )
        if call_usage is not None:
            _write_call_usage(call_usage=call_usage)


async def _v1_responses(request: Request) -> JSONResponse:
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";")[0].strip().lower()
    if media_type != "application/json":
        return _chat_error("Expected application/json.", 415)

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > _MAX_RESPONSES_REQUEST_BYTES:
            return _chat_error("Request body is too large.", 413)
        body.extend(chunk)

    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return _chat_error("Expected valid JSON.", 400)

    if not isinstance(payload, dict):
        return _chat_error("Expected a JSON object.", 400)

    model_alias = payload.get("model")
    if not isinstance(model_alias, str) or not model_alias:
        return _chat_error("model must be a non-empty string.", 400)

    if model_alias not in _LOCAL_MODEL_ALIASES | _ONLINE_MODEL_ALIASES:
        return _chat_error("Unknown model alias.", 404)

    unknown_fields = payload.keys() - _RESPONSES_REQUEST_FIELDS
    if unknown_fields:
        return _chat_error("Request contains unsupported fields.", 400)

    if payload.get("stream", False) is not False:
        return _chat_error("Only non-streaming requests are supported.", 400)

    if payload.get("store", False) is not False:
        return _chat_error("Stored responses are not supported.", 400)

    if "instructions" in payload:
        if not isinstance(payload["instructions"], str):
            return _chat_error("instructions must be text.", 400)

    input_error = _validate_response_input(payload.get("input"))
    if input_error is not None:
        return _chat_error(input_error, 400)

    if "max_output_tokens" in payload:
        token_limit = payload["max_output_tokens"]
        if type(token_limit) is not int or token_limit <= 0:
            return _chat_error(
                "max_output_tokens must be a positive integer.",
                400,
            )

    payload["stream"] = False
    payload["store"] = False

    texts_to_inspect: list[str] = []

    if "instructions" in payload:
        instructions = payload["instructions"]
        sanitized_instructions = sanitize_content(instructions)
        payload["instructions"] = sanitized_instructions
        texts_to_inspect.append(sanitized_instructions)

    response_input = payload["input"]
    if isinstance(response_input, str):
        sanitized_input = sanitize_content(response_input)
        payload["input"] = sanitized_input
        texts_to_inspect.append(sanitized_input)
    else:
        for message in response_input:
            content = message["content"]
            sanitized_content = sanitize_content(content)
            message["content"] = sanitized_content
            texts_to_inspect.append(sanitized_content)

    for text in texts_to_inspect:
        if not text.strip():
            continue

        try:
            classification = await run_in_threadpool(classify_text, text)
        except RuntimeError:
            return _chat_error(
                "Prompt Guard classification could not be completed.",
                503,
            )

        indicators = classification["indicators"]
        if indicators:
            return _chat_error(
                "Prompt Guard returned indicators for request content.",
                400,
            )

    try:
        serialized_payload = json.dumps(payload, allow_nan=False)
        downstream_body = serialized_payload.encode("utf-8")
    except ValueError:
        return _chat_error("Request contains invalid JSON values.", 400)

    return await run_in_threadpool(
        _get_downstream_responses_response,
        model_alias,
        downstream_body,
    )


def _get_downstream_responses_response(
    model_alias: str,
    downstream_body: bytes,
) -> JSONResponse:
    connection = _create_connection(model_alias, _RESPONSES_TIMEOUT_SECONDS)

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    authorization_bearer = _get_authorization_bearer(model_alias)
    if authorization_bearer is not None:
        headers["Authorization"] = f"Bearer {authorization_bearer}"

    call_usage = None

    try:
        connection.request(
            "POST",
            "/v1/responses",
            body=downstream_body,
            headers=headers,
        )
        response = connection.getresponse()

        if response.status != 200:
            if response.status in {400, 413, 422, 429, 503}:
                return _chat_error(
                    "Model server rejected the request.",
                    response.status,
                )
            return _chat_error("Model server returned an error.", 502)

        response_body = response.read(_MAX_RESPONSES_RESPONSE_BYTES + 1)
        if len(response_body) > _MAX_RESPONSES_RESPONSE_BYTES:
            return _chat_error("Model response is too large.", 502)

        payload = json.loads(response_body)
        if not isinstance(payload, dict):
            return _chat_error("Invalid model response.", 502)

        if payload.get("object") != "response":
            return _chat_error("Unexpected model response type.", 502)

        try:
            call_usage = get_responses_call_usage(payload)
        except ValueError:
            _LOGGER.warning("Could not record call usage.")

        if not isinstance(payload.get("output"), list):
            return _chat_error("Model response has no output array.", 502)

        if payload.get("status") not in ("completed", "incomplete", "failed"):
            return _chat_error("Unexpected model response status.", 502)

        texts_to_inspect: list[str] = []

        for item in payload["output"]:
            if not isinstance(item, dict):
                return _chat_error("Invalid response output item.", 502)

            item_type = item.get("type")

            if item_type == "message":
                content_groups = [item.get("content")]

            elif item_type == "reasoning":
                if item.get("encrypted_content"):
                    return _chat_error(
                        "Encrypted reasoning cannot be inspected.",
                        502,
                    )

                content_groups = [item.get("summary", [])]

                reasoning_content = item.get("content")
                if reasoning_content is not None:
                    content_groups.append(reasoning_content)

            else:
                return _chat_error("Unsupported response output item.", 502)

            for parts in content_groups:
                if not isinstance(parts, list):
                    return _chat_error("Invalid response content array.", 502)

                for part in parts:
                    if not isinstance(part, dict):
                        return _chat_error("Invalid response content part.", 502)

                    part_type = part.get("type")

                    if part_type in (
                        "output_text",
                        "summary_text",
                        "reasoning_text",
                    ):
                        field_name = "text"
                    elif part_type == "refusal":
                        field_name = "refusal"
                    else:
                        return _chat_error("Unsupported response content type.", 502)

                    text = part.get(field_name)

                    if not isinstance(text, str):
                        return _chat_error("Response content must be text.", 502)

                    sanitized_text = sanitize_content(text)
                    part[field_name] = sanitized_text

                    if sanitized_text.strip():
                        texts_to_inspect.append(sanitized_text)

        for text in texts_to_inspect:
            try:
                classification = classify_text(text)
            except RuntimeError:
                return _chat_error(
                    "Prompt Guard classification could not be completed.",
                    503,
                )

            indicators = classification["indicators"]
            if indicators:
                return _chat_error(
                    "Prompt Guard returned indicators for model output.",
                    502,
                )

        payload["model"] = model_alias
        return JSONResponse(payload, status_code=200)

    except TimeoutError:
        return _chat_error("Model request timed out.", 504)

    except (OSError, http.client.HTTPException):
        return _chat_error("Could not communicate with model server.", 502)

    except (ValueError, UnicodeDecodeError):
        return _chat_error("Invalid JSON response from model server.", 502)

    finally:
        connection.close()
        if call_usage is not None:
            _write_call_usage(call_usage=call_usage)


def _validate_response_input(
    value: object,
) -> str | None:
    if isinstance(value, str):
        return None

    if not isinstance(value, list) or not value:
        return "input must be text or a non-empty array of text messages."

    for message in value:
        if not isinstance(message, dict):
            return "Each input message must be an object."

        if message.keys() - {"type", "role", "content"}:
            return "Input message contains unsupported fields."

        if message.get("type", "message") != "message":
            return "Only message input items are supported."

        role = message.get("role")
        if not isinstance(role, str) or role not in _RESPONSES_MESSAGE_ROLES:
            return "Unsupported input message role."

        if not isinstance(message.get("content"), str):
            return "Input message content must be text."

    return None


def _chat_error(
    message: str,
    status_code: int,
) -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "message": message,
                "type": "broker_error",
                "param": None,
                "code": None,
            }
        },
        status_code=status_code,
    )


def _validate_chat_template_kwargs(
    model_alias: str,
    options: dict[str, object],
) -> str | None:
    option_keys = options.keys()

    if model_alias == "qwen-3-small":
        unknown_options = option_keys - {"enable_thinking"}
        if unknown_options:
            return "Unsupported chat template options."

        if "enable_thinking" in options:
            if not isinstance(options["enable_thinking"], bool):
                return "enable_thinking must be a boolean."

        return None

    # Unknown model
    if option_keys:
        return "Unsupported chat template options."

    return None


def _create_connection(
    model_alias: str,
    timeout_seconds: int,
) -> http.client.HTTPConnection:
    if model_alias in _LOCAL_MODEL_ALIASES:
        return http.client.HTTPConnection(
            f"{_LLM_SERVER_PREFIX}{model_alias}",
            _LLM_SERVER_PORT,
            timeout=timeout_seconds,
        )

    # http.client does not automatically use HTTP_PROXY or HTTPS_PROXY
    # To route requests through the proxy, we manually set up the tunnel to the target.
    # https://docs.python.org/3.12/library/http.client.html#http.client.HTTPConnection.set_tunnel
    hostname = _get_hostname(model_alias)
    if not hostname:
        raise RuntimeError(f"Hostname not resolved for '{model_alias}'")
    port = _get_port(model_alias)

    connection = http.client.HTTPSConnection(
        _SQUID_PROXY_HOST,
        _SQUID_PROXY_PORT,
        timeout=timeout_seconds,
    )
    connection.set_tunnel(hostname, port)

    return connection


def _get_hostname(model_alias: str) -> str | None:
    if model_alias in _LOCAL_MODEL_ALIASES:
        return f"{_LLM_SERVER_PREFIX}{model_alias}"
    if model_alias in _ONLINE_MODEL_ALIASES:
        match model_alias:
            case "gpt-4o":
                return "api.openai.com"
            case _:
                return None
    return None


def _get_port(model_alias: str) -> int:
    if model_alias in _LOCAL_MODEL_ALIASES:
        return _LLM_SERVER_PORT
    return 443


def _get_authorization_bearer(
    model_alias: str,
) -> str | None:
    match model_alias:
        case "gpt-4o":
            return _get_secret_value("OPENAI_API_KEY")
        case _:
            return None


def _get_secret_value(
    secret_name: str,
) -> str:
    secrets = load_secrets()
    return secrets[secret_name]


def _write_model_exchange(
    *,
    started_at: datetime,
    endpoint: str,
    request_body: bytes,
    status: int | None,
    response_body: bytes | None,
    response_limit: int,
) -> None:
    timestamp = started_at.strftime("%Y-%m-%dT%H-%M-%S.%fZ")
    path = _EXCHANGE_LOG_DIR / f"{timestamp}-{uuid4().hex}.txt"

    try:
        with path.open("x", encoding="utf-8") as log:
            status_message = status if status is not None else "unavailable"

            log.write(f"POST {endpoint}\n\nREQUEST\n")
            request_payload = json.loads(request_body)
            formatted_request = json.dumps(
                request_payload, indent=2, ensure_ascii=False
            )
            log.write(formatted_request)

            log.write(f"\n\nRESPONSE (HTTP {status_message})\n")

            if response_body is None:
                log.write("[No response body captured]\n")
            else:
                captured = response_body[:response_limit]
                log.write(captured.decode("utf-8", errors="backslashreplace"))
                log.write("\n")
                if len(response_body) > response_limit:
                    log.write(f"[Truncated at {response_limit} bytes]\n")
    except OSError:
        _LOGGER.exception("Could not write broker exchange log %s", path)


def _write_call_usage(
    *,
    call_usage: CallUsage,
) -> None:
    identifier = call_usage.exchange_id
    if not identifier.strip():
        identifier = call_usage.timestamp.strftime("%Y-%m-%dT%H-%M-%S.%fZ")
    path = _USAGES_LOG_DIR / f"{identifier}.json"

    try:
        cached_tokens = call_usage.cached_tokens if call_usage.cached_tokens else 0
        payload = {
            "exchange_id": call_usage.exchange_id,
            "model_name": call_usage.model_name,
            "input_tokens": call_usage.input_tokens,
            "cached_tokens": cached_tokens,
            "output_tokens": call_usage.output_tokens,
            "timestamp": str(call_usage.timestamp),
        }
        serialized = json.dumps(payload, default=str, indent=2)
        with path.open("x", encoding="utf-8") as log:
            log.write(serialized)
    except OSError:
        _LOGGER.exception("Could not write call usage log %s", path)


_llm_broker_app = Starlette(
    routes=[
        Route(
            "/health",
            methods=["GET"],
            endpoint=_health,
        ),
        Route(
            "/health/{alias}",
            methods=["GET"],
            endpoint=_model_health,
        ),
        Route(
            "/v1/models",
            methods=["GET"],
            endpoint=_v1_models,
        ),
        Route(
            "/v1/chat/completions",
            methods=["POST"],
            endpoint=_v1_chat_completions,
        ),
        Route(
            "/v1/responses",
            endpoint=_v1_responses,
            methods=["POST"],
        ),
    ]
)

app = RunTokenMiddleware(
    _llm_broker_app,
    public_key_path=Path("/sandbox-source/metisa-public-key.pem"),
    run_identifier=os.environ["METISA_RUN_ID"],
)
