"""Provides the models to represent the Metisa TOML specification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique

DEFAULT_TIMEOUT_MINUTES = 20
MAXIMUM_TIMEOUT_MINUTES = 120
DEFAULT_MAX_OUTPUT_MIB = 10
MAXIMUM_MAX_OUTPUT_MIB = 100
DEFAULT_MAX_OUTPUT_ENTRIES = 100
MAXIMUM_MAX_OUTPUT_ENTRIES = 1_000
DEFAULT_MAX_TURNS = 10
MAXIMUM_MAX_TURNS = 200


@unique
class Capability(StrEnum):
    """Represents the declared capabilities of a Metisa workload."""

    AGENT_MEMORY = "agent_memory"
    CINEMA_SIDEKICK = "cinema_sidekick"
    CODE_EXECUTION = "code_execution"
    DOCLING = "docling"
    DOCUMENTS = "documents"
    EMBEDDINGS = "embeddings"
    ENTITY_GUARD = "entity_guard"
    HTTP_SERVER = "http_server"
    INTERACTIVE = "interactive"  # Legacy, but helpful with unit testing
    INTERNET = "internet"
    JINA_READER = "jina_reader"
    LLM_BROKER = "llm_broker"
    LLM_SERVER = "llm_server"
    LOCALNET = "localnet"
    MCP_SERVER = "mcp_server"
    NETWORK = "network"
    OTEL_COLLECTOR = "otel_collector"
    PLAYWRIGHT_CHROMIUM = "playwright_chromium"
    POSTGRES = "postgres"
    PROMPT_GUARD = "prompt_guard"
    QDRANT = "qdrant"
    RESTAURANT_SIDEKICK = "restaurant_sidekick"
    METISA_HARNESS = "metisa_harness"
    METISA_SIDEKICK = "metisa_sidekick"
    WEATHER_SIDEKICK = "weather_sidekick"


class SpecificationValidationError(ValueError):
    """Indicates that a parsed specification violates the Metisa schema."""


@dataclass(frozen=True)
class MetisaSpecification:
    """Represents the full Metisa specification."""

    agent_name: str
    capabilities: frozenset[Capability]
    dependencies: frozenset[str]
    environs: frozenset[str]
    secrets: frozenset[str]
    settings: dict[str, str]
    haproxy: HaproxySpecification | None
    squid_proxy: SquidProxySpecification | None
    llm_server: LlmServerSpecification | None
    llm_broker: LlmBrokerSpecification | None
    mcp_server: McpServerSpecification | None
    jina_reader: JinaReaderSpecification | None
    code_execution: CodeExecutionSpecification | None
    docling: DoclingSpecification | None
    documents: DocumentsSpecification | None
    qdrant: QdrantSpecification | None
    embeddings: EmbeddingsSpecification | None
    otel_collector: OpenTelemetrySpecification | None
    postgres: PostgreSqlSpecification | None
    agent_memory: AgentMemorySpecification | None
    playwright_chromium: PlaywrightChromiumSpecification | None
    http_server: HttpServerSpecification | None
    limits: LimitsSpecification | None
    weather_sidekick: SidekickSpecification | None
    cinema_sidekick: SidekickSpecification | None = None
    restaurant_sidekick: SidekickSpecification | None = None
    prompt_guard: PromptGuardSpecification | None = None
    entity_guard: EntityGuardSpecification | None = None


@dataclass(frozen=True)
class PromptGuardSpecification:
    """Represents the Prompt Guard section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class EntityGuardSpecification:
    """Represents the Entity Guard section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class HaproxySpecification:
    """Represents the HAProxy section of the Metisa specification."""

    environs: frozenset[str]
    backends: tuple[HaproxyBackend, ...]


@dataclass(frozen=True)
class HaproxyBackend:
    """Represents a backend configuration for HAProxy."""

    listen_port: int
    host: str
    port: int


@dataclass(frozen=True)
class SquidProxySpecification:
    """Represents the Squid Proxy section of the Metisa specification."""

    environs: frozenset[str]
    allowed_domains: tuple[str, ...]
    allowed_ip_addresses: tuple[str, ...]


@dataclass(frozen=True)
class LlmServerSpecification:
    """Represents the LLM Server section of the Metisa specification."""

    models: tuple[LlmModel, ...]


@dataclass(frozen=True)
class LlmModel:
    """Represents a large language model."""

    alias: str
    repo: str
    revision: str
    filename: str


@dataclass(frozen=True)
class DocumentsSpecification:
    """Represents the Documents section of the Metisa specification."""

    environs: frozenset[str]
    local_directory: str


@dataclass(frozen=True)
class McpServerSpecification:
    """Represents the MCP Server section of the Metisa specification."""

    environs: frozenset[str]
    secrets: frozenset[str]
    tools: tuple[str, ...]
    resources: tuple[str, ...]


@dataclass(frozen=True)
class LlmBrokerSpecification:
    """Represents the LLM Broker section of the Metisa specification."""

    environs: frozenset[str]
    secrets: frozenset[str]
    local_models: tuple[str, ...]
    online_models: tuple[str, ...]


@dataclass(frozen=True)
class JinaReaderSpecification:
    """Represents the Jina Reader section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class DoclingSpecification:
    """Represents the Docling section of the Metisa specification."""

    environs: frozenset[str]
    embedding_model: str


@dataclass(frozen=True)
class CodeExecutionSpecification:
    """Represents the Code Execution section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class QdrantSpecification:
    """Represents the Qdrant section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class EmbeddingsSpecification:
    """Represents the Embeddings section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class OpenTelemetrySpecification:
    """Represents the OpenTelemetry section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class PostgreSqlSpecification:
    """Represents the Postgres section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class AgentMemorySpecification:
    """Represents the Agent Memory section of the Metisa specification."""

    environs: frozenset[str]
    secrets: frozenset[str]


@dataclass(frozen=True)
class PlaywrightChromiumSpecification:
    """Represents the Playwright Chromium section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class HttpServerSpecification:
    """Represents the HTTP Server section of the Metisa specification."""

    environs: frozenset[str]


@dataclass(frozen=True)
class LimitsSpecification:
    """Represents the Limits section of the Metisa specification."""

    timeout_minutes: int
    max_output_mib: int
    max_output_entries: int
    max_turns: int


@dataclass(frozen=True)
class SidekickSpecification:
    """Represents a sidekick section of the Metisa specification."""

    module_name: str
    environs: frozenset[str]
    secrets: frozenset[str]
