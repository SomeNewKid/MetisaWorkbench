"""Utility functions for the sidekick agent."""

from __future__ import annotations

from metisa_common.terminal_helper import strip_terminal_controls

_RESET = "\033[0m"
_GREEN = "\033[32m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_GREY = "\033[38;5;244m"


def print_message(*args: object) -> None:
    """Print a message."""
    print(*args, flush=True)


def print_success(*args: object) -> None:
    """Print a success message."""
    _print_colored(_GREEN, "✓ ", *args)


def print_failure(*args: object) -> None:
    """Print a failure message."""
    _print_colored(_RED, "x ", *args)


def print_disabled(*args: object) -> None:
    """Print a skipped message."""
    _print_colored(_GREY, *args)


def print_caution(*args: object) -> None:
    """Print a caution message."""
    _print_colored(_YELLOW, *args)


def _print_colored(color: str, *args: object) -> None:
    colored_args = [
        f"{color}{strip_terminal_controls(str(arg))}{_RESET}" for arg in args
    ]
    print(*colored_args, flush=True)
