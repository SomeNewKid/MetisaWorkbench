"""Verify guard environment arguments without starting Docker or loading models."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from metisa_common.specification_helper import parse_specification
from metisa_sandbox._sandbox_models import ContainerCreationContext, SandboxContext
from metisa_sandbox.entity_guard_sidecar import entity_guard_manager
from metisa_sandbox.prompt_guard_sidecar import prompt_guard_manager


@pytest.mark.parametrize("configured", [True, False])
def test_guard_container_environs(
    configured: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network", "mcp_server", "prompt_guard", "entity_guard"]
        environs = ["LABEL=workload"]
    """
    if configured:
        toml += """
            [prompt_guard]
            environs = ["LABEL=${host:PROMPT_LABEL}"]
            [entity_guard]
            environs = ["LABEL=${host:ENTITY_LABEL}"]
        """
    specification = parse_specification(toml)
    monkeypatch.setenv("PROMPT_LABEL", "prompt")
    monkeypatch.setenv("ENTITY_LABEL", "entity")

    sandbox = Mock(spec=SandboxContext)
    sandbox.run_identifier = "test"
    sandbox.host_logs_path = tmp_path
    context = ContainerCreationContext()
    context.network_names = ["backend"]

    for manager, create, label in (
        (
            prompt_guard_manager,
            prompt_guard_manager.create_prompt_guard_container,
            "prompt",
        ),
        (
            entity_guard_manager,
            entity_guard_manager.create_entity_guard_container,
            "entity",
        ),
    ):
        with (
            patch.object(manager, "docker_image_exists", return_value=True),
            patch.object(
                manager, "create_staged_source_directory", return_value=tmp_path
            ),
            patch.object(Path, "is_dir", return_value=True),
            patch.object(manager, "create_docker_container") as docker_create,
        ):
            create(specification, sandbox, context)

        arguments = docker_create.call_args.args[0]
        environs = [
            arguments[index + 1]
            for index, argument in enumerate(arguments)
            if argument == "--env"
        ]
        expected = [f"LABEL={label}"] if configured else []
        assert environs == expected
