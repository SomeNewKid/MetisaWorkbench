"""Utility functions for working with the terminal."""

from __future__ import annotations

import re
import shutil
import string
import sys
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import TextIO

SUCCESS_INDICATOR = "✔"
FAILURE_INDICATOR = "x"

_SPINNER_FRAMES = tuple("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")
_SPINNER_INTERVAL_SECONDS = 0.1

_TERMINAL_SEQUENCES = re.compile(
    # OSC, including terminal hyperlinks and title changes.
    r"(?:\x1b\]|\x9d)[^\x07\x1b\x90\x98\x9c-\x9f]*(?:\x07|\x1b\\|\x9c)"
    # Other terminated control strings.
    r"|(?:\x1b[P^_X]|[\x90\x98\x9e\x9f])[^\x1b\x90\x98\x9c-\x9f]*(?:\x1b\\|\x9c)"
    # CSI, including colors, cursor movement, and screen clearing.
    r"|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
    # Other escape sequences.
    r"|\x1b[ -/]*[0-~]"
)
_TERMINAL_CONTROLS = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]")


class TerminalStatus:
    """Track whether an operation has failed."""

    def __init__(self) -> None:
        """Initialize the terminal status."""
        self._failed = False

    @property
    def failed(self) -> bool:
        """Return whether failure was explicitly reported."""
        return self._failed

    def fail(self) -> None:
        """Mark the operation as failed."""
        self._failed = True


@contextmanager
def terminal_status(
    *,
    running: str,
    success: str,
    failure: str,
    stream: TextIO | None = None,
) -> Generator[TerminalStatus, None, None]:
    """Display progress and a final result without suppressing exceptions."""
    status = TerminalStatus()
    output = stream if stream is not None else sys.stdout

    if output is None:
        yield status
        return

    animated = output.isatty()
    stop_event = threading.Event()
    spinner_thread: threading.Thread | None = None

    indicator = SUCCESS_INDICATOR
    final_message = success

    if animated:
        frames = _get_spinner_frames(output)
        _write_status_line(output, frames[0], running)

        def _animate() -> None:
            frame_index = 1

            while not stop_event.wait(_SPINNER_INTERVAL_SECONDS):
                frame = frames[frame_index % len(frames)]
                _write_status_line(output, frame, running)
                frame_index += 1

        spinner_thread = threading.Thread(
            target=_animate,
            name="terminal-status",
            daemon=True,
        )

    started_at = time.monotonic()

    try:
        if spinner_thread is not None:
            spinner_thread.start()

        yield status

    except BaseException:
        indicator = FAILURE_INDICATOR
        final_message = failure
        raise

    finally:
        stop_event.set()

        if spinner_thread is not None and spinner_thread.ident is not None:
            spinner_thread.join()

        if status.failed:
            indicator = FAILURE_INDICATOR
            final_message = failure

        elapsed_seconds = int(time.monotonic() - started_at)
        duration = _format_duration(elapsed_seconds)

        if duration:
            final_message = f"{final_message} {duration}"

        if animated:
            _write_status_line(output, indicator, final_message)
            output.write("\n")
        else:
            message = _single_line(final_message)
            output.write(f"{indicator} {message}\n")

        output.flush()


def read_user_input(
    prompt: str,
    allowed_safe_terms: set[str] | None = None,
) -> str:
    """Read user input and screen it for malicious or unsafe content."""
    user_input = input(prompt)
    first_word = _get_single_word_prompt(user_input)
    if (
        first_word is not None
        and first_word.strip()
        and _word_in_allowed_safe_terms(first_word, allowed_safe_terms)
    ):
        return first_word
    return screen_user_input(user_input)


def screen_user_input(
    user_input: str,
) -> str:
    """Read user input and screen it for malicious or unsafe content."""
    # Scope these MCP imports to this function and not to this module.
    # This keeps the `read_user_input` function lighter,
    # because the `read_user_input` function is used by
    # Metisa workload's `sitecustomize.py` file and its
    # `guarded_input` function to disallow calls to `input()`.
    from .clients.mcp_client import get_mcp_server_tool_result
    from .utilities.type_models import sanitize_content

    sanitized_user_input = sanitize_content(user_input)

    screened_input = get_mcp_server_tool_result(
        "screen_user_input", params={"text": sanitized_user_input}
    )

    screened_accept = screened_input.get("accept", None)
    if screened_accept is None:
        raise RuntimeError("Failed to screen user input.")
    if not isinstance(screened_accept, bool):
        raise RuntimeError("Screened user input flag is not a boolean.")
    if not screened_accept:
        raise RuntimeError("Screened user input was disallowed.")

    screened_text = screened_input.get("text", None)
    if screened_text is None:
        raise RuntimeError("Failed to screen user input.")
    if not isinstance(screened_text, str):
        raise RuntimeError("Screened user input is not a string.")
    if not screened_text.strip():
        raise RuntimeError("Screened user input was disallowed.")

    return screened_text


# The order matters.
# Removing complete sequences first discards their payloads,
# such as the hidden URL in a terminal hyperlink.
# The second pass removes leftover control characters,
# including bare carriage returns, backspaces, and bells.
# For example, "\x1b[31mFirst\x1b[0m\r\nSecond\x07" becomes "First\nSecond"
# (before an agent-specific terminal helper applies its own color).
def strip_terminal_controls(
    value: str,
) -> str:
    """Strip terminal controls while preserving LF and CRLF line breaks."""
    value = value.replace("\r\n", "\n")
    value = _TERMINAL_SEQUENCES.sub("", value)
    value = _TERMINAL_CONTROLS.sub("", value)
    return value


def _get_single_word_prompt(
    prompt: str,
) -> str | None:
    if len(prompt) < 20:
        words = prompt.strip().split()
        if len(words) == 1:
            return words[0].lower().rstrip(string.punctuation)
    return None


def _word_in_allowed_safe_terms(
    first_word: str | None,
    allowed_safe_terms: set[str] | None,
) -> bool:
    if first_word is None:
        return False
    if allowed_safe_terms is None:
        return False
    for term in allowed_safe_terms:
        normalized_term = term.lower().strip()
        if len(normalized_term.split()) > 1:
            raise ValueError("Allowed safe terms must be single words.")
        if first_word == normalized_term:
            return True
    return False


def _get_spinner_frames(stream: TextIO) -> tuple[str, ...]:
    encoding = stream.encoding or "utf-8"

    try:
        "".join(_SPINNER_FRAMES).encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return ("|", "/", "-", "\\")

    return _SPINNER_FRAMES


def _write_status_line(
    stream: TextIO,
    indicator: str,
    message: str,
) -> None:
    message = _single_line(message)
    text = f"{indicator} {message}"

    terminal_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    available_width = max(terminal_width - 1, 1)

    if len(text) > available_width:
        text = text[:available_width]

    stream.write(f"\r\x1b[2K{text}")
    stream.flush()


def _single_line(message: str) -> str:
    return " ".join(message.splitlines())


def _format_duration(elapsed_seconds: int) -> str:
    if elapsed_seconds < 1:
        return ""

    minutes, seconds = divmod(elapsed_seconds, 60)

    if minutes:
        return f"[{minutes}m {seconds}s]"

    return f"[{seconds}s]"
