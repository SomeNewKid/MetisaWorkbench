"""Summarize the usage from the LLM Broker export."""

import json
from pathlib import Path


def write_usage_cost(
    llm_usages_directory: Path,
) -> float:
    """Write friendly.txt beside the traces.json file when it exists."""
    if not llm_usages_directory.is_dir():
        raise ValueError(f"Directory does not exist: {llm_usages_directory}")
    summary_file = llm_usages_directory / "summary.json"
    if summary_file.is_file():
        raise ValueError("Directory already has summary.json file.")

    costs: dict[str, float] = {}
    grand_total: float = 0.0
    for item in llm_usages_directory.iterdir():
        if item.is_file():
            with item.open("r", encoding="utf") as file:
                data = json.load(file)
                model, cost = _get_usage_cost(data)
                if model is not None and cost is not None:
                    if cost < 0:
                        raise ValueError("Cost estimate was invalid.")
                    grand_total += cost
                    existing = costs.get(model, None)
                    costs[model] = existing + cost if existing is not None else cost

    costs["grand_total"] = grand_total

    payload = json.dumps(costs, indent=2)
    with summary_file.open("w", encoding="utf-8") as file:
        file.write(payload)

    return grand_total


def _get_usage_cost(
    data: dict[str, object],
) -> tuple[str | None, float | None]:
    model = data.get("model_name")
    if model is None:
        return None, None
    if not isinstance(model, str):
        raise ValueError("Field 'model_name' did not have a string value.")
    if not model.strip():
        raise ValueError("Field 'model_name' did not have a valid value.")
    input_tokens = _get_integer(data, "input_tokens")
    cached_tokens = _get_integer(data, "cached_tokens")
    output_tokens = _get_integer(data, "output_tokens")
    if input_tokens is None or input_tokens < 0:
        raise ValueError("Field 'input_tokens' had an invalid value.")
    if cached_tokens is not None and cached_tokens < 0:
        raise ValueError("Field 'cached_tokens' had an invalid value.")
    if output_tokens is None or output_tokens < 0:
        raise ValueError("Field 'output_tokens' had an invalid value.")
    cost = _get_cost(
        model=model,
        input_tokens=input_tokens,
        cached_tokens=cached_tokens,
        output_tokens=output_tokens,
    )
    if cost is None:
        return None, None
    return model, cost


def _get_integer(
    data: dict[str, object],
    key: str,
) -> int | None:
    found = data.get(key)
    if found is None:
        return None
    if type(found) is not int:
        raise ValueError(f"Field '{key}' did not have an integer value.")
    return found


# Presently, this function only supports the GPT-4o model.
# This function can be expanded when other models are used,
# which might involve different pricing structures.
# https://developers.openai.com/api/docs/models/gpt-4o
def _get_cost(
    model: str,
    input_tokens: int,
    cached_tokens: int | None, 
    output_tokens: int,
) -> float | None:
    if not model.startswith("gpt-4o"):
        return None
    uncached_tokens = (
        input_tokens - cached_tokens if cached_tokens is not None else input_tokens
    )
    uncached_tokens_cost = uncached_tokens / 1_000_000 * 2.5
    cached_tokens_cost = (
        cached_tokens / 1_000_000 * 1.25 if cached_tokens is not None else 0.0
    )
    output_tokens_cost = output_tokens / 1_000_000 * 10.0
    return uncached_tokens_cost + cached_tokens_cost + output_tokens_cost
