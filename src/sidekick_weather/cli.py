"""Command-line interface for the application."""

from __future__ import annotations

import asyncio
import os
import sys

from ._helper import print_failure, print_success
from .agent import answer_weather


def main(
    argv: list[str] | None = None,
) -> int:
    """Run the sample agent workload."""
    run_id = os.getenv("METISA_RUN_ID")
    if not run_id:
        raise RuntimeError("METISA_RUN_ID environment variable is not set.")

    prompt = _get_first_argument(argv)
    if prompt is None or not prompt.strip():
        raise RuntimeError("No prompt was provied")

    answer = asyncio.run(
        answer_weather(
            prompt=prompt,
            run_identifier=run_id,
        )
    )
    if not answer:
        print_failure("No answer received.")
        return 1

    if not isinstance(answer, str):
        print_failure(f"Answer of unexpected type: {type(answer).__name__}")
        return 1

    if not answer.strip():
        print_failure("Empty answer received.")
        return 1

    print_success(answer)
    return 0


def _get_first_argument(
    argv: list[str] | None = None,
) -> str | None:
    """Get the first command-line argument, or an empty string if none are provided."""
    args = sys.argv[1:] if argv is None else argv
    if not args:
        return None

    return args[0]
