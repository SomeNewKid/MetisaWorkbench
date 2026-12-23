"""Test Prompt Guard and Entity Guard environment declarations."""

import pytest

from metisa_common.specification_helper import parse_specification
from metisa_common.specification_models import (
    EntityGuardSpecification,
    PromptGuardSpecification,
    SpecificationValidationError,
)

_WORKLOAD = """
agent_name = "sample_agent"
capabilities = ["network", "mcp_server", "prompt_guard", "entity_guard"]
environs = ["SHARED=workload"]
"""

pytestmark = pytest.mark.parametrize("guard", ["prompt_guard", "entity_guard"])


def test_guard_optional_table(guard: str) -> None:
    for section in ("", f"[{guard}]"):
        specification = parse_specification(_WORKLOAD + section)
        assert getattr(specification, guard) is None


def test_guard_empty_environs(guard: str) -> None:
    specification = parse_specification(_WORKLOAD + f"[{guard}]\nenvirons = []")
    if guard == "prompt_guard":
        assert specification.prompt_guard == PromptGuardSpecification(frozenset())
    else:
        assert specification.entity_guard == EntityGuardSpecification(frozenset())


def test_guard_valid_environs(guard: str) -> None:
    section = f"""
        [{guard}]
        environs = ["SHARED=guard", "LABEL=${{host:HOST_LABEL}}", "EMPTY=", "X=a=b"]
    """
    specification = parse_specification(_WORKLOAD + section)
    assert getattr(specification, guard).environs == frozenset(
        {"SHARED=guard", "LABEL=${host:HOST_LABEL}", "EMPTY=", "X=a=b"}
    )
    assert specification.environs == frozenset({"SHARED=workload"})


@pytest.mark.parametrize(
    "value",
    [
        '"NAME=value"',
        '""',
        "123",
        "0",
        "true",
        "false",
        '{ NAME = "value" }',
        "{}",
        "[123]",
        '[""]',
        '["   "]',
        '["NAME"]',
        '["1NAME=value"]',
        '["PATH=value"]',
        '["NAME=${vault:secret}"]',
        '["NAME=${host:secret"]',
        '["NAME=value", "NAME=value"]',
        '["NAME=first", "NAME=second"]',
    ],
)
def test_guard_invalid_environs(guard: str, value: str) -> None:
    with pytest.raises(SpecificationValidationError) as error:
        parse_specification(_WORKLOAD + f"[{guard}]\nenvirons = {value}")
    assert "unknown keys" not in str(error.value)


def test_guard_requires_table(guard: str) -> None:
    with pytest.raises(SpecificationValidationError, match="must be a table"):
        parse_specification(_WORKLOAD + f"{guard} = false")


def test_guard_unknown_key(guard: str) -> None:
    with pytest.raises(SpecificationValidationError, match="unknown keys"):
        parse_specification(_WORKLOAD + f"[{guard}]\nenviron = []")
