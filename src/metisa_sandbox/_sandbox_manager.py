"""Orchestrate and manage the Docker sandbox."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

from metisa_common.specification_models import (
    DEFAULT_MAX_OUTPUT_ENTRIES,
    DEFAULT_MAX_OUTPUT_MIB,
    DEFAULT_MAX_TURNS,
    DEFAULT_TIMEOUT_MINUTES,
    LimitsSpecification,
    MetisaSpecification,
    SidekickSpecification,
)
from metisa_common.terminal_helper import (
    FAILURE_INDICATOR,
    terminal_status,
)

from ._docker._docker_container import (
    inspect_docker_container,
    provision_container_secrets,
    start_attached_docker_container,
    start_docker_container,
    wait_until_container_running,
)
from ._docker._docker_network import (
    get_docker_container_ip_address,
)
from ._sandbox_container import (
    stop_and_remove_containers,
)
from ._sandbox_models import (
    ContainerCreationContext,
    SandboxContainer,
    SandboxContext,
    SandboxRequirements,
)
from ._sandbox_network import (
    create_sandbox_network,
    define_sandbox_network,
    remove_sandbox_networks,
)
from ._sandbox_workspace import (
    clean_up_run_directory,
    create_sandbox_context,
)
from ._utilities._identity_helper import (
    create_run_signing_key_pair,
    issue_run_token,
)
from ._utilities._trace_helper import (
    write_friendly_trace,
)
from ._utilities._usage_helper import (
    write_usage_cost,
)
from ._utilities._workspace_helper import (
    clean_up_secrets_files,
    clean_up_staged_sources,
)
from .agent_memory_sidecar.agent_memory_manager import (
    create_agent_memory_container,
    create_agent_memory_definition,
)
from .code_execution_sidecar.code_execution_manager import (
    create_code_execution_container,
    create_code_execution_definition,
)
from .docling_sidecar.docling_manager import (
    create_docling_container,
    create_docling_definition,
)
from .documents_sidecar.documents_manager import (
    create_documents_container,
    create_documents_definition,
)
from .embeddings_sidecar.embeddings_manager import (
    create_embeddings_container,
    create_embeddings_definition,
)
from .entity_guard_sidecar.entity_guard_manager import (
    create_entity_guard_container,
    create_entity_guard_definition,
)
from .haproxy_sidecar.haproxy_manager import (
    create_haproxy_container,
    create_haproxy_definition,
    verify_haproxy_configuration,
)
from .http_server_sidecar.http_server_manager import (
    create_http_server_container,
    create_http_server_definition,
)
from .jina_reader_sidecar.jina_reader_manager import (
    create_jina_reader_container,
    create_jina_reader_definition,
)
from .llm_broker_sidecar.llm_broker_manager import (
    create_llm_broker_container,
    create_llm_broker_definition,
)
from .llm_server_sidecar.llm_server_manager import (
    create_llm_server_container,
    create_llm_server_definition,
)
from .mcp_server_sidecar.mcp_server_manager import (
    create_mcp_server_container,
    create_mcp_server_definition,
)
from .metisa_container.metisa_container_manager import (
    create_metisa_workload_container,
    create_metisa_workload_definition,
)
from .otel_collector_sidecar.otel_collector_manager import (
    create_otel_collector_container,
    create_otel_collector_definition,
)
from .playwright_chromium_sidecar.playwright_chromium_manager import (
    create_playwright_chromium_container,
    create_playwright_chromium_definition,
)
from .postgres_sidecar.postgres_manager import (
    create_postgres_container,
    create_postgres_definition,
    initialize_postgres_schema,
)
from .prompt_guard_sidecar.prompt_guard_manager import (
    create_prompt_guard_container,
    create_prompt_guard_definition,
)
from .qdrant_sidecar.qdrant_manager import (
    create_qdrant_container,
    create_qdrant_definition,
)
from .sidekick_sidecar.sidekick_manager import (
    create_sidekick_container,
    create_sidekick_definition,
)
from .squid_proxy_sidecar.squid_proxy_manager import (
    create_squid_proxy_container,
    create_squid_proxy_definition,
)


def run_metisa_container_workload_in_sandbox(
    specification: MetisaSpecification,
    image_reference: str,
    workload_module: str,
    workload_args: tuple[str, ...],
    user_sid: str,
    *,
    workload_directory: Path | None = None,
) -> int:
    """Run the specified workload in a Docker sandbox."""
    sandbox_requirements = SandboxRequirements(specification)

    if not user_sid:
        raise RuntimeError("User SID is required.")

    sandbox_context: SandboxContext = create_sandbox_context()
    sc = sandbox_context

    workload_network = define_sandbox_network(
        "workload", sc.workload_network_name, True
    )
    backend_network = define_sandbox_network("backend", sc.backend_network_name, True)
    egress_network = define_sandbox_network("egress", sc.egress_network_name, False)

    all_networks = [
        workload_network,
        backend_network,
        egress_network,
    ]

    metisa_workload_container = create_metisa_workload_definition()
    squid_proxy_container = create_squid_proxy_definition()
    haproxy_container = create_haproxy_definition()
    mcp_server_container = create_mcp_server_definition()
    jina_reader_container = create_jina_reader_definition()
    code_execution_container = create_code_execution_definition()
    llm_broker_container = create_llm_broker_definition()
    prompt_guard_container = create_prompt_guard_definition()
    entity_guard_container = create_entity_guard_definition()
    docling_container = create_docling_definition()
    documents_container = create_documents_definition()
    qdrant_container = create_qdrant_definition()
    embeddings_container = create_embeddings_definition()
    otel_collector_container = create_otel_collector_definition()
    postgres_container = create_postgres_definition()
    agent_memory_container = create_agent_memory_definition()
    playwright_chromium_container = create_playwright_chromium_definition()
    http_server_container = create_http_server_definition()
    weather_sidekick_container = create_sidekick_definition("weather_sidekick")
    cinema_sidekick_container = create_sidekick_definition("cinema_sidekick")
    restaurant_sidekick_container = create_sidekick_definition("restaurant_sidekick")

    all_containers = [
        metisa_workload_container,
        squid_proxy_container,
        haproxy_container,
        mcp_server_container,
        jina_reader_container,
        code_execution_container,
        llm_broker_container,
        prompt_guard_container,
        entity_guard_container,
        docling_container,
        documents_container,
        qdrant_container,
        embeddings_container,
        otel_collector_container,
        postgres_container,
        agent_memory_container,
        playwright_chromium_container,
        http_server_container,
        weather_sidekick_container,
        cinema_sidekick_container,
        restaurant_sidekick_container,
    ]

    try:
        workload_tokens, public_key_pem = _create_workload_tokens(
            sandbox_requirements, user_sid, sc.run_identifier
        )

        if sandbox_requirements.is_workload_network_required:
            create_sandbox_network(workload_network)

        if sandbox_requirements.is_backend_network_required:
            create_sandbox_network(backend_network)

        if sandbox_requirements.is_egress_network_required:
            create_sandbox_network(egress_network)

            if sandbox_requirements.is_internet_access_required:
                _create_squid_proxy_container(
                    specification,
                    sandbox_requirements,
                    sandbox_context,
                    squid_proxy_container,
                )
                _start_docker_container(squid_proxy_container)

        if sandbox_requirements.is_llm_broker_required:
            _create_llm_broker_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                llm_broker_container,
                public_key_pem,
            )
            _start_docker_container(llm_broker_container)
            if llm_broker_container.secrets_key is not None:
                provision_container_secrets(
                    llm_broker_container.instance_name,
                    llm_broker_container.secrets_key,
                )

        if sandbox_requirements.is_llm_server_required and specification.llm_server:
            llm_server_containers = _create_llm_server_containers(
                specification,
                sandbox_context,
                squid_proxy_container,
            )
            all_containers.extend(llm_server_containers)
            _start_docker_containers(llm_server_containers)

        if sandbox_requirements.is_jina_reader_required:
            _create_jina_reader_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                jina_reader_container,
            )
            _start_docker_container(jina_reader_container)

        if sandbox_requirements.is_code_execution_required:
            _create_code_execution_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                code_execution_container,
            )
            _start_docker_container(code_execution_container)

        if sandbox_requirements.is_mcp_server_required:
            _create_mcp_server_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                mcp_server_container,
                public_key_pem,
            )
            _start_docker_container(mcp_server_container)
            mcp_server_container.network_ip_address = get_docker_container_ip_address(
                mcp_server_container.instance_name,
                sandbox_context.backend_network_name,
            )
            if mcp_server_container.secrets_key is not None:
                provision_container_secrets(
                    mcp_server_container.instance_name,
                    mcp_server_container.secrets_key,
                )

        if sandbox_requirements.is_docling_required:
            _create_docling_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                docling_container,
            )
            _start_docker_container(docling_container)

        if sandbox_requirements.is_documents_required:
            _create_documents_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                documents_container,
            )
            _start_docker_container(documents_container)

        if (
            sandbox_requirements.is_mcp_server_required
            or sandbox_requirements.is_llm_broker_required
        ):
            _create_prompt_guard_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                prompt_guard_container,
            )
            _start_docker_container(prompt_guard_container)

        if sandbox_requirements.is_mcp_server_required:
            _create_entity_guard_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                entity_guard_container,
            )
            _start_docker_container(entity_guard_container)

        if sandbox_requirements.is_localnet_access_required:
            _create_haproxy_container(
                specification,
                sandbox_requirements,
                sandbox_context,
                squid_proxy_container,
                mcp_server_container,
                haproxy_container,
            )
            _start_docker_container(haproxy_container)
            verify_haproxy_configuration(haproxy_container.instance_name)

        if sandbox_requirements.is_qdrant_required:
            _create_qdrant_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                qdrant_container,
            )
            _start_docker_container(qdrant_container)

        if sandbox_requirements.is_embeddings_required:
            _create_embeddings_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                embeddings_container,
            )
            _start_docker_container(embeddings_container)

        if sandbox_requirements.is_otel_collector_required:
            _create_otel_collector_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                otel_collector_container,
            )
            _start_docker_container(otel_collector_container)

        if sandbox_requirements.is_postgres_required:
            _create_postgres_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                postgres_container,
            )
            _start_docker_container(postgres_container)
            initialize_postgres_schema(postgres_container.instance_name)

        if sandbox_requirements.is_agent_memory_required:
            _create_agent_memory_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                agent_memory_container,
                public_key_pem,
            )
            _start_docker_container(agent_memory_container)
            if agent_memory_container.secrets_key is not None:
                provision_container_secrets(
                    agent_memory_container.instance_name,
                    agent_memory_container.secrets_key,
                )

        if sandbox_requirements.is_playwright_chromium_required:
            _create_playwright_chromium_container(
                specification,
                sandbox_requirements,
                sandbox_context,
                squid_proxy_container,
                playwright_chromium_container,
            )
            _start_docker_container(playwright_chromium_container)

        if sandbox_requirements.is_http_server_required:
            _create_http_server_container(
                specification,
                sandbox_requirements,
                sandbox_context,
                squid_proxy_container,
                http_server_container,
            )
            _start_docker_container(http_server_container)

        sidekicks = (
            (
                sandbox_requirements.is_weather_sidekick_required,
                "weather_sidekick",
                specification.weather_sidekick,
                weather_sidekick_container,
            ),
            (
                sandbox_requirements.is_cinema_sidekick_required,
                "cinema_sidekick",
                specification.cinema_sidekick,
                cinema_sidekick_container,
            ),
            (
                sandbox_requirements.is_restaurant_sidekick_required,
                "restaurant_sidekick",
                specification.restaurant_sidekick,
                restaurant_sidekick_container,
            ),
        )
        for required, name, sidekick_specification, container in sidekicks:
            if not required:
                continue
            _create_sidekick_container(
                specification,
                sandbox_context,
                squid_proxy_container,
                name,
                sidekick_specification,
                container,
                user_sid,
                workload_tokens,
            )
            _start_docker_container(container)
            if container.secrets_key is not None:
                provision_container_secrets(
                    container.instance_name,
                    container.secrets_key,
                )

        _create_metisa_workload_container(
            specification,
            image_reference,
            workload_module,
            workload_args,
            sandbox_requirements,
            sandbox_context,
            squid_proxy_container,
            metisa_workload_container,
            user_sid,
            workload_tokens,
            workload_directory=workload_directory,
        )

        workload_container_name = metisa_workload_container.instance_name

        process = start_attached_docker_container(
            workload_container_name, interactive=sandbox_requirements.is_interactive
        )

        wait_until_container_running(workload_container_name)

        metisa_workload_container.set_started()

        if metisa_workload_container.secrets_key is None:
            raise RuntimeError("Workload secrets key is missing.")

        provision_container_secrets(
            workload_container_name,
            metisa_workload_container.secrets_key,
        )

        limits = specification.limits
        if limits is None:
            limits = LimitsSpecification(
                timeout_minutes=DEFAULT_TIMEOUT_MINUTES,
                max_output_mib=DEFAULT_MAX_OUTPUT_MIB,
                max_output_entries=DEFAULT_MAX_OUTPUT_ENTRIES,
                max_turns=DEFAULT_MAX_TURNS,
            )

        return _wait_for_workload(
            process,
            sandbox_context.host_output_path,
            limits,
        )

    finally:
        if sandbox_context is not None:
            try:
                cleanup_errors: list[str] = []
                total_cost: float | None = None

                stop_and_remove_containers(
                    sandbox_context,
                    cleanup_errors,
                    all_containers,
                )

                telemetry_directory = sandbox_context.host_logs_path / "telemetry"
                try:
                    write_friendly_trace(telemetry_directory)
                except Exception as error:
                    cleanup_errors.append(
                        f"Could not write telemetry/friendly.txt: {error}"
                    )

                if sandbox_requirements.is_llm_broker_required:
                    llm_broker_directory = (
                        sandbox_context.host_logs_path / "llm-broker" / "usages"
                    )
                    try:
                        total_cost = write_usage_cost(llm_broker_directory)
                    except Exception as error:
                        cleanup_errors.append(
                            f"Could not write llm-broker/total.txt: {error}"
                        )

                remove_sandbox_networks(
                    all_networks,
                    cleanup_errors,
                )

                for cleanup_error in cleanup_errors:
                    print(f"{FAILURE_INDICATOR} {cleanup_error}", file=sys.stderr)

                if total_cost is not None:
                    print(f"✔ Estimated cost: ${total_cost:.4f}", flush=True)

            finally:
                clean_up_run_directory(
                    sandbox_context.host_output_path,
                    sandbox_context.host_logs_path,
                    sandbox_context.host_scratch_path,
                )

                clean_up_secrets_files(all_containers)
                clean_up_staged_sources(all_containers)


def _wait_for_workload(
    process: subprocess.Popen[str],
    output_path: Path,
    limits: LimitsSpecification,
) -> int:
    timeout_minutes = limits.timeout_minutes
    timeout_seconds = timeout_minutes * 60
    interval_seconds = 1
    deadline = time.monotonic() + timeout_seconds
    max_output_bytes = limits.max_output_mib * 1024 * 1024

    while True:
        remaining_seconds = deadline - time.monotonic()
        if remaining_seconds <= 0:
            raise TimeoutError(
                f"Workload exceeded its {timeout_minutes}-minute timeout."
            )

        try:
            exit_code = process.wait(timeout=min(interval_seconds, remaining_seconds))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                continue
            exit_code = None

        _check_output_limits(
            output_path,
            max_bytes=max_output_bytes,
            max_entries=limits.max_output_entries,
        )

        if exit_code is not None:
            return exit_code


def _check_output_limits(
    output_path: Path,
    *,
    max_bytes: int,
    max_entries: int,
) -> None:
    pending_directories = [output_path]
    entry_count = 0
    total_bytes = 0

    while pending_directories:
        directory = pending_directories.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        metadata = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue

                    entry_count += 1
                    if entry_count > max_entries:
                        raise RuntimeError(
                            f"Workload output exceeded {max_entries} entries."
                        )

                    attributes = getattr(metadata, "st_file_attributes", 0)
                    is_reparse_point = attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    if is_reparse_point or stat.S_ISLNK(metadata.st_mode):
                        continue

                    if stat.S_ISDIR(metadata.st_mode):
                        pending_directories.append(Path(entry.path))
                    elif stat.S_ISREG(metadata.st_mode):
                        total_bytes += metadata.st_size
                        if total_bytes > max_bytes:
                            raise RuntimeError(
                                f"Workload output exceeded {max_bytes:,} bytes "
                                f"({total_bytes:,} bytes observed)."
                            )

        except (FileNotFoundError, NotADirectoryError):
            if directory == output_path:
                raise


def _create_workload_tokens(
    sandbox_requirements: SandboxRequirements,
    user_sid: str,
    run_identifier: str,
) -> tuple[dict[str, str], bytes]:
    workload_tokens: dict[str, str] = {}

    private_key, public_key_pem = create_run_signing_key_pair()

    token_lifetime = timedelta(hours=1)

    if sandbox_requirements.is_mcp_server_required:
        mcp_server_token = issue_run_token(
            private_key=private_key,
            user_sid=user_sid,
            run_identifier=run_identifier,
            audience="metisa-mcp-server",
            lifetime=token_lifetime,
        )
        workload_tokens["METISA_MCP_SERVER_TOKEN"] = mcp_server_token

    if sandbox_requirements.is_llm_broker_required:
        llm_broker_token = issue_run_token(
            private_key=private_key,
            user_sid=user_sid,
            run_identifier=run_identifier,
            audience="metisa-llm-broker",
            lifetime=token_lifetime,
        )
        workload_tokens["METISA_LLM_BROKER_TOKEN"] = llm_broker_token

    if sandbox_requirements.is_agent_memory_required:
        agent_memory_token = issue_run_token(
            private_key=private_key,
            user_sid=user_sid,
            run_identifier=run_identifier,
            audience="metisa-agent-memory",
            lifetime=token_lifetime,
        )
        workload_tokens["METISA_AGENT_MEMORY_TOKEN"] = agent_memory_token

    return workload_tokens, public_key_pem


def _start_docker_containers(
    containers: list[SandboxContainer],
) -> None:
    for container in containers:
        _start_docker_container(container)


def _start_docker_container(
    container: SandboxContainer,
) -> None:
    container_title = container.title.replace("_", " ").capitalize()
    with terminal_status(
        running=f"Starting {container_title} container.",
        success=f"Started {container_title} container.",
        failure=f"Could not start {container_title} container.",
    ):
        start_docker_container(container.instance_name)
        started_successfully = inspect_docker_container(container.instance_name)
        if not started_successfully:
            error = f"Docker container '{container.title}' failed to start."
            raise RuntimeError(error)
        container.set_started()


def _create_metisa_workload_container(
    specification: MetisaSpecification,
    image_reference: str,
    workload_module: str,
    workload_args: tuple[str, ...],
    sandbox_requirements: SandboxRequirements,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    metisa_workload_container: SandboxContainer,
    user_sid: str,
    workload_tokens: dict[str, str],
    *,
    workload_directory: Path | None = None,
) -> None:
    with terminal_status(
        running="Creating Metisa Workload container.",
        success="Created Metisa Workload container.",
        failure="Could not create Metisa Workload container.",
    ):
        metisa_workload_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.workload_network_name,
            ],
        )
        use_squid_proxy = _workload_container_needs_squid_proxy(sandbox_requirements)
        metisa_settings = metisa_workload_creation_context.settings
        metisa_settings["image_reference"] = image_reference
        metisa_settings["workload_module"] = workload_module
        metisa_settings["workload_args"] = workload_args
        metisa_settings["workload_directory"] = workload_directory
        metisa_settings["use_squid_proxy"] = use_squid_proxy
        metisa_settings["is_network_required"] = (
            sandbox_requirements.is_workload_network_required
        )

        metisa_workload_creation = create_metisa_workload_container(
            specification,
            sandbox_context,
            metisa_workload_creation_context,
            user_sid=user_sid,
            workload_tokens=workload_tokens,
        )
        metisa_workload_container.set_created(metisa_workload_creation)


def _create_haproxy_container(
    specification: MetisaSpecification,
    sandbox_requirements: SandboxRequirements,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    mcp_server_container: SandboxContainer,
    haproxy_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating HAProxy container...",
        success="Created HAProxy container.",
        failure="Could not create HAProxy container.",
    ):
        haproxy_target_network_name = (
            sandbox_context.backend_network_name
            if sandbox_requirements.is_backend_network_required
            else sandbox_context.workload_network_name
        )
        haproxy_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.egress_network_name,
                haproxy_target_network_name,
            ],
        )
        mcp_server_ip = mcp_server_container.network_ip_address
        haproxy_creation_context.mcp_server_ip_address = mcp_server_ip

        haproxy_creation = create_haproxy_container(
            specification,
            sandbox_context,
            haproxy_creation_context,
        )
        haproxy_container.set_created(haproxy_creation)


def _create_prompt_guard_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    prompt_guard_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Prompt Guard container...",
        success="Created Prompt Guard container.",
        failure="Could not create Prompt Guard container.",
    ):
        prompt_guard_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        prompt_guard_creation = create_prompt_guard_container(
            specification, sandbox_context, prompt_guard_creation_context
        )
        prompt_guard_container.set_created(prompt_guard_creation)


def _create_entity_guard_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    entity_guard_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Entity Guard container...",
        success="Created Entity Guard container.",
        failure="Could not create Entity Guard container.",
    ):
        entity_guard_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        entity_guard_creation = create_entity_guard_container(
            specification, sandbox_context, entity_guard_creation_context
        )
        entity_guard_container.set_created(entity_guard_creation)


def _create_mcp_server_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    mcp_server_container: SandboxContainer,
    public_key_pem: bytes,
) -> None:
    with terminal_status(
        running="Creating MCP Server container...",
        success="Created MCP Server container.",
        failure="Could not create MCP Server container.",
    ):
        mcp_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.workload_network_name,
                sandbox_context.backend_network_name,
            ],
        )
        mcp_server_creation = create_mcp_server_container(
            specification,
            sandbox_context,
            mcp_creation_context,
            public_key_pem,
        )
        mcp_server_container.set_created(mcp_server_creation)


def _create_code_execution_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    code_execution_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Code Execution container...",
        success="Created Code Execution container.",
        failure="Could not create Code Execution container.",
    ):
        code_execution_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        code_execution_creation = create_code_execution_container(
            specification, sandbox_context, code_execution_creation_context
        )
        code_execution_container.set_created(code_execution_creation)


def _create_jina_reader_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    jina_reader_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Jina Reader container...",
        success="Created Jina Reader container.",
        failure="Could not create Jina Reader container.",
    ):
        jina_reader_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        jina_reader_creation = create_jina_reader_container(
            specification, sandbox_context, jina_reader_creation_context
        )
        jina_reader_container.set_created(jina_reader_creation)


def _create_docling_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    docling_container: SandboxContainer,
) -> None:
    if not specification.docling:
        raise RuntimeError("Docling specification must be provided.")
    embedding_model = specification.docling.embedding_model
    if not embedding_model:
        error = "Embedding model must be specified for the Docling container."
        raise RuntimeError(error)

    with terminal_status(
        running="Creating Docling container...",
        success="Created Docling container.",
        failure="Could not create Docling container.",
    ):
        docling_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        docling_creation_context.settings["embedding_model"] = embedding_model
        docling_creation = create_docling_container(
            specification, sandbox_context, docling_creation_context
        )
        docling_container.set_created(docling_creation)


def _create_documents_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    documents_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Documents container...",
        success="Created Documents container.",
        failure="Could not create Documents container.",
    ):
        documents_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        documents_creation = create_documents_container(
            specification, sandbox_context, documents_creation_context
        )
        documents_container.set_created(documents_creation)


def _create_qdrant_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    qdrant_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Qdrant container...",
        success="Created Qdrant container.",
        failure="Could not create Qdrant container.",
    ):
        qdrant_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        qdrant_creation = create_qdrant_container(
            specification, sandbox_context, qdrant_creation_context
        )
        qdrant_container.set_created(qdrant_creation)


def _create_llm_server_containers(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
) -> list[SandboxContainer]:
    assert specification.llm_server is not None
    created_containers = []
    for llm_model in specification.llm_server.models:
        with terminal_status(
            running=f"Creating LLM ({llm_model.alias}) container...",
            success=f"Created LLM ({llm_model.alias}) container.",
            failure=f"Could not create LLM ({llm_model.alias}) container.",
        ):
            llm_alias = llm_model.alias
            llm_model_container = create_llm_server_definition(llm_alias)
            created_containers.append(llm_model_container)

            llm_server_creation_context = _create_creation_context(
                squid_proxy_container=squid_proxy_container,
                network_names=[
                    sandbox_context.backend_network_name,
                ],
            )
            llm_server_creation_context.settings["llm_model"] = llm_model

            llm_server_creation = create_llm_server_container(
                specification, sandbox_context, llm_server_creation_context
            )
            llm_model_container.set_created(llm_server_creation)
    return created_containers


def _create_llm_broker_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    llm_broker_container: SandboxContainer,
    public_key_pem: bytes,
) -> None:
    with terminal_status(
        running="Creating LLM Broker container...",
        success="Created LLM Broker container.",
        failure="Could not create LLM Broker container.",
    ):
        llm_broker_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
                sandbox_context.workload_network_name,
            ],
        )
        llm_broker_creation = create_llm_broker_container(
            specification,
            sandbox_context,
            llm_broker_creation_context,
            public_key_pem,
        )
        llm_broker_container.set_created(llm_broker_creation)


def _create_squid_proxy_container(
    specification: MetisaSpecification,
    sandbox_requirements: SandboxRequirements,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Squid Proxy container...",
        success="Created Squid Proxy container.",
        failure="Could not create Squid Proxy container.",
    ):
        squid_proxy_networks = [sandbox_context.egress_network_name]
        if sandbox_requirements.is_backend_network_required:
            squid_proxy_networks.append(sandbox_context.backend_network_name)
        if (
            _workload_container_needs_squid_proxy(sandbox_requirements)
            or not sandbox_requirements.is_backend_network_required
        ):
            squid_proxy_networks.append(sandbox_context.workload_network_name)

        squid_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=squid_proxy_networks,
        )
        squid_proxy_creation = create_squid_proxy_container(
            specification, sandbox_context, squid_creation_context
        )
        squid_proxy_container.set_created(squid_proxy_creation)


def _create_embeddings_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    embeddings_container: SandboxContainer,
) -> None:
    if not specification.docling:
        raise RuntimeError("Docling specification must be provided.")
    embedding_model = specification.docling.embedding_model
    if not embedding_model:
        error = "Embedding model must be specified for the Docling container."
        raise RuntimeError(error)

    with terminal_status(
        running="Creating Embeddings container...",
        success="Created Embeddings container.",
        failure="Could not create Embeddings container.",
    ):
        embeddings_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        embeddings_creation_context.settings["embedding_model"] = embedding_model
        embeddings_creation = create_embeddings_container(
            specification, sandbox_context, embeddings_creation_context
        )
        embeddings_container.set_created(embeddings_creation)


def _create_otel_collector_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    otel_collector_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating OpenTelemetry Collector container...",
        success="Created OpenTelemetry Collector container.",
        failure="Could not create OpenTelemetry Collector container.",
    ):
        otel_collector_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.workload_network_name,
                sandbox_context.backend_network_name,
            ],
        )
        otel_collector_creation = create_otel_collector_container(
            specification, sandbox_context, otel_collector_creation_context
        )
        otel_collector_container.set_created(otel_collector_creation)


def _create_postgres_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    postgres_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Postgres container...",
        success="Created Postgres container.",
        failure="Could not create Postgres container.",
    ):
        postgres_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.backend_network_name,
            ],
        )
        postgres_creation = create_postgres_container(
            specification, sandbox_context, postgres_creation_context
        )
        postgres_container.set_created(postgres_creation)


def _create_agent_memory_container(
    specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    agent_memory_container: SandboxContainer,
    public_key_pem: bytes,
) -> None:
    with terminal_status(
        running="Creating Agent Memory container...",
        success="Created Agent Memory container.",
        failure="Could not create Agent Memory container.",
    ):
        agent_memory_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=[
                sandbox_context.workload_network_name,
                sandbox_context.backend_network_name,
            ],
        )
        agent_memory_creation = create_agent_memory_container(
            specification,
            sandbox_context,
            agent_memory_creation_context,
            public_key_pem,
        )
        agent_memory_container.set_created(agent_memory_creation)


def _create_playwright_chromium_container(
    specification: MetisaSpecification,
    sandbox_requirements: SandboxRequirements,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    playwright_chromium_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating Playwright Chromium container...",
        success="Created Playwright Chromium container.",
        failure="Could not create Playwright Chromium container.",
    ):
        network_names = [sandbox_context.workload_network_name]
        playwright_chromium_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=network_names,
        )
        playwright_chromium_creation = create_playwright_chromium_container(
            specification, sandbox_context, playwright_chromium_creation_context
        )
        playwright_chromium_container.set_created(playwright_chromium_creation)


def _create_http_server_container(
    specification: MetisaSpecification,
    sandbox_requirements: SandboxRequirements,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    http_server_container: SandboxContainer,
) -> None:
    with terminal_status(
        running="Creating HTTP Server container...",
        success="Created HTTP Server container.",
        failure="Could not create HTTP Server container.",
    ):
        network_names = [sandbox_context.workload_network_name]
        http_server_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=network_names,
        )
        http_server_creation = create_http_server_container(
            specification, sandbox_context, http_server_creation_context
        )
        http_server_container.set_created(http_server_creation)


def _create_sidekick_container(
    metisa_specification: MetisaSpecification,
    sandbox_context: SandboxContext,
    squid_proxy_container: SandboxContainer,
    sidekick_name: str,
    sidekick_specification: SidekickSpecification | None,
    sidekick_container: SandboxContainer,
    user_sid: str,
    workload_tokens: dict[str, str],
) -> None:
    print_name = sidekick_name.replace("_", " ").capitalize()
    with terminal_status(
        running=f"Creating {print_name} container...",
        success=f"Created {print_name} container.",
        failure=f"Could not create {print_name} container.",
    ):
        network_names = [sandbox_context.workload_network_name]
        sidekick_container_creation_context = _create_creation_context(
            squid_proxy_container=squid_proxy_container,
            network_names=network_names,
        )
        sidekick_container_creation = create_sidekick_container(
            metisa_specification,
            sidekick_name,
            sidekick_specification,
            sandbox_context,
            sidekick_container_creation_context,
            user_sid=user_sid,
            workload_tokens=workload_tokens,
        )
        sidekick_container.set_created(sidekick_container_creation)


def _create_creation_context(
    *,
    squid_proxy_container: SandboxContainer,
    network_names: list[str],
) -> ContainerCreationContext:
    container_creation_context = ContainerCreationContext()
    container_creation_context.squid_proxy_url = squid_proxy_container.network_url
    container_creation_context.network_names = network_names
    return container_creation_context


def _workload_container_needs_squid_proxy(
    sandbox_requirements: SandboxRequirements,
) -> bool:
    return (
        sandbox_requirements.is_internet_access_required
        and not sandbox_requirements.is_llm_broker_required
    )
