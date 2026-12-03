"""Test usage extraction from OpenAI Chat Completions and Responses."""

from __future__ import annotations

import pytest

from metisa_llm_broker._utilities import (
    get_chat_completions_call_usage,
    get_responses_call_usage,
)


@pytest.fixture
def chat_completion() -> dict[str, object]:
    """Return a non-streaming response with the documented usage fields."""
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 1741569952,
        "model": "gpt-4o-2024-08-06",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Hello!"},
                "finish_reason": "stop",
            }
        ],
    }


@pytest.mark.parametrize(
    ("prompt_tokens", "completion_tokens", "cached_tokens"),
    [
        pytest.param(19, 10, 0, id="zero-cached"),
        pytest.param(2048, 32, 1024, id="partially-cached"),
        pytest.param(1024, 32, 1024, id="fully-cached"),
        pytest.param(19, 0, 0, id="zero-output"),
        pytest.param(0, 10, 0, id="zero-input"),
    ],
)
def test_extracts_reported_usage(
    chat_completion: dict[str, object],
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int,
) -> None:
    chat_completion["usage"] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "prompt_tokens_details": {"cached_tokens": cached_tokens},
    }

    result = get_chat_completions_call_usage(chat_completion)

    assert result.exchange_id == chat_completion["id"]
    assert result.model_name == chat_completion["model"]
    assert result.input_tokens == prompt_tokens
    assert result.output_tokens == completion_tokens
    assert result.cached_tokens == cached_tokens


@pytest.mark.parametrize(
    "usage_details",
    [
        pytest.param({}, id="no-prompt-details"),
        pytest.param({"prompt_tokens_details": {}}, id="empty-prompt-details"),
        pytest.param(
            {"prompt_tokens_details": {"audio_tokens": 0}},
            id="other-prompt-details",
        ),
    ],
)
def test_preserves_totals_without_cached_token_count(
    chat_completion: dict[str, object],
    usage_details: dict[str, object],
) -> None:
    chat_completion["usage"] = {
        "prompt_tokens": 19,
        "completion_tokens": 10,
        "total_tokens": 29,
        **usage_details,
    }

    result = get_chat_completions_call_usage(chat_completion)

    assert result.input_tokens == 19
    assert result.output_tokens == 10
    assert result.cached_tokens is None


def test_reports_unavailable_usage(chat_completion: dict[str, object]) -> None:
    # The API permits omitting usage. The broker must not invent token counts.
    with pytest.raises(ValueError):
        get_chat_completions_call_usage(chat_completion)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("prompt_tokens", True, id="boolean-input"),
        pytest.param("prompt_tokens", -1, id="negative-input"),
        pytest.param("completion_tokens", "10", id="string-output"),
        pytest.param("completion_tokens", -1, id="negative-output"),
        pytest.param("cached_tokens", 1.5, id="fractional-cached"),
        pytest.param("cached_tokens", -1, id="negative-cached"),
        pytest.param("cached_tokens", 20, id="cached-exceeds-input"),
    ],
)
def test_rejects_invalid_token_counts(
    chat_completion: dict[str, object],
    field: str,
    value: object,
) -> None:
    prompt_details: dict[str, object] = {"cached_tokens": 0}
    usage: dict[str, object] = {
        "prompt_tokens": 19,
        "completion_tokens": 10,
        "total_tokens": 29,
        "prompt_tokens_details": prompt_details,
    }
    if field == "cached_tokens":
        prompt_details[field] = value
    else:
        usage[field] = value
    chat_completion["usage"] = usage

    with pytest.raises(ValueError):
        get_chat_completions_call_usage(chat_completion)


@pytest.fixture
def response() -> dict[str, object]:
    """Return the fields used from a non-streaming Responses API object."""
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": 1752100704,
        "model": "gpt-6.2-astra",
        "status": "completed",
    }


@pytest.mark.parametrize(
    ("input_tokens", "output_tokens", "cached_tokens", "cache_write", "reasoning"),
    [
        pytest.param(8438, 398, 0, 0, 0, id="documented-counts"),
        pytest.param(4096, 128, 1024, 2048, 64, id="cache-and-reasoning-breakdowns"),
        pytest.param(1024, 32, 1024, 0, 0, id="fully-cached"),
        pytest.param(19, 0, 0, 0, 0, id="zero-output"),
        pytest.param(0, 10, 0, 0, 0, id="zero-input"),
    ],
)
def test_extracts_responses_usage(
    response: dict[str, object],
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    cache_write: int,
    reasoning: int,
) -> None:
    response["usage"] = {
        "input_tokens": input_tokens,
        "input_tokens_details": {
            "cached_tokens": cached_tokens,
            "cache_write_tokens": cache_write,
        },
        "output_tokens": output_tokens,
        "output_tokens_details": {"reasoning_tokens": reasoning},
        "total_tokens": input_tokens + output_tokens,
    }

    result = get_responses_call_usage(response)

    assert result.exchange_id == response["id"]
    assert result.model_name == response["model"]
    assert result.input_tokens == input_tokens
    assert result.output_tokens == output_tokens
    assert result.cached_tokens == cached_tokens


@pytest.mark.parametrize(
    "response_fields",
    [
        pytest.param({}, id="omitted-usage"),
        pytest.param({"usage": None}, id="null-usage"),
    ],
)
def test_reports_unavailable_responses_usage(
    response: dict[str, object],
    response_fields: dict[str, object],
) -> None:
    response.update(response_fields)

    # Follow the broker utility convention for an unavailable usage record.
    with pytest.raises(ValueError):
        get_responses_call_usage(response)


@pytest.mark.parametrize(
    "identifier_fields",
    [
        pytest.param({}, id="missing-id"),
        pytest.param({"id": None}, id="null-id"),
        pytest.param({"id": 123}, id="numeric-id"),
    ],
)
def test_chat_completions_requires_string_exchange_id(
    chat_completion: dict[str, object],
    identifier_fields: dict[str, object],
) -> None:
    del chat_completion["id"]
    chat_completion.update(identifier_fields)
    chat_completion["usage"] = {
        "prompt_tokens": 19,
        "completion_tokens": 10,
        "total_tokens": 29,
        "prompt_tokens_details": {"cached_tokens": 0},
    }

    with pytest.raises(ValueError):
        get_chat_completions_call_usage(chat_completion)


@pytest.mark.parametrize(
    "identifier_fields",
    [
        pytest.param({}, id="missing-id"),
        pytest.param({"id": None}, id="null-id"),
        pytest.param({"id": 123}, id="numeric-id"),
    ],
)
def test_responses_requires_string_exchange_id(
    response: dict[str, object],
    identifier_fields: dict[str, object],
) -> None:
    del response["id"]
    response.update(identifier_fields)
    response["usage"] = {
        "input_tokens": 19,
        "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
        "output_tokens": 10,
        "output_tokens_details": {"reasoning_tokens": 0},
        "total_tokens": 29,
    }

    with pytest.raises(ValueError):
        get_responses_call_usage(response)


@pytest.mark.parametrize(
    "usage_fields",
    [
        pytest.param({"input_tokens": True}, id="boolean-input"),
        pytest.param({"input_tokens": -1}, id="negative-input"),
        pytest.param({"output_tokens": "10"}, id="string-output"),
        pytest.param({"output_tokens": -1}, id="negative-output"),
        pytest.param(
            {"input_tokens_details": {"cached_tokens": 1.5, "cache_write_tokens": 0}},
            id="fractional-cached",
        ),
        pytest.param(
            {"input_tokens_details": {"cached_tokens": -1, "cache_write_tokens": 0}},
            id="negative-cached",
        ),
        pytest.param(
            {"input_tokens_details": {"cached_tokens": 20, "cache_write_tokens": 0}},
            id="cached-exceeds-input",
        ),
    ],
)
def test_rejects_invalid_responses_token_counts(
    response: dict[str, object],
    usage_fields: dict[str, object],
) -> None:
    response["usage"] = {
        "input_tokens": 19,
        "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
        "output_tokens": 10,
        "output_tokens_details": {"reasoning_tokens": 0},
        "total_tokens": 29,
        **usage_fields,
    }

    with pytest.raises(ValueError):
        get_responses_call_usage(response)
