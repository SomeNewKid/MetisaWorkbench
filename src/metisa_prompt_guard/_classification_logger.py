"""Log classification summaries and optional details for flagged input."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ._models import Indicator, IndicatorSource

_LOG_CLASSIFICATION_INDICATORS = True
_MAX_TEXT_PREVIEW_LENGTH = 100
_INDICATORS_DIRECTORY = Path("/prompt-guard-indicators")


def log_classification(text: str, indicators: tuple[Indicator, ...]) -> None:
    """Summarise one request and save the full input only for indicators."""
    result = "FLAGGED" if indicators else "CLEAR"
    if any(item.source == IndicatorSource.ERROR for item in indicators):
        result = "ERROR"

    preview = " ".join(text[:_MAX_TEXT_PREVIEW_LENGTH].split())
    if len(text) > _MAX_TEXT_PREVIEW_LENGTH:
        preview += "..."
    lines = [
        f"CLASSIFICATION | {len(text):,} characters | {result}",
        f"Text: {preview!r}",
    ]
    for item in indicators:
        lines.append(f"{item.source}: {item.check_id}")

    if indicators and _LOG_CLASSIFICATION_INDICATORS:
        try:
            filename = _write_indicator_file(text, indicators, result)
            lines.append(f"Details: {filename}")
        except (OSError, UnicodeError) as error:
            print(f"Could not save classification details: {error}", file=sys.stderr)

    print("\n".join(lines))


def _write_indicator_file(
    text: str,
    indicators: tuple[Indicator, ...],
    result: str,
) -> str:
    timestamp = datetime.now(UTC)
    filename = f"{timestamp:%Y-%m-%dT%H-%M-%S.%fZ}-{uuid4().hex}.txt"
    path = _INDICATORS_DIRECTORY / filename
    with path.open("x", encoding="utf-8", newline="") as log:
        log.write("PROMPT GUARD CLASSIFICATION\n\n")
        log.write(f"Timestamp: {timestamp:%Y-%m-%dT%H:%M:%S.%fZ}\n")
        log.write(f"Result: {result}\n")
        log.write(f"Input characters: {len(text):,}\n")
        log.write(f"Indicator count: {len(indicators)}\n")
        for index, item in enumerate(indicators, start=1):
            log.write(f"\nIndicator {index}\n")
            log.write(f"    Source: {item.source}\n")
            log.write(f"    Check ID: {item.check_id}\n")
            log.write(f"    Explanation: {item.explanation}\n")
        log.write("\nINPUT\n=====\n\n")
        log.write(text)
    return filename
