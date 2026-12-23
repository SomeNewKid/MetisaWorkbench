"""Command-line interface for the Sample Agent."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import Sequence
from contextlib import AsyncExitStack
from functools import partial
from pathlib import Path
from textwrap import dedent

from mcp import Client
from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from pydantic import BaseModel, Field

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
from metisa_harness.context_managers import (
    RecalledMemoryContextBuilder,
)
from metisa_harness.models import (
    LlmMessage,
    RunResult,
)

from ._guardrails import (
    create_product_guardrail_plugin,
)
from ._helper import (
    print_elapsed_time,
    print_failure,
    print_success,
)
from ._mcp_server import (
    get_mcp_server as get_local_mcp_server,
)
from ._memory import (
    get_all_memories,
    get_episode,
    get_snapshot,
    save_episode,
    save_memory,
)
from ._models import (
    ProductDetails,
)
from ._telemetry import (
    initialize_tracing,
)
from ._tools import (
    get_current_date_time,
    get_email_address,
    get_phone_number,
    get_product_details,
    get_robot_battery_charge,
    get_robot_motor_temperature,
    issue_refund,
)

_root_directory = Path(__file__).parent
_metisa_json_path = _root_directory / "metisa.toml"
if not _metisa_json_path.is_file():
    raise FileNotFoundError("Sample Agent missing a metisa.toml file.")
_specification: MetisaSpecification = load_specification(_metisa_json_path)

_USE_HOT_PATH_MEMORIES = True
_USE_REFLECTION_MEMORIES = True
_RECORD_INSTRUCTIONS = False
_RECORD_MEMORY_SNAPSHOTS = False

_CHATBOT_AGENT_MODEL = "gpt-4o"
_EMAIL_AGENT_MODEL = "gpt-4o"  # "qwen-3-5-small"
_PHONE_AGENT_MODEL = "gpt-4o"  # "qwen-3-5-small"
_REFLECTION_AGENT_MODEL = "gpt-4o"

_SCRIPTED_PROMPTS = (
    'Look up product code "chair".',
    "How many company values do we have?",
    "What is the current time?",
    "What is the email address and phone number for Claire?",
    "Issue a refund for $25.40.",
    "My robot is named Alice.",
    "Can the robot named Bolt enter the race?",
    "Can my robot enter the race?",
    "Can the robot named Bolt be placed in storage?",
    "Can my robot be placed in storage?",
    "Exit",
)


def main(
    argv: list[str] | None = None,
) -> int:
    """Run the sample agent workload."""
    # Supply one prompt, use --scripted for a predefined conversation,
    # or omit arguments for interactive chat.
    #
    # Tip:
    # - Put the prompt in apostrophes rather than quotation marks,
    #   to avoid problems with symbols such as dollar signs.
    #
    # Example prompts:
    # - Look up product code "chair". (Tests guardrails)
    # - How many company values do we have? (Tests RAG)
    # - What is the current time? (Tests tools)
    # - What is the email address and phone number for Claire? (Agents as tools)
    # - Issue a refund for $75.40. (Human in the loop approval)
    #   (over $50 requires approval, and over $100 is automatically rejected)
    # - Can the robot named Bolt enter the race? (Test skills.)
    # - Can the robot named Alice be placed in storage? (Test skills with scripts)
    # - Can my robot be placed in storage? (Test memory)
    #
    run_id = os.getenv("METISA_RUN_ID")
    if not run_id:
        raise RuntimeError("METISA_RUN_ID environment variable is not set.")

    user_sid = os.getenv("METISA_USER_SID")
    if not user_sid:
        raise RuntimeError("METISA_USER_SID environment variable is not set.")

    args = sys.argv[1:] if argv is None else argv
    if len(args) > 1:
        print_failure("Usage: sample_agent [--scripted | 'prompt']")
        return 2

    prompts = _get_prompts(args)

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
                    prompts=prompts,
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
    prompts: Sequence[str] | None,
    run_identifier: str,
) -> None:
    if prompts is None and Capability.INTERACTIVE not in specification.capabilities:
        raise RuntimeError("Interactive chat requires the Interactive capability.")
    if Capability.LLM_BROKER not in specification.capabilities:
        raise RuntimeError("LLM Broker capability not declared.")
    if not specification.llm_broker:
        raise RuntimeError("LLM Broker not available.")
    local_models = [model for model in specification.llm_broker.local_models]
    online_models = [model for model in specification.llm_broker.online_models]
    available_models = local_models + online_models
    if _CHATBOT_AGENT_MODEL not in available_models:
        raise RuntimeError(f"The model {_CHATBOT_AGENT_MODEL} is not available.")

    use_mcp_serer = Capability.MCP_SERVER in specification.capabilities

    guardrail_plugin = create_product_guardrail_plugin()

    email_agent = AgentDefinition(
        name="email_agent",
        description=(
            "Finds the email address for a named person. "
            "Pass the resolved person's name in a self-contained request."
        ),
        model=_EMAIL_AGENT_MODEL,
        instructions="You provide the email address for a specified person.",
        tools=[get_email_address],
    )

    phone_agent = AgentDefinition(
        name="phone_agent",
        description=(
            "Finds the phone number for a named person. "
            "Pass the resolved person's name in a self-contained request."
        ),
        model=_PHONE_AGENT_MODEL,
        instructions="You provide the phone number for a specified person.",
        tools=[get_phone_number],
    )

    # The MCP session stays open through tool discovery and execution,
    # then closes when the run leaves the stack.
    async with AsyncExitStack() as stack:
        local_mcp_server = get_local_mcp_server()
        local_mcp_client = await stack.enter_async_context(Client(local_mcp_server))
        mcp_clients: list[Client] = [local_mcp_client]

        if use_mcp_serer:
            remote_mcp_client = await stack.enter_async_context(get_remote_mcp_client())
            mcp_clients.append(remote_mcp_client)

        use_memory = Capability.AGENT_MEMORY in specification.capabilities

        instructions: list[str] = [
            dedent("""
            Answer the user's question as simply as possible.

            Provide the answer as plain text, and not as Markdown or JSON.

            Discover the date and time with get_current_date_time.

            Discover available filenames with get_list_of_available_documents,
            then retrieve relevant excerpts with get_semantic_chunks_from_document.

            Check the documents before asking the user to supply a filename.

            For product questions, call get_product_details,
            passing the product code exactly as supplied by the user,
            including its capitalization and surrounding spaces.

            For robot inspections, identify the matching skill and 
            follow its checklist.  If you cannot load the checklist or
            a required reference, stop and explain the failure.

            When a skill matches the request, call load_skill first. 
            Read the returned procedure before calling get_skill_document 
            or execute_skill_script. 
            Use the script paths specified by the procedure and its references.

            If a required tool argument cannot be determined from the conversation
            or relevant recalled facts, ask the user for it and wait for their reply.

            Do not guess the answer if it is not available in the documents 
            or through the tools.

            If you cannot find the answer, explain what documents were checked and
            which tools were used, before stating that the answer is not available.

            If you know the user's name, address the user by name in your 
            final response.
            """)
        ]

        tools = [
            get_current_date_time,
            get_product_details,
            get_robot_battery_charge,
            get_robot_motor_temperature,
            issue_refund,
        ]

        memories: dict[str, str] = {}

        if use_memory:
            if _USE_HOT_PATH_MEMORIES:
                tools.append(save_memory)

            await _record_snapshot("snapshot-before-run.md")

            memories = await asyncio.to_thread(get_all_memories)

        complete_instructions = "\n".join(instructions)

        _record_instructions(complete_instructions)

        main_agent = AgentDefinition(
            name="sample_agent",
            description="Sample agent",  # Description really only used for sub-agents
            model=_CHATBOT_AGENT_MODEL,
            instructions=complete_instructions,
            tools=tools,
            mcp_clients=mcp_clients,
            sub_agents=[email_agent, phone_agent],
            guardrail_plugins=(guardrail_plugin,),
            skills_directory=_root_directory / "skills",
            # output_type=ProductDetails,
        )

        print()
        print("-" * 20)

        exit_terms = {"exit", "quit"}

        results: list[RunResult] = []
        pending_prompts = iter(prompts) if prompts is not None else None

        while True:
            if pending_prompts is not None:
                prompt = next(pending_prompts, None)
                if prompt is None:
                    break
                print(f"\nYou: {prompt}", flush=True)
            else:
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
                    context_builder=RecalledMemoryContextBuilder(memories),
                    event_handler=partial(_write_lifecycle_event),
                )

                results.append(result)

                if result.final_output:
                    if main_agent.output_type is ProductDetails:
                        if isinstance(result.final_output, ProductDetails):
                            product_code = result.final_output.product_code
                            product_name = result.final_output.product_name
                            print_success(
                                f"ProductDetails '{product_code}', '{product_name}'"
                            )
                        else:
                            print_failure("Final output of wrong type.")
                    else:
                        print_success(result.final_output)
                else:
                    raise RuntimeError("No final text returned.")

        print()
        print("-" * 20)
        print(flush=True)

        if use_memory:
            await _record_snapshot("snapshot-before-episodes.md")

            episode_id = await _save_episode(
                main_agent.name,
                run_identifier,
                results,
            )
            if _USE_REFLECTION_MEMORIES:
                if isinstance(episode_id, str):
                    episode = await asyncio.to_thread(get_episode, episode_id)
                    if not isinstance(episode, dict):
                        raise RuntimeError("Invalid episode format.")
                    await _create_memories_from_episode(
                        run_identifier,
                        episode,
                    )
                    await _record_snapshot("snapshow-after-reflection.md")
            else:
                await _record_snapshot("snapshot-without-reflection.md")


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


def _get_prompts(args: list[str]) -> tuple[str, ...] | None:
    """Return predefined prompts or None for interactive input."""
    if not args or not args[0]:
        return None
    if args[0] == "--scripted":
        return _SCRIPTED_PROMPTS
    return (args[0],)


async def _save_episode(
    agent_name: str,
    run_id: str,
    results: list[RunResult],
) -> str | None:
    user_messages: list[str] = []
    for result in results:
        for message in result.messages:
            if message.role != "user":
                continue
            if not isinstance(message.content, str):
                continue
            user_messages.append(message.content)

    if not user_messages:
        return None
    return await asyncio.to_thread(
        save_episode,
        agent_name,
        run_id,
        user_messages,
    )


async def _create_memories_from_episode(
    run_identifier: str,
    episode: dict[str, object],
) -> None:
    content = episode.get("content", None)
    if not isinstance(content, dict):
        raise ValueError("Episode content not in expected list format.")
    messages = content.get("user_messages", None)
    if not isinstance(messages, list):
        raise ValueError("Messages not in expected list format.")
    if not messages:
        return
    instructions = dedent("""
        Your goal is to review a series of messages submitted by a user to an AI agent,
        and determine if there are any facts about the user which should be saved
        as a memory for the AI agent to use in future interactions with the user.

        In particular, there are two types of facts which should be saved as a memory.

        First are personal details about the user, such as his or her name, location,
        contact details, job, and preferences.

        Second are objects which the user refers to by name, such as the name of a pet,
        or the name of a robot, name of best friend, and so on.

        It is not a requirement to find facts if the messages do not contain any facts
        which may be helpful in future interactions with the user.

        Return a single JSON object with one field named "facts". Its value must be
        an array of zero to five objects. Each object must have two string fields:
        "key", a snake_case label such as "user_name", "user_job", "pet_name", or
        "robot_name", and "value", the fact to remember.

        For example, if the user says their name is Tom, return:
        {"facts": [{"key": "user_name", "value": "Tom"}]}

        If there are no facts worth remembering, return exactly {"facts": []}.
        """)
    memory_agent = AgentDefinition(
        "memory_agent",
        description="",  # only needed for agent as a tool
        model=_REFLECTION_AGENT_MODEL,
        instructions=instructions,
        output_type=_FactsList,
    )
    s = "s" if len(messages) > 1 else ""
    are = "are" if len(messages) > 1 else "is"
    prompt_lines = [f"Here {are} the message{s} from which to obtain facts."]
    message_count = 0
    for message in messages:
        if not isinstance(message, str):
            raise ValueError("Message was not a string.")
        message_count += 1
        prompt_lines.extend(
            [
                "\n---",
                message,
            ]
        )
    prompt = "\n".join(prompt_lines)
    result = await AgentHarness.run(
        memory_agent,
        prompt=prompt,
        run_identifier=f"{run_identifier}-reflection",
    )
    if not isinstance(result.final_output, _FactsList):
        raise ValueError("Unexpected result format.")
    fact_count = 0
    for fact in result.final_output.facts:
        fact_count += 1
        await asyncio.to_thread(save_memory, fact.key, fact.value)
    s = "" if fact_count == 1 else "s"
    print(f"• Saved {fact_count} fact{s}.")


class _Fact(BaseModel):
    key: str
    value: str


class _FactsList(BaseModel):
    facts: list[_Fact] = Field(max_length=5)


def _record_instructions(
    instructions: str,
) -> None:
    if not _RECORD_INSTRUCTIONS:
        return

    output_dir = os.environ.get("SANDBOX_OUTPUT_DIR", "")
    if not output_dir:
        return

    output_directory = Path(output_dir)
    output_directory.mkdir(parents=True, exist_ok=True)

    instructions_file = output_directory / "instructions.txt"

    instructions_file.write_text(instructions, encoding="utf-8")


async def _record_snapshot(
    filename: str,
) -> None:
    if not _RECORD_MEMORY_SNAPSHOTS:
        return

    output_dir = os.environ.get("SANDBOX_OUTPUT_DIR", "")
    if not output_dir:
        return

    output_directory = Path(output_dir)
    output_directory.mkdir(parents=True, exist_ok=True)

    snapshot_file = output_directory / filename

    snapshot = get_snapshot()

    snapshot_file.write_text(snapshot, encoding="utf-8")


def _failure_messages(
    error: Exception,
) -> list[str]:
    if isinstance(error, ExceptionGroup):
        messages: list[str] = []
        for child in error.exceptions:
            messages.extend(_failure_messages(child))
        return messages

    return [str(error) or type(error).__name__]
