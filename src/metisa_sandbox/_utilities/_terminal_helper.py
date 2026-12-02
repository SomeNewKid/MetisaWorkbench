"""Provides utility methods for working with the Terminal."""

from __future__ import annotations

import msvcrt
from keyword import iskeyword
from pathlib import Path

_USAGE = (
    "Usage: python -m metisa_sandbox <workload_module> [workload_args ...]\n"
    "       python -m metisa_sandbox --workload-dir "
    "<package_directory> [workload_args ...]"
)

_RESERVED_WORKLOAD_NAMES = frozenset(
    {
        "metisa_common",
        "metisa_harness",
        "metisa_landlock",
        "metisa_probes",
        "metisa_runner",
    }
)


def get_user_approval(
    question: str,
) -> bool:
    """Prompt the user with a yes/no question and return True if the answer is 'y'."""
    print(f"{question} ", end="", flush=True)
    key = msvcrt.getwch()
    if key.lower() == "y":
        print("Y")
        return True
    print("N")
    return False


def print_info(
    message: str,
) -> None:
    """Print an informational message to the terminal."""
    print(f"{message}")


def print_warning(
    message: str,
) -> None:
    """Print a warning message to the terminal."""
    print(f"[WARN] {message}")


def print_error(
    message: str,
) -> None:
    """Print an error message to the terminal."""
    print(f"[ERROR] {message}")


def parse_workload_args(
    args: list[str],
) -> tuple[str, Path | None, tuple[str, ...]]:
    """Parse workload arguments from the command-line arguments."""
    if not args or not args[0]:
        raise ValueError(_USAGE)

    if args[0] != "--workload-dir":
        return args[0], None, tuple(args[1:])

    if len(args) < 2 or not args[1]:
        raise ValueError(f"--workload-dir requires a package directory.\n{_USAGE}")

    workload_directory = _validate_workload_directory(Path(args[1]))
    return workload_directory.name, workload_directory, tuple(args[2:])


def _validate_workload_directory(directory: Path) -> Path:
    directory = directory.resolve(strict=True)
    if not directory.is_dir():
        raise ValueError(f"Workload path must be a directory: {directory}")

    module_name = directory.name
    if not module_name.isidentifier() or iskeyword(module_name):
        raise ValueError(
            f"Workload directory name must be a valid Python package name: "
            f"{module_name!r}"
        )

    if module_name.casefold() in _RESERVED_WORKLOAD_NAMES:
        raise ValueError(f"Workload package name is reserved: {module_name!r}")

    for filename in ("__init__.py", "__main__.py", "metisa.toml"):
        required_file = directory / filename
        if required_file.is_symlink() or not required_file.is_file():
            raise ValueError(f"Workload requires a regular file: {required_file}")

    return directory
