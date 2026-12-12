"""Manage an Agent Sidekick sidecar."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from metisa_common.secrets_helper import SECRETS_DIRECTORY
from metisa_common.specification_helper import (
    generate_image_tag,
    get_workload_specification_path,
    load_specification,
    resolve_environs,
    resolve_secrets,
)
from metisa_common.specification_models import (
    MetisaSpecification,
    SidekickSpecification,
)

from .._docker._docker_container import (
    create_docker_container,
)
from .._docker._docker_hardening import (
    harden_docker_container,
)
from .._docker._docker_image import (
    build_docker_image,
    docker_image_exists,
)
from .._sandbox_models import (
    ContainerCreationContext,
    ContainerCreationResult,
    SandboxContainer,
    SandboxContext,
)
from .._utilities._secrets_helper import (
    create_secrets_file,
)
from ._sidekick_workspace import (
    create_staged_source_directory,
)

_IMAGE_FORMAT_VERSION = 1
_SIDEKICK_IMAGE_PREFIX = "metisa-"
_SIDEKICK_NETWORK_PREFIX = "metisa-"
_GUEST_SOURCE_DIR = "/sandbox-source"
_GUEST_PYTHON_VENV = "/opt/metisa-venv"


def create_sidekick_definition(
    sidekick_name: str,
) -> SandboxContainer:
    """Return the definition of the Agent Sidekick container."""
    return SandboxContainer(
        sidekick_name.replace("_", " "),
        sidekick_name,
        log_folder=sidekick_name,
        log_files=[],
    )


def create_sidekick_container(
    metisa_specification: MetisaSpecification,
    sidekick_name: str,
    sidekick_specification: SidekickSpecification | None,
    sandbox_context: SandboxContext,
    container_creation_context: ContainerCreationContext,
    *,
    user_sid: str,
    workload_tokens: dict[str, str],
) -> ContainerCreationResult:
    """Create the Agent Sidekick container and connect it to the Docker network."""
    if sidekick_specification is None:
        raise RuntimeError(f"Metisa specification has no [{sidekick_name}] section.")

    sidekick_module_name = sidekick_specification.module_name

    image_name = _ensure_sidekick_image_exists(
        metisa_specification,
        sidekick_specification,
        sidekick_name,
        sidekick_module_name,
    )
    container_name = _create_sidekick_container_name(
        sidekick_name,
        sandbox_context.run_identifier,
    )

    if not container_creation_context.network_names:
        raise RuntimeError("No network specified for the Agent Sidekick container.")
    network_name = container_creation_context.network_names[0]

    staged_source_path = create_staged_source_directory(
        sandbox_context, sidekick_module_name
    )

    alias_suffix = sidekick_name.replace("_", "-")
    sidekick_alias = f"{_SIDEKICK_NETWORK_PREFIX}{alias_suffix}"

    environs: list[str] = []

    arguments = [
        "--name",
        container_name,
        "--network",
        network_name,
        "--network-alias",
        sidekick_alias,
    ]

    # Mount the necessary volumes.
    arguments.extend(
        [
            "--volume",
            f"{staged_source_path}:{_GUEST_SOURCE_DIR}:ro",
        ]
    )

    # Mount temporary (in memory) filesystems.
    arguments.extend(
        [
            "--tmpfs",
            "/tmp:rw,size=16m,nosuid,nodev,noexec",
            "--tmpfs",
            (
                f"{SECRETS_DIRECTORY.as_posix()}:"
                "rw,size=64k,nosuid,nodev,noexec,"
                "uid=10012,gid=10012,mode=0700"
            ),
        ]
    )

    # Set the working directory for the container.
    arguments.extend(
        [
            "--workdir",
            _GUEST_SOURCE_DIR,
        ]
    )

    # Handle the secrets for the container
    secrets = resolve_secrets(sidekick_specification.secrets)

    reserved_names = {
        "METISA_MCP_SERVER_TOKEN",
        "METISA_LLM_BROKER_TOKEN",
        "METISA_AGENT_MEMORY_TOKEN",
    }
    conflicting_names = reserved_names.intersection(secrets)
    if conflicting_names:
        names = ", ".join(sorted(conflicting_names))
        raise ValueError(f"Workload secrets use reserved names: {names}")

    secrets.update(workload_tokens)

    secrets_file, secrets_key = create_secrets_file(staged_source_path, secrets)

    # Get environment variables
    if sidekick_specification is not None:
        resolved_environs = resolve_environs(sidekick_specification.environs)
        environs.extend(resolved_environs)

    environs.append(f"METISA_RUN_ID={sandbox_context.run_identifier}")
    environs.append(f"METISA_USER_SID={user_sid}")

    # Harden the container
    harden_docker_container(
        arguments=arguments,
        environs=environs,
        username="elephant",
        number_of_files=256,
    )

    # The image name must be specified last in the arguments list.
    arguments.extend(
        [
            image_name,
        ]
    )

    # The command to execute within the container.
    arguments.extend(
        [
            f"{_GUEST_PYTHON_VENV}/bin/python",
            "-I",  # Run the Python interpreter in isolated, no-bytecode mode
            "-B",  # Don't write .pyc files on import
            "-u",  # makes stdout and stderr unbuffered
            "-m",
            f"{sidekick_module_name}.server",
        ]
    )

    create_docker_container(arguments)

    return ContainerCreationResult(
        container_name,
        staged_source=staged_source_path,
        secrets_file=secrets_file,
        secrets_key=secrets_key,
    )


def _ensure_sidekick_image_exists(
    metisa_specification: MetisaSpecification,
    sidekick_specification: SidekickSpecification,
    sidekick_name: str,
    sidekick_module_name: str,
) -> str:
    sidekick_toml = get_workload_specification_path(sidekick_module_name)
    if not sidekick_toml.is_file():
        raise RuntimeError(f"Metisa TOML for {sidekick_name} not found.")

    sidekick_config = load_specification(sidekick_toml)

    dependencies = sorted(sidekick_config.dependencies)

    image_tag = _generate_image_tag(
        metisa_specification,
        sidekick_specification,
        dependencies,
    )
    image_reference = f"{_SIDEKICK_IMAGE_PREFIX}{sidekick_name}:{image_tag}"
    if not docker_image_exists(image_reference):
        _create_sidekick_image(metisa_specification, image_reference, dependencies)
    return image_reference


def _create_sidekick_container_name(
    sidekick_name: str,
    run_identifier: str,
) -> str:
    return f"{sidekick_name}-{run_identifier}"


def _create_sidekick_image(
    specification: MetisaSpecification,
    image_reference: str,
    dependencies: list[str],
) -> None:
    dockerfile_location = _get_dockerfile_location()
    build_context_path = dockerfile_location.parent

    temporary_dir = tempfile.mkdtemp()

    requirements_txt = Path(temporary_dir) / "requirements.txt"
    with requirements_txt.open("w", encoding="utf") as file:
        for dependency in dependencies:
            file.write(f"{dependency}\n")

    try:
        build_docker_image(
            image_reference=image_reference,
            dockerfile_path=dockerfile_location,
            build_context_path=build_context_path,
            named_build_contexts={"temporary_dir": Path(temporary_dir)},
        )
    finally:
        shutil.rmtree(temporary_dir)


def _get_dockerfile_location() -> Path:
    dockerfile_location = Path(__file__).with_name("dockerfile")
    if not dockerfile_location.exists():
        raise RuntimeError("Dockerfile is not available.")
    return dockerfile_location


def _generate_image_tag(
    specification: MetisaSpecification,
    sidekick_specification: SidekickSpecification | None,
    dependencies: list[str],
) -> str:
    if sidekick_specification is None:
        raise RuntimeError("Specification did not contain an [sidekick] table.")
    hash = generate_image_tag(dependencies)
    return f"{_IMAGE_FORMAT_VERSION}-{hash}"
