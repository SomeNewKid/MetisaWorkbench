"""Test parsing and validation of weather_sidekick environment declarations."""

from __future__ import annotations

import pytest

from metisa_common.specification_helper import parse_specification
from metisa_common.specification_models import SpecificationValidationError


def test_weather_sidekick_invalid_if_no_network_capability() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = []
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_weather_sidekick_invalid_if_no_module_name() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network", "weather_sidekick"]

        [weather_sidekick]
        environs = []
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_weather_sidekick_invalid_if_empty_module_name() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network", "weather_sidekick"]

        [weather_sidekick]
        module_name=""
        environs = []
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_weather_sidekick_invalid_if_invalid_module_name() -> None:
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network", "weather_sidekick"]

        [weather_sidekick]
        module_name=123
        environs = []
    """
    with pytest.raises(SpecificationValidationError):
        _ = parse_specification(toml)


def test_weather_sidekick_missing_environs() -> None:
    """Handle omitted environment declarations using the table's defaults."""
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.module_name == "sidekick_weather"


def test_weather_sidekick_missing_module_name_and_environs() -> None:
    """Handle omitted environment declarations using the table's defaults."""
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is None


def test_weather_sidekick_empty_environs() -> None:
    """Accept an explicitly empty environment declaration array."""
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = []
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.environs == frozenset()


def test_weather_sidekick_valid_environs() -> None:
    """Preserve literals and references separately from workload environs."""
    toml = """
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]
        environs = ["SHARED=workload"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = [
            "SHARED=sidecar",
            "HOST_TOKEN=${host:HOST_SECRET}",
            "EMPTY=",
            "TOKEN=part1=part2",
        ]
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.environs == frozenset(
        {
            "SHARED=sidecar",
            "HOST_TOKEN=${host:HOST_SECRET}",
            "EMPTY=",
            "TOKEN=part1=part2",
        }
    )
    assert specification.environs == frozenset({"SHARED=workload"})


@pytest.mark.parametrize(
    "item",
    [
        "123",
        '""',
        '"   "',
        '"NAME"',
        '"1NAME=value"',
        '"PATH=value"',
        '"NAME=${vault:secret}"',
        '"NAME=${host:secret"',
    ],
)
def test_weather_sidekick_environs_with_invalid_item(item: str) -> None:
    """Reject invalid declarations rather than rejecting the environs field."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = ["VALID=value", {item}, "ALSO_VALID=value"]
    """
    with pytest.raises(SpecificationValidationError) as error:
        _ = parse_specification(toml)
    assert "unknown keys" not in str(error.value)


@pytest.mark.parametrize(
    "environs",
    ['"NAME=value"', '""', "123", "0", "true", "false", '{ NAME = "value" }', "{}"],
)
def test_weather_sidekick_not_iterable_environs(environs: str) -> None:
    """Require environment declarations to be an array."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = {environs}
    """
    with pytest.raises(SpecificationValidationError) as error:
        _ = parse_specification(toml)
    assert "unknown keys" not in str(error.value)


@pytest.mark.parametrize(
    "environs",
    ['["NAME=value", "NAME=value"]', '["NAME=first", "NAME=second"]'],
    ids=["identical", "conflicting"],
)
def test_weather_sidekick_environs_reject_duplicate_keys(environs: str) -> None:
    """Reject duplicate variable names within the table's declarations."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = ["network","weather_sidekick"]

        [weather_sidekick]
        module_name="sidekick_weather"
        environs = {environs}
    """
    with pytest.raises(SpecificationValidationError) as error:
        _ = parse_specification(toml)
    assert "unknown keys" not in str(error.value)


def test_weather_sidekick_missing_secrets() -> None:
    """Default omitted MCP secrets to an empty collection."""
    toml = """
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        environs = []
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.secrets == frozenset()


def test_weather_sidekick_empty_secrets() -> None:
    """Recognize an MCP table containing only an empty secrets list."""
    toml = """
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        secrets = []
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.secrets == frozenset()
    assert specification.weather_sidekick.environs == frozenset()


def test_weather_sidekick_only_secrets() -> None:
    """Hydrate MCP secrets without requiring tools, resources, or environs."""
    toml = """
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        secrets = ["TOKEN=${host:MCP_TOKEN}"]
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.secrets == frozenset(
        {"TOKEN=${host:MCP_TOKEN}"}
    )
    assert specification.weather_sidekick.environs == frozenset()


def test_weather_sidekick_valid_secrets() -> None:
    """Preserve MCP secrets independently of other scopes and environs."""
    toml = """
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]
        secrets = ["SHARED=workload"]

        [llm_broker]
        secrets = ["SHARED=broker"]

        [weather_sidekick]
        module_name = "sidekick_weather"
        environs = ["SHARED=public"]
        secrets = [
            "SHARED=mcp",
            "TOKEN=${host:HOST_SECRET}",
            "EMPTY=",
            "COMPOSITE=part1=part2",
        ]
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.secrets == frozenset(
        {
            "SHARED=mcp",
            "TOKEN=${host:HOST_SECRET}",
            "EMPTY=",
            "COMPOSITE=part1=part2",
        }
    )
    assert specification.weather_sidekick.environs == frozenset({"SHARED=public"})
    assert specification.secrets == frozenset({"SHARED=workload"})
    assert specification.llm_broker is not None
    assert specification.llm_broker.secrets == frozenset({"SHARED=broker"})


@pytest.mark.parametrize("name", ["PATH", "HTTP_PROXY", "METISA_RUNTIME_ROLE"])
def test_weather_sidekick_secrets_accept_reserved_names(name: str) -> None:
    """Allow secret names that are reserved for environment declarations."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        secrets = ["{name}=value"]
    """
    specification = parse_specification(toml)
    assert specification.weather_sidekick is not None
    assert specification.weather_sidekick.secrets == frozenset({f"{name}=value"})


@pytest.mark.parametrize(
    "item",
    ["123", '""', '"   "', '"NAME"', '"NAME=${vault:secret}"', '"NAME=${host:secret"'],
)
def test_weather_sidekick_secrets_with_invalid_item(item: str) -> None:
    """Reject an invalid secret among otherwise valid MCP declarations."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        secrets = ["VALID=value", {item}, "ALSO_VALID=value"]
    """
    with pytest.raises(SpecificationValidationError) as error:
        _ = parse_specification(toml)
    assert "unknown keys" not in str(error.value)


@pytest.mark.parametrize(
    "secrets",
    ['"NAME=value"', '""', "123", "0", "true", "false", '{ NAME = "value" }', "{}"],
)
def test_weather_sidekick_not_iterable_secrets(secrets: str) -> None:
    """Require MCP secret declarations to be an array."""
    toml = f"""
        agent_name = "sample_agent"
        capabilities = [
            "network",
            "mcp_server", 
            "prompt_guard", 
            "entity_guard", 
            "llm_broker",
            "weather_sidekick"
        ]

        [weather_sidekick]
        module_name = "sidekick_weather"
        secrets = {secrets}
    """
    with pytest.raises(SpecificationValidationError) as error:
        _ = parse_specification(toml)
    assert "unknown keys" not in str(error.value)
