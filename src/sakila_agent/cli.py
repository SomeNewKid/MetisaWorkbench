"""Command-line interface for the Sakila Agent."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Sequence
from contextlib import AsyncExitStack
from functools import partial
from pathlib import Path
from textwrap import dedent

from mcp import Client
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider

from metisa_common.clients.mcp_client import get_mcp_server as get_remote_mcp_client
from metisa_common.specification_helper import (
    load_specification,
)
from metisa_common.specification_models import (
    DEFAULT_MAX_TURNS,
    Capability,
    MetisaSpecification,
)
from metisa_common.terminal_helper import (
    read_user_input,
)
from metisa_harness import (
    AgentDefinition,
    AgentHarness,
    LifecycleEvent,
)
from metisa_harness.models import (
    LlmMessage,
    RunResult,
)

from ._helper import (
    print_elapsed_time,
    print_failure,
    print_success,
)
from ._telemetry import initialize_tracing

_root_directory = Path(__file__).parent
_metisa_json_path = _root_directory / "metisa.toml"
if not _metisa_json_path.is_file():
    raise FileNotFoundError("Sakila Agent missing a metisa.toml file.")
_specification: MetisaSpecification = load_specification(_metisa_json_path)

_CHATBOT_AGENT_MODEL = "gpt-4o"


def main(
    argv: list[str] | None = None,
) -> int:
    """Run the Sakila agent workload."""
    run_id = os.getenv("METISA_RUN_ID")
    if not run_id:
        raise RuntimeError("METISA_RUN_ID environment variable is not set.")

    user_sid = os.getenv("METISA_USER_SID")
    if not user_sid:
        raise RuntimeError("METISA_USER_SID environment variable is not set.")

    logging.getLogger("httpx2").setLevel(logging.WARNING)

    provider: TracerProvider | None = None

    if Capability.OTEL_COLLECTOR in _specification.capabilities:
        provider = initialize_tracing()

    # OpenTelemetry supports instrumentation without an initialized SDK provider.
    # Calls such as trace.get_tracer() and start_as_current_span()
    # do not record or export spans until the provider is configured.
    try:
        tracer = trace.get_tracer("sample_agent")

        attributes = {
            "run_id": run_id,
            "user_sid": user_sid,
        }

        with tracer.start_as_current_span(
            "sample_agent.run",
            attributes=attributes,
            context=Context(),
        ):
            asyncio.run(
                _run_agent(
                    _specification,
                    run_identifier=run_id,
                )
            )

        return 0

    except Exception as error:
        for message in _failure_messages(error):
            print_failure(message)
        return 1

    finally:
        if provider is not None:
            provider.shutdown()


async def _run_agent(
    specification: MetisaSpecification,
    run_identifier: str,
) -> None:
    if Capability.LLM_BROKER not in specification.capabilities:
        raise RuntimeError("LLM Broker capability not declared.")
    if not specification.llm_broker:
        raise RuntimeError("LLM Broker not available.")
    local_models = [model for model in specification.llm_broker.local_models]
    online_models = [model for model in specification.llm_broker.online_models]
    available_models = local_models + online_models
    if _CHATBOT_AGENT_MODEL not in available_models:
        raise RuntimeError(f"The model {_CHATBOT_AGENT_MODEL} is not available.")

    async with AsyncExitStack() as stack:
        remote_mcp_client = await stack.enter_async_context(get_remote_mcp_client())
        mcp_clients: list[Client] = [remote_mcp_client]

        instructions: list[str] = [
            dedent("""
            Answer the user's question as simply as possible.

            Provide the answer as plain text, and not as Markdown or JSON.
            """)
        ]

        complete_instructions = "\n".join(instructions)

        main_agent = AgentDefinition(
            name="sakila_agent",
            description="Sakila agent",  # Description really only used for sub-agents
            model=_CHATBOT_AGENT_MODEL,
            instructions=complete_instructions,
            mcp_clients=mcp_clients,
        )

        print()
        print("-" * 20)

        exit_terms = {"exit", "quit"}

        results: list[RunResult] = []

        while True:
            print(flush=True)
            prompt = ""
            prompt_count = 0
            while not prompt:
                prompt_count += 1
                if prompt_count > 3:
                    raise RuntimeError("Too many empty prompts entered.")
                prompt = await asyncio.to_thread(
                    read_user_input,
                    "You: ",
                    allowed_safe_terms=exit_terms,
                )

            if prompt.lower() in exit_terms:
                print_success("Okay.")
                break

            with print_elapsed_time():
                max_turns = DEFAULT_MAX_TURNS
                if specification.limits:
                    max_turns = specification.limits.max_turns

                conversation_history: Sequence[LlmMessage] = []
                for previous in results:
                    conversation_history.extend(previous.messages)

                result = await AgentHarness.run(
                    main_agent,
                    prompt=prompt,
                    run_identifier=run_identifier,
                    conversation_history=conversation_history,
                    max_turns=max_turns,
                    event_handler=partial(_write_lifecycle_event),
                )

                results.append(result)

                if result.final_output:
                    print_success(result.final_output)
                else:
                    raise RuntimeError("No final text returned.")

        print()
        print("-" * 20)
        print(flush=True)


async def _write_lifecycle_event(
    event: LifecycleEvent,
) -> None:
    output_directory = Path(os.environ["SANDBOX_OUTPUT_DIR"])
    log_directory = output_directory / ".logs" / "metisa"
    log_directory.mkdir(parents=True, exist_ok=True)
    log_path = log_directory / "lifecycle.txt"

    details = [event.agent_name, event.kind]

    if event.turn is not None:
        details.append(f"turn={event.turn}")

    if event.tool_name is not None:
        details.append(f"tool={event.tool_name}")

    if event.error_type is not None:
        details.append(f"error={event.error_type}")

    description = " ".join(details)
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(f"{description} [{event.elapsed_seconds:.3f}s]\n")


def _failure_messages(
    error: Exception,
) -> list[str]:
    if isinstance(error, ExceptionGroup):
        messages: list[str] = []
        for child in error.exceptions:
            messages.extend(_failure_messages(child))
        return messages

    return [str(error) or type(error).__name__]
