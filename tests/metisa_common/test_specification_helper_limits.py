"""Tests parsing of workload limits declaration."""

from __future__ import annotations

import pytest

from metisa_common.specification_helper import (
    parse_specification,
)
from metisa_common.specification_models import (
    DEFAULT_MAX_OUTPUT_ENTRIES,
    DEFAULT_MAX_OUTPUT_MIB,
    DEFAULT_MAX_TURNS,
    DEFAULT_TIMEOUT_MINUTES,
    MAXIMUM_MAX_OUTPUT_ENTRIES,
    MAXIMUM_MAX_OUTPUT_MIB,
    MAXIMUM_MAX_TURNS,
    MAXIMUM_TIMEOUT_MINUTES,
    SpecificationValidationError,
)


def test_missing_limits() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.timeout_minutes == DEFAULT_TIMEOUT_MINUTES
    assert specification.limits.max_output_mib == DEFAULT_MAX_OUTPUT_MIB
    assert specification.limits.max_output_entries == DEFAULT_MAX_OUTPUT_ENTRIES
    assert specification.limits.max_turns == DEFAULT_MAX_TURNS


def test_empty_limits() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = {}
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.timeout_minutes == DEFAULT_TIMEOUT_MINUTES
    assert specification.limits.max_output_mib == DEFAULT_MAX_OUTPUT_MIB
    assert specification.limits.max_output_entries == DEFAULT_MAX_OUTPUT_ENTRIES
    assert specification.limits.max_turns == DEFAULT_MAX_TURNS


def test_invalid_limit_type() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = []
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_limit_key() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { invalid = 1 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_valid_timeout_minutes_limit() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { timeout_minutes = 66 }
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.timeout_minutes == 66


def test_invalid_zero_timeout_minutes() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { timeout_minutes = 0 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_negative_timeout_minutes() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { timeout_minutes = -10 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_boolean_timeout_minutes() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { timeout_minutes = true }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_large_timeout_minutes() -> None:
    too_large = MAXIMUM_TIMEOUT_MINUTES + 1
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { timeout_minutes = {too_large} }
    """.replace("{too_large}", str(too_large))
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_valid_max_output_mib_limit() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_mib = 66 }
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.max_output_mib == 66


def test_invalid_zero_max_output_mib() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_mib = 0 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_negative_max_output_mib() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_mib = -10 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_boolean_max_output_mib() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_mib = true }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_large_max_output_mib() -> None:
    too_large = MAXIMUM_MAX_OUTPUT_MIB + 1
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_mib = {too_large} }
    """.replace("{too_large}", str(too_large))
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_valid_max_output_entries_limit() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_entries = 66 }
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.max_output_entries == 66


def test_invalid_zero_max_output_entries() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_entries = 0 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_negative_max_output_entries() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_entries = -10 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_boolean_max_output_entries() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_entries = true }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_large_max_output_entries() -> None:
    too_large = MAXIMUM_MAX_OUTPUT_ENTRIES + 1
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_output_entries = {too_large} }
    """.replace("{too_large}", str(too_large))
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_valid_max_turns_limit() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_turns = 66 }
    """
    specification = parse_specification(toml)
    assert specification.limits is not None
    assert specification.limits.max_turns == 66


def test_invalid_zero_max_turns() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_turns = 0 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_negative_max_turns() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_turns = -10 }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_boolean_max_turns() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_turns = true }
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_invalid_large_max_turns() -> None:
    too_large = MAXIMUM_MAX_TURNS + 1
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network"]
        limits = { max_turns = {too_large} }
    """.replace("{too_large}", str(too_large))
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)
