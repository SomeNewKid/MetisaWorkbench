"""Manages the host filesystem state for the Agent Sidecar container."""

from __future__ import annotations

from pathlib import Path

from .._sandbox_models import SandboxContext
from .._utilities._workspace_helper import copy_directories_into_staged

_COMMON_MODULE_NAME = "metisa_common"
_HARNESS_MDULE_NAME = "metisa_harness"
_SIDEKICK_SERVER_MODULE = "metisa_sidekick"


def create_staged_source_directory(
    sandbox_context: SandboxContext,
    sidekick_module_name: str,
) -> Path:
    """Create a staged source directory for the sandbox context."""
    local_source_path = Path.cwd() / "src"
    staged_source_path = (
        sandbox_context.host_run_path / f"{sidekick_module_name}_source"
    )
    staged_source_path.mkdir(parents=True, exist_ok=False)

    copy_directories_into_staged(
        local_source_path,
        staged_source_path,
        [
            _COMMON_MODULE_NAME,
            _HARNESS_MDULE_NAME,
            _SIDEKICK_SERVER_MODULE,
            sidekick_module_name,
        ],
    )

    return staged_source_path
