"""Utility functions for the LLM Broker."""

from __future__ import annotations

from datetime import datetime

from ._models import CallUsage


# Example response from Chat Completions endpoint:
#  {
#    "id": "chatcmpl-B9MBs8CjcvOU2jLn4n570S5qMJKcT",
#    "object": "chat.completion",
#    "created": 1741569952,
#    "model": "gpt-6.2-astra",
#    "choices": [
#      {
#        "index": 0,
#        "message": {
#          "role": "assistant",
#          "content": "Hello! How can I assist you today?",
#          "refusal": null,
#          "annotations": []
#        },
#        "logprobs": null,
#        "finish_reason": "stop"
#      }
#    ],
#    "usage": {
#      "prompt_tokens": 19,
#      "completion_tokens": 10,
#      "total_tokens": 29,
#      "prompt_tokens_details": {
#        "cached_tokens": 0,
#        "audio_tokens": 0
#      },
#      "completion_tokens_details": {
#        "reasoning_tokens": 0,
#        "audio_tokens": 0,
#        "accepted_prediction_tokens": 0,
#        "rejected_prediction_tokens": 0
#      }
#    },
#    "service_tier": "default"
#  }
def get_chat_completions_call_usage(
    chat_completion_response: dict[str, object],
) -> CallUsage:
    """Get the call usage details from the Chat Completions response."""
    id = chat_completion_response.get("id")
    if id is None:
        raise ValueError("Chat completions response provided no id.")
    if not isinstance(id, str):
        raise ValueError("Chat completions response unexpected id type.")

    model = chat_completion_response.get("model")
    if model is None:
        raise ValueError("Chat completions response provided no model.")
    if not isinstance(model, str):
        raise ValueError("Chat completions response unexpected model type.")

    usage = chat_completion_response.get("usage")
    if usage is None:
        raise ValueError("Chat completions response provided no usage.")
    if not isinstance(usage, dict):
        raise ValueError("Chat completions response unexpected usage type.")

    prompt_tokens = usage.get("prompt_tokens")
    if prompt_tokens is None:
        raise ValueError("Chat completions response provided no prompt tokens.")
    if type(prompt_tokens) is not int:
        raise ValueError(
            "Chat completions response provided unexpected prompt tokens type."
        )
    if prompt_tokens < 0:
        raise ValueError("Chat completions response provided invalid prompt tokens.")

    completion_tokens = usage.get("completion_tokens")
    if completion_tokens is None:
        raise ValueError("Chat completions response provided no completion tokens.")
    if type(completion_tokens) is not int:
        raise ValueError(
            "Chat completions response provided unexpected completion tokens type."
        )
    if completion_tokens < 0:
        raise ValueError(
            "Chat completions response provided invalid completion tokens."
        )

    cached_tokens = None

    prompt_tokens_details = usage.get("prompt_tokens_details")
    if prompt_tokens_details is not None:
        if not isinstance(prompt_tokens_details, dict):
            raise ValueError(
                "Chat completions response provided "
                "unexpected prompt tokens details type."
            )

        cached_tokens = prompt_tokens_details.get("cached_tokens")
        if cached_tokens is not None:
            if type(cached_tokens) is not int:
                raise ValueError(
                    "Chat cacheds response provided unexpected cached tokens type."
                )
            if cached_tokens < 0:
                raise ValueError(
                    "Chat completions response provided unexpected cached tokens type."
                )
            if cached_tokens > prompt_tokens:
                raise ValueError(
                    "Chat completions response provided invalid cached tokens."
                )

    return CallUsage(
        exchange_id=id,
        model_name=model,
        input_tokens=prompt_tokens,
        cached_tokens=cached_tokens,
        output_tokens=completion_tokens,
        timestamp=datetime.now(),
    )


# Example response from Responses endpoint:
#  {
#    "id": "resp_686eef60237881a2bd1180bb8b13de430e34c516d176ff86",
#    "object": "response",
#    "access_programs": null,
#    "created_at": 1752100704,
#    "status": "completed",
#    "completed_at": 1752100705,
#    "background": false,
#    "error": null,
#    "incomplete_details": null,
#    "instructions": null,
#    "max_output_tokens": null,
#    "max_tool_calls": null,
#    "model": "gpt-6.2-astra",
#    "output": [
#      {
#        "id": "msg_686eef60d3e081a29283bdcbc4322fd90e34c516d176ff86",
#        "type": "message",
#        "status": "completed",
#        "content": [
#          {
#            "type": "output_text",
#            "annotations": [],
#            "logprobs": [],
#            "text": "The file seems to contain excerpts from a letter..."
#          }
#        ],
#        "role": "assistant"
#      }
#    ],
#    "parallel_tool_calls": true,
#    "previous_response_id": null,
#    "reasoning": {
#      "effort": null,
#      "summary": null
#    },
#    "service_tier": "default",
#    "store": true,
#    "temperature": 1.0,
#    "text": {
#      "format": {
#        "type": "text"
#      }
#    },
#    "tool_choice": "auto",
#    "tools": [],
#    "top_logprobs": 0,
#    "top_p": 1.0,
#    "truncation": "disabled",
#    "usage": {
#      "input_tokens": 8438,
#      "input_tokens_details": {
#        "cached_tokens": 0,
#        "cache_write_tokens": 0
#      },
#      "output_tokens": 398,
#      "output_tokens_details": {
#        "reasoning_tokens": 0
#      },
#      "total_tokens": 8836
#    },
#    "user": null,
#    "metadata": {}
#  }
def get_responses_call_usage(
    responses_response: dict[str, object],
) -> CallUsage:
    id = responses_response.get("id")
    if id is None:
        raise ValueError("Chat completions response provided no id.")
    if not isinstance(id, str):
        raise ValueError("Chat completions response unexpected id type.")

    model = responses_response.get("model")
    if model is None:
        raise ValueError("Chat completions response provided no model.")
    if not isinstance(model, str):
        raise ValueError("Chat completions response unexpected model type.")

    usage = responses_response.get("usage")
    if usage is None:
        raise ValueError("Chat completions response provided no usage.")
    if not isinstance(usage, dict):
        raise ValueError("Chat completions response unexpected usage type.")

    input_tokens = usage.get("input_tokens")
    if input_tokens is None:
        raise ValueError("Chat completions response provided no input tokens.")
    if type(input_tokens) is not int:
        raise ValueError(
            "Chat completions response provided unexpected input tokens type."
        )
    if input_tokens < 0:
        raise ValueError("Chat completions response provided invalid input tokens.")

    output_tokens = usage.get("output_tokens")
    if output_tokens is None:
        raise ValueError("Chat completions response provided no output tokens.")
    if type(output_tokens) is not int:
        raise ValueError(
            "Chat completions response provided unexpected output tokens type."
        )
    if output_tokens < 0:
        raise ValueError("Chat completions response provided invalid output tokens.")

    cached_tokens = None

    input_tokens_details = usage.get("input_tokens_details")
    if input_tokens_details is not None:
        if not isinstance(input_tokens_details, dict):
            raise ValueError(
                "Chat completions response provided "
                "unexpected input tokens details type."
            )

        cached_tokens = input_tokens_details.get("cached_tokens")
        if cached_tokens is not None:
            if type(cached_tokens) is not int:
                raise ValueError(
                    "Chat cacheds response provided unexpected cached tokens type."
                )
            if cached_tokens < 0:
                raise ValueError(
                    "Chat completions response provided unexpected cached tokens type."
                )
            if cached_tokens > input_tokens:
                raise ValueError(
                    "Chat completions response provided invalid cached tokens."
                )

    return CallUsage(
        exchange_id=id,
        model_name=model,
        input_tokens=input_tokens,
        cached_tokens=cached_tokens,
        output_tokens=output_tokens,
        timestamp=datetime.now(),
    )
