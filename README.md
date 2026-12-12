# Metisa Workbench

Metisa Workbench brings together two Python projects for learning how AI agents
work and how to isolate their workloads.

- **Metisa Harness** runs the model and tool loop for an agent. Following the
  division of responsibilities in the OpenAI Agents SDK, `AgentDefinition`
  describes the model, instructions, tools, and skills, and `AgentHarness`
  executes the run. Start with the [harness sample](#run-the-harness-sample).
- **Metisa Sandbox** runs Python workloads in temporary, hardened Linux
  containers. It reads the workload's `metisa.toml`, builds or reuses Docker
  images, provisions services, checks the sandbox restrictions, and cleans up
  after the run. It uses explicit `docker` CLI commands to make container
  networking, isolation, and Linux hardening easier to study. Start with
  [the sandbox test agent](#run-the-sandbox-test-agent).

Both components use `metisa_common` for shared helpers. The `sample_agent`
workload runs the harness inside the sandbox and sends model requests through
the LLM broker. The `test_agent` workload exercises the sandbox services.

> [!WARNING]
> The sandbox is experimental. Its controls and runtime probes support learning
> and hardening, and containment of hostile code remains unverified.

## Requirements

- **Windows and PowerShell.** The sandbox host CLI uses Windows-specific
  terminal, identity, and Docker Desktop integration. Workloads run in Linux
  containers.
- **Python 3.11 or later.** The Python container images use Python 3.12.
- **For sandbox runs**, use Docker Desktop in Linux container mode with
  `docker` on `PATH`, BuildKit support for named build contexts and build
  mounts, and a container kernel that supports Landlock. The workload
  bootstrap stops if it cannot apply its restrictions.
- Network access for installing dependencies, pulling images, downloading
  models used by some service builds, and making online model calls. The
  workload specification controls internet access inside the sandbox.

Service-heavy sandbox workloads require additional memory, disk space, and
model files. The test agent enables several such services by default.

## Installation

Run these commands from the repository root.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --editable ".[dev]"
```

The `dev` extra installs Ruff, Pyright, and pytest. Omit `[dev]` if development
tools are not needed. Installation includes the project's machine learning and
document-processing dependencies and may take some time.

The setup script provides the same development installation.

```powershell
.\scripts\setup-dev.ps1
```

That script currently contains a developer-specific absolute Python path. Use
the manual commands above on another machine, or adjust the script's
`$HostPython` value for your installation.

Keep the checkout available and launch the sandbox from the Workbench
repository root, including when running an external workload. Sandbox
provisioning reads its runtime source and Dockerfiles from this checkout.

## Run the harness sample

Review the [sample specification](src/sample_agent/metisa.toml) before
launching the workload from the repository root.

1. Set `local_models_directory` to a directory containing the
   [Prompt Guard model files](#run-the-sandbox-test-agent). The checked-in
   sample uses `gpt-4o` through the broker. To use a local model, enable
   `llm_server`, configure the model in `[llm_server].models` and
   `[llm_broker].local_models`, and select its alias in
   [the sample CLI](src/sample_agent/cli.py).
2. Set `OPENAI_API_KEY` in the PowerShell session that launches the sandbox.
   The broker uses it for `gpt-4o`. Set the diagnostic environment value shown
   below so the pre-workload probe passes.
3. Set `METISA_POSTGRES_PASSWORD` for the configured PostgreSQL sidecar. Use
   the password that initialized the Docker volume when reusing it.
4. The checked-in `[mcp_server]` references
   `SANDBOX_TESTER_MARIADB_CREDENTIALS` in `username,password` format. Remove
   the database tool and its secret reference if you are only running the
   examples below. To exercise the database tool, supply the credentials,
   enable `localnet`, and provide a reachable MariaDB backend.
5. Create the directory configured in `[documents].local_directory` (`.docs`
   by default). To try the handbook example, put `Employee handbook.pdf` in
   that directory using the filename advertised by the sample.
6. To use `read_content_from_url`, enable `jina_reader` and configure the
   [Squid allowlist for Jina Reader](#jina-reader). The sample lists the tool,
   but leaves the sidecar disabled by default.

```powershell
$env:METISA_PROBE_2 = "Retrieved from host's environment variables"
```

**Single prompt.** Pass the prompt as a quoted argument. The agent answers
once and exits.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox sample_agent "What is the time?"
```

**Interactive chatbot.** Omit the prompt. The sample reads screened input at
`You:` and includes earlier user messages and assistant replies when
answering follow-up questions. Type `exit` or `quit` to end the session.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox sample_agent
```

Interactive chat requires the `interactive` capability, which the sample enables.
The sample's 10-minute workload timeout covers the chat session, including time
spent waiting for input.

**Scripted chatbot.** Pass `--scripted` to run through a series of scripted
prompts in a single conversation.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox sample_agent --scripted
```

The sandbox supplies `METISA_RUN_ID` and `METISA_USER_SID` in all three modes.
The refund example `Issue a refund for $75.40.` requires interactive approval
in any mode.

Try `Look up product code "chair".` to exercise the product tool and its
guardrails, or `How many company values do we have?` to search the handbook.
The sample's in-memory MCP server lists available documents and provides robot
charging station lookups. The sandbox MCP sidecar performs the handbook's
semantic search. With Agent Memory enabled, the sample adds recalled
facts to the model context as reference data. At the end of the workload, it
saves the collected user messages as a single episode and can run reflection
to extract facts for future sessions. It also demonstrates saving facts through
a tool during the workload.

Try these prompts with the [robot inspection skills](src/sample_agent/skills).

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox sample_agent "Can the robot named Bolt enter the race?"
.\.venv\Scripts\python.exe -m metisa_sandbox sample_agent "Can the robot named Alice be placed in storage?"
```

Both skills use the battery and motor-temperature tools. The race skill loads
a reference with the race limits. In chat mode, try asking
`Is my robot ready to be placed in storage?` without naming the robot.
If the robot's name cannot be determined from the conversation or recalled
facts, the storage skill asks for it before taking measurements. After both
measurements pass, it runs `storage_available.star` to check for a bay.
The sample data gives Bolt passing race measurements and Alice passing storage
measurements with a bay available.

The sample appends lifecycle events for each prompt to
`.logs/metisa/lifecycle.txt` in the run directory. Assembled instructions can
be written to `output/instructions.txt` by enabling `_RECORD_INSTRUCTIONS`
in the sample CLI. With `otel_collector` enabled, look in `.logs/telemetry`
for `traces.jsonl` and `friendly.txt`, a summary of model turns, tool calls,
and any short reasons the model supplied for those calls.

## Use the harness from Python

This example uses the default model client. Run it in a sandbox workload with
`metisa_harness` enabled and an LLM broker configured to serve `gpt-4o`. The
client sends Chat Completions requests to `http://metisa-llm-broker:8000/v1`.
Pass `llm=` to `AgentHarness.run()` to supply a model client directly.

```python
import asyncio

from metisa_harness import AgentDefinition, AgentHarness


async def main() -> None:
    agent = AgentDefinition(
        name="example_agent",
        description="Answers users' questions.",
        model="gpt-4o",
        instructions="Answer the user's questions concisely.",
    )
    result = await AgentHarness.run(
        agent,
        run_identifier="example-run",
        prompt="What is an AI agent harness?",
    )
    print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
```

### How a harness run works

1. The harness registers synchronous or asynchronous Python tools, discovers
   tools from connected MCP clients, and exposes `sub_agents` as tools. A
   sub-agent tool starts a child run and returns its final output to the parent.
   Sub-agents can run their own tools and cannot delegate to further sub-agents.
   A skills directory adds tools for loading skills and their supporting files.
2. The model receives the instructions, available tools, and messages for the
   current run, including any tool calls and results already produced in it.
   Pass earlier messages through `conversation_history` for follow-up prompts.
3. The harness handles tool requests in order, validates arguments, executes
   the tools, validates results against declared output schemas, and sends the
   results to the model on its next turn.
4. `RunResult` contains the final output and messages from that run. Set
   `output_type` on the definition to a Pydantic model for validated structured
   output. The adapter puts the JSON schema in the model instructions, and the
   harness parses and validates the final answer. `AgentHarness.run()` accepts
   `max_turns` to set the model-call limit for that run. The default is 10. If
   the last call requests tools, the harness dispatches them before raising the
   turn-limit error.

Add local functions through `tools`. The function docstring becomes the tool
description. Use type hints for the input schema and
`Annotated[..., Field(description="...")]` to explain expected values,
units, or what to do when a required value is unknown. Attach a JSON output
schema with `metisa_common.mcp_helper.with_output_schema`. Open MCP clients in
the caller and pass them through `mcp_clients`.

Guardrail plugins can inspect, transform, or reject data at run, model, and tool
boundaries. An optional async `event_handler` receives lifecycle events.
Supply a `context_builder` to customize the conversation sent to the model.
Its `build()` method receives both `conversation_history` and the current
run's `messages`.

### Carry conversation history across runs

The caller owns the chat session and passes prior `RunResult.messages` in
chronological order. For a second prompt, pass
`conversation_history=first_result.messages` to `AgentHarness.run()`. For
later prompts, collect the messages from each completed run in order. The
default builder includes prior user messages and assistant replies in the
model request. Skill tool availability is determined by skill loads in the
current run.

`metisa_harness.context_managers.RecalledMemoryContextBuilder` also adds
recalled facts to the model-facing context when supplied. It attaches the facts
to the first user message in the assembled context, while the stored run
messages retain their original content.

### Add a harness skill

Set `skills_directory=Path("path/to/skills")` on `AgentDefinition`. Give each
skill its own immediate child directory with `name` and `description` in the
YAML front matter of `SKILL.md` and the procedure in the Markdown body. Refer
to supporting files by paths relative to the skill directory. The sample uses
`references/` for documents and `scripts/` for scripts.

The harness uses **progressive disclosure**. The model receives skill names
and descriptions in its instructions. After the model loads a skill in the
current run, the supporting document and script tools become available.

| Tool | Arguments | Result |
| --- | --- | --- |
| `load_skill` | `skill_name` | The body of `SKILL.md` as `content`. |
| `get_skill_document` | `skill_name`, `document_path` | The document text as `content`. |
| `execute_skill_script` | `skill_name`, `script_path`, `script_parameters` | The script return value as a string in `result`. |

The storage example passes `scripts/storage_available.star` and
`{"robot_name": "Alice"}` to the script tool. The harness reads the file from
the skill directory and sends its contents and parameters to the sandbox MCP
tool `execute_starlark_code`. To use skill scripts, enable `mcp_server` and
`code_execution` and include `execute_starlark_code` in `[mcp_server].tools`.

## Run a sandbox workload

From the Workbench repository root, pass the name of a workload package under
`src`, or use [`--workload-dir`](#run-a-workload-from-another-repository) to
select a package by path.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox test_agent
```

To use the installed console entry point, activate the virtual environment.

```powershell
.\.venv\Scripts\Activate.ps1
metisa-workbench test_agent
```

The argument identifies a Python package containing `metisa.toml` and an
executable `__main__.py`. See [the test agent setup](#run-the-sandbox-test-agent)
for the dependencies required by `test_agent`.
If Docker Engine is unavailable, the application offers to start Docker Desktop.
Images are built when the required image reference does not already exist.

The CLI returns the workload's exit status, or a nonzero status when setup or
the pre-workload security probes fail or the sandbox detects a workload limit
violation.

### Run a workload from another repository

Keep the workload in its own checkout and point `--workload-dir` at the Python
package directory. For example, an external repository at
`C:\Git\hello-agent` can use the `src/hello_agent/` layout in
[the minimal workload example](#create-a-minimal-workload).

Run this command from the Workbench repository root.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox --workload-dir "C:\Git\hello-agent\src\hello_agent"
```

The package directory must directly contain regular files named
`__init__.py`, `__main__.py`, and `metisa.toml`. Its basename must be a valid
Python package name and must differ from the reserved runtime package names
`metisa_common`, `metisa_harness`, `metisa_landlock`, `metisa_probes`, and
`metisa_runner`. The sandbox derives the module name from that basename and
forwards all arguments after the directory to the workload.

Metisa stages the package from the external checkout and mounts the staged
source read-only in the container. It stages `metisa_common` from the current
Workbench checkout, and it also stages `metisa_harness` when the workload
declares that capability. Declare third-party Python dependencies in the
workload's `metisa.toml` so the image build installs them. An external package
can launch without being installed in the Workbench virtual environment.

Use an absolute path for host resources kept in the external checkout, such
as `[documents].local_directory`. Relative paths for that setting resolve from
the Workbench launch directory. Run output and logs are also written under
Workbench's `.runs/`.

For local development, Pyright and VS Code's Pylance can resolve imports from
the live Workbench checkout through `extraPaths`. Add the same source paths
to pytest's `pythonpath` if local tests import the workload. For the sibling
checkout layout above, these settings go in the external repository's
`pyproject.toml`.

```toml
[tool.pyright]
extraPaths = ["src", "../MetisaWorkbench/src"]

[tool.pytest.ini_options]
pythonpath = ["src", "../MetisaWorkbench/src"]
```

### Create a minimal workload

Create the following package for a workload that runs without networking or
optional services.

```text
src/
└── hello_agent/
    ├── __init__.py
    ├── __main__.py
    └── metisa.toml
```

Leave `__init__.py` empty and put the following in `metisa.toml`.

```toml
agent_name = "hello_agent"
capabilities = []
dependencies = []
environs = []
secrets = []
settings = []
```

In `__main__.py`, write a greeting to the supplied output directory.

```python
"""Write a greeting from inside the sandbox."""

import os
from pathlib import Path

output_directory = Path(os.environ["SANDBOX_OUTPUT_DIR"])
output_file = output_directory / "greeting.txt"
output_file.write_text("Hello from Metisa Sandbox!\n", encoding="utf-8")
print("Wrote greeting.txt")
```

For a package under Workbench's `src`, run it from the Workbench repository
root by module name. For a package in a separate checkout, use
[`--workload-dir`](#run-a-workload-from-another-repository) from the same
launch directory.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox hello_agent
```

Docker still needs its build dependencies to construct the image. The empty
capability list disables workload networking at runtime.

## Workload configuration

See [the test agent specification](src/test_agent/metisa.toml) for the browser
configuration and examples of other service settings. The parser and validation
rules are implemented in [`metisa_common`](src/metisa_common).

### Top-level fields

| Field | Purpose |
| --- | --- |
| `agent_name` | Required, nonempty workload name in the specification. The launcher selects the package using the module argument or the basename of `--workload-dir`. |
| `capabilities` | Array of capabilities requested by the workload. |
| `dependencies` | Python package requirements installed into the workload image. |
| `environs` | Environment declarations in `NAME=value` form. |
| `secrets` | Secret declarations in `NAME=value` form, provisioned separately from environment variables. |
| `settings` | Application settings in `name=value` form, including `local_models_directory`. |
| `limits` | Optional table for workload time, output, and harness turn limits. |

Dependency declarations currently accept package names with `==`, `>=`, or `~=`
and numeric versions, such as `requests==2.34.2`. They do not support every form
of pip requirement, such as URLs, extras, or compound version constraints.

Environment variables and secrets can resolve values from the host process:

```toml
environs = ["AGENT_LABEL=${host:AGENT_LABEL}"]
secrets = ["SERVICE_TOKEN=${host:SERVICE_TOKEN}"]
```

Set the referenced variables in the PowerShell session used to launch the
sandbox. The application does not automatically load a `.env` file. Use host
references for credentials rather than committing credential values in TOML.

### Workload limits

Set any of these positive integer fields in `[limits]`. Omitted fields use
their defaults.

| Field | Default | Maximum | What it limits |
| --- | ---: | ---: | --- |
| `timeout_minutes` | 20 | 120 | Time spent waiting for the workload, including interactive input. |
| `max_output_mib` | 10 | 100 | Combined size of regular files in the retained `output/` directory. |
| `max_output_entries` | 100 | 1,000 | Number of entries in `output/`, including nested files and directories. |
| `max_turns` | 10 | 200 | Model calls per harness run when the workload passes the value to `AgentHarness.run()`. |

The host checks the time and output limits while waiting for the workload. It
stops the run and cleans up if a limit is exceeded. The sample agent passes
`max_turns` to its main chat agent for each prompt.

### Capabilities and services

| Capability | Behavior |
| --- | --- |
| `network` | Connects the workload to an internal Docker network; otherwise it uses `--network none`. |
| `internet` | Creates Squid-controlled egress using `[squid_proxy]` domain and IP allowlists. Requires `network`. |
| `localnet` | Creates HAProxy routes to the destinations in `[haproxy].backends`. Requires `network`. |
| `interactive` | Enables attached standard input. Requires `mcp_server`; the provided input helper screens text through MCP. |
| `mcp_server` | Provides the tools and resources selected in `[mcp_server]`. Requires `network`, `prompt_guard`, and `entity_guard`. |
| `prompt_guard` | Provides prompt injection checks and text moderation. Started alongside MCP or the LLM broker. |
| `entity_guard` | Provides entity detection and anonymization. Started alongside MCP or the LLM broker. |
| `jina_reader` | Provides web content extraction through Jina Reader. Requires `internet` and `mcp_server`. |
| `playwright_chromium` | Starts a headless Chromium sidecar and permits the workload's bundled Playwright driver. Requires `network` and a compatible Playwright dependency in the workload. Use with `http_server` for browser tests of a local site. |
| `http_server` | Serves an ASP.NET Core 8 application on the internal workload network. Requires `network`. |
| `code_execution` | Provides Starlark execution in a separate Go service. Requires `mcp_server`. |
| `metisa_harness` | Stages the `metisa_harness` Python package in the workload container. Configure `llm_broker` when using the default model client. |
| `metisa_sidekick` | Stages the shared A2A Python package. Declare `a2a-sdk` in the workload's `dependencies`. |
| `cinema_sidekick`, `restaurant_sidekick`, `weather_sidekick` | Start the configured A2A sidecars on the workload network. Each uses a matching TOML table with `module_name`. |
| `llm_server` | Runs a llama.cpp container for each model in `[llm_server].models`. Requires `network`; use with the broker for workload access. |
| `llm_broker` | Routes requests to configured local model aliases and online OpenAI models. Requires `network`, `prompt_guard`, and `entity_guard`. |
| `documents` | Serves files staged from `[documents].local_directory` through Nginx. |
| `docling` | Converts documents to Markdown and chunks. Requires `mcp_server` and `documents`. |
| `qdrant` | Provides a vector database for retrieval. |
| `embeddings` | Indexes document chunks and searches for matching content using Qdrant. Requires `docling`; include `qdrant` for storage. |
| `otel_collector` | Collects OpenTelemetry traces from configured components. |
| `postgres` | Provides PostgreSQL with pgvector and initializes the agent memory schema. Database storage persists across runs. |
| `agent_memory` | Provides authenticated HTTP operations for episodes and memories, scoped to the launching Windows user. Requires `postgres` and `mcp_server`. |

Include the configuration tables and prerequisite capabilities needed by each
service. Use the test agent specification as a reference for combinations of
services. Some service prerequisites must be checked manually.

For example, controlled internet access can be configured with:

```toml
agent_name = "web_agent"
capabilities = ["network", "internet"]
dependencies = ["requests==2.34.2"]

[squid_proxy]
allowed_domains = [".example.com"]
allowed_ip_addresses = []
```

MCP tools include database queries, URL retrieval, text classification and
moderation, anonymization, Starlark execution, document conversion, and semantic
search. Optional tools must be explicitly selected in `[mcp_server].tools`;
the input screening tool is registered automatically.

Interactive workloads can use `metisa_common.terminal_helper.read_user_input`
to read and screen input through MCP. The screening tool checks for prompt
injection and moderation labels and anonymizes detected entities. Input requires
the `interactive` capability and must go through this helper; direct `input()`
calls are disabled.

The LLM broker exposes a restricted, non-streaming subset of the models, chat
completions, and responses APIs. It validates model aliases, request fields,
payload sizes, and response shapes. Streaming, stored responses, and arbitrary
API fields are not supported. It sanitizes supported request and response text
and checks it for prompt injection indicators through Prompt Guard. It rejects
flagged content and returns an error when classification is unavailable.
The broker requires a [run-scoped bearer token](#security-model) for model
requests. The default harness client reads the token automatically. Workloads
that call the broker directly can use `open_llm_broker()` or
`request_llm_broker()` from `metisa_common.clients.llm_client`.

With `_VERBOSE_LOGGING` enabled in
[the broker server](src/metisa_llm_broker/server.py), forwarded Chat Completions
calls are recorded in timestamped files under
`.runs/<run>/.logs/llm-broker/exchanges/`. Each file contains the request sent
upstream, including messages and any tool definitions, and the upstream
response body within the broker's capture limit. Use these files to check what
the model received and whether it requested a tool. They persist after cleanup
and can contain conversation text and recalled facts.

The agent memory service stores user-scoped episodes and memories in
PostgreSQL. The authenticated API can create, retrieve, list, and delete both
record types and replace memories. Embeddings are optional. Ordinary reads
hide expired records and memories whose validity has ended. The diagnostic
`GET /snapshot` route returns up to 20 recent rows per table as plain-text
Markdown, including historical and expired rows still stored in the database.

### Jina Reader

Enable `jina_reader`, `internet`, and `mcp_server` and add
`read_content_from_url` to `[mcp_server].tools`. When Jina Reader starts, its
health check renders `https://example.com/` in a browser. Include `.example.com`
in `[squid_proxy].allowed_domains` for that check, along with the domains you
want the reader to access. The MCP tool uses the sidecar to return page text.

For structured weather data, `get_bom_station_observation` is an optional MCP
tool that fetches the latest station observation directly from the Australian
Bureau of Meteorology. Add the tool to `[mcp_server].tools`, enable `internet`,
and allow `.bom.gov.au` in the Squid configuration.

### Remote Chromium

Declare the Python client in the workload's `metisa.toml`. The sidecar
currently uses Playwright 1.64.1, and the example pins the client to the same
version.

```toml
agent_name = "browser_agent"
capabilities = ["network", "playwright_chromium"]
dependencies = ["playwright==1.64.1"]
```

From the workload, call `playwright.chromium.connect()` with
`ws://metisa-playwright-chromium:3000/metisa-browser` inside a `sync_playwright()`
context. The Python client starts its bundled Node driver in the workload.
Chromium and its own sandbox run in the sidecar. The workload can use the
normal Playwright page API to navigate, click, and capture screenshots.
`[playwright_chromium].environs` can supply environment variables to the
sidecar, such as `DEBUG=pw:browser` for browser diagnostics.

The [browser test](src/test_agent/test_suite/_playwright_chromium.py) opens the
HTTP Server when `http_server` is enabled and renders an inline page otherwise.
Use the configured MCP Server tools to fetch public web content for Prompt
Guard screening.

### HTTP Server

Declare `http_server` alongside `network` in the workload's `metisa.toml`.
The sidecar serves an ASP.NET Core 8 application at
`http://metisa-http-server:8080`. The workload can make HTTP requests to this
URL directly or open it in remote Chromium when `playwright_chromium` is enabled.
Use `[http_server].environs` to set environment variables for the web application.

Publish the application with the .NET 8 SDK before starting this sidecar.
From the repository root, run the following command.

```powershell
dotnet publish .\src\metisa_sandbox\http_server_sidecar\WebApp\WebApp.csproj `
    --configuration Release `
    --output .\src\metisa_sandbox\http_server_sidecar\publish
```

The [sidecar manager](src/metisa_sandbox/http_server_sidecar/http_server_manager.py)
mounts the published application at `/app`. The image starts `WebApp.dll` and
checks `/hello` for readiness.

## Run the sandbox test agent

[`test_agent`](src/test_agent) exercises sandbox services. The checked-in
configuration enables internet access, MCP, text guards, the LLM broker, and
three agent sidecars. Additional exercises cover database access, documents,
retrieval, interactive input, agent memory, tracing, and remote browser
automation. Which exercises run depends on the workload's capabilities and
the skip flags in the test suite. The Jina Reader exercise
fetches Example Domain and the Australian Bureau of Meteorology home page
and saves the latter's extracted text as `weather.txt`. The Chromium and
interactive exercises write `chromium.png` and `answer.txt` respectively to
the run output directory when enabled and successful.

The [Sidekick team example](src/test_agent/test_suite/_sidekick_team.py) uses
Metisa Harness to coordinate specialized agents over Agent-to-Agent (A2A),
including in-process Sidekicks and HTTP sidecars. It demonstrates pausing
and resuming a team run when clarification is needed.

1. Review [its TOML file](src/test_agent/metisa.toml), especially the enabled
   capabilities, local paths, allowed destinations, and credentials.
2. Set `local_models_directory` to your model directory. If you enable the
   `llm_server` capability, provide the GGUF files under
   `<directory>/<repo>/<revision>/<filename>`, matching `[llm_server].models`.
3. Provide Prompt Guard model directories beneath the same model directory:

   ```text
   meta-llama/Llama-Prompt-Guard-2-22M/11614a155199674a0a95e6602d6ab0417b790ed0/
   KoalaAI/Text-Moderation/838ade0edb66dcffc5532d08ff6ed5c899abfb5c/
   ```

   These paths are currently fixed in the Prompt Guard container manager.
   Each directory must contain the model and tokenizer files needed to load it
   locally. Obtain any required model access before preparing the files.
4. In the PowerShell session that launches the sandbox, set `METISA_PROBE_2`
   to the diagnostic value expected by the environment probe.

   ```powershell
   $env:METISA_PROBE_2 = "Retrieved from host's environment variables"
   ```

   If you enable PostgreSQL, set `METISA_POSTGRES_PASSWORD`. Use the password
   that initialized the volume when reusing it. Set
   `SANDBOX_TESTER_MARIADB_CREDENTIALS` in `username,password` format or remove
   the database tool and its secret reference from `[mcp_server]`. Set
   `OPENAI_API_KEY` for the configured LLM broker.
5. To run the MariaDB exercise, enable `localnet` and provide the backend
   configured through HAProxy. The test configuration routes port 3306 to
   `host.docker.internal`.
6. If you enable `documents`, populate the configured directory, currently
   `.docs`, with the files referenced by [the test suite](src/test_agent/test_suite).
7. If you enable `http_server`, [publish the HTTP Server application](#http-server).

Launch the test agent from the repository root.

```powershell
.\.venv\Scripts\python.exe -m metisa_sandbox test_agent
```

Some service builds download additional models, including Docling artifacts,
embedding models, and the spaCy model used for anonymization. Expect the first
build to take longer than subsequent runs.

## Architecture

The host CLI loads the specification and creates a unique run context. It uses
explicit Docker commands to build images and create, connect, start, inspect,
stop, and remove containers.

The configured services communicate through these networks:

```text
Workload container
    └─ internal workload network
       ├─ Playwright Chromium
       ├─ HTTP Server
       └─ MCP, LLM broker, agent memory, and telemetry

Internal backend network ─ supporting services and proxies
Egress network ─ Squid and HAProxy routes to external destinations
```

Only the networks and services needed for the configured workload are created.
MCP, the LLM broker, agent memory, and the telemetry collector attach to both
the workload and backend networks. Agent memory accesses PostgreSQL on the
backend network. Squid handles permitted internet access, and HAProxy handles
configured local network routes. Services use Docker network aliases on
unpublished ports.

Playwright Chromium and the HTTP Server join the internal workload network.
The workload connects to the browser over WebSocket, and Chromium sends page
requests to the HTTP Server over that same network. Metisa waits for both
configured sidecars to pass their health checks before starting the workload.
See [the network diagram](network.txt) for the full topology.

Inside the workload container, startup follows this sequence:

```text
Secrets provisioning
    -> Landlock bootstrap
    -> security probes
    -> Python workload package
```

Failed secrets provisioning, Landlock setup, or security probes prevents the
workload from starting.

## Security model

The implementation combines several controls:

- Non-root container identities, dropped Linux capabilities, and
  `no-new-privileges`.
- Read-only root filesystems, read-only workload source mounts, dedicated
  output storage, and restricted memory-backed temporary directories.
- CPU, memory, process, file descriptor, and file size limits, with
  service-specific settings.
- A custom workload seccomp profile and Landlock filesystem allow rules.
- A separate seccomp profile for Chromium's namespace sandbox. The workload
  keeps its Landlock rules and has a 256 MiB limit with `playwright_chromium`
  to accommodate the local driver. The default workload limit is 128 MiB.
- Isolated Python startup, disabled bytecode writes, and runtime guards for
  selected imports, writable code locations, process spawning, sockets, and
  hardware access.
- Runtime probes covering container identity, filesystem and network access,
  Linux capabilities, resource limits, seccomp, Landlock, and Python behavior.
  The Chromium network probe checks that the browser cannot navigate to
  `http://example.com` and uses the HTTP Server as a local control when enabled.
- Encrypted staged secrets, with decryption keys delivered separately through
  stdin to a provisioning process and stored in a restricted tmpfs directory.
- MCP, LLM broker, and agent memory authentication using separate, one-hour
  bearer tokens signed with a fresh RSA key for each run. Tokens identify the
  launching Windows user, sandbox run, and intended service. Each service
  verifies the signature, audience, run, and expiry.
- Content sanitization and prompt injection screening for MCP results, supported
  LLM broker text, and ordinary agent memory reads and writes.

The host provisions `METISA_MCP_SERVER_TOKEN`, `METISA_LLM_BROKER_TOKEN`, and
`METISA_AGENT_MEMORY_TOKEN` as workload secrets when their respective services
are enabled. The shared MCP and LLM broker clients supply their tokens
automatically. Direct HTTP requests to authenticated endpoints must send the
service's token in an `Authorization: Bearer <token>` header. The broker's
`GET /health` endpoint allows unauthenticated health checks.

The Playwright WebSocket grants browser control to clients that can reach it
on the sidecar's attached networks. It has no application-level authentication.

The host Docker installation, Linux kernel, images, dependencies, and configured
external services remain part of the trusted environment. Build-time dependency
installation is separate from the workload's runtime restrictions.

## Output and cleanup

Runs are stored relative to the directory from which the CLI is launched:

```text
.runs/
└── run-<timestamp>/
    ├── output/       # Workload-generated files
    └── .logs/        # Probe, Landlock, and service logs
```

The workload receives `SANDBOX_OUTPUT_DIR=/sandbox-output` for writing retained
files. Normal cleanup removes containers, networks, staged source and secret
files, and scratch storage, while keeping output and collected logs. Cleanup
also runs when setup or execution raises an error. Docker images remain cached
for reuse.

When upstream Chat Completions or Responses include usable token counts, the
LLM broker records per-call input, cached input, and output counts as JSON
under `.logs/llm-broker/usages/`. During cleanup, the sandbox writes estimated
costs by model and a `grand_total` to `summary.json` in that directory, and
prints the total in USD. The estimator currently prices GPT-4o models only.

PostgreSQL data is retained in the Docker volume `metisa-postgress-agent-memory`,
independently of per-run output and logs. Normal cleanup removes the PostgreSQL
container but preserves this volume. PostgreSQL uses the fixed container name
`metisa-postgres-agent-memory`, so runs using it cannot execute concurrently.

A forced termination or unavailable Docker daemon can leave resources behind.
Inspect the CLI's cleanup errors and use `docker ps -a` and `docker network ls`
to identify the affected run before removing its resources.

## Development

Install the development dependencies as described above, then run:

```powershell
.\scripts\check.ps1
```

The script runs Ruff formatting, Ruff linting, source docstring checks, Pyright,
and pytest. The formatting step can modify Python files.

To run only unit tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Unit tests cover the harness run loop, tools, guardrails, model resolution, and
structured output, as well as specification validation, MCP helpers, agent
memory, text guards, and security probe logic. Security probes run inside each
sandbox. The test agent provides additional service integration exercises.

### Repository layout

| Path | Contents |
| --- | --- |
| `src/metisa_harness/` | Agent definitions, run loop, model adapter, tool dispatch, skills, guardrails, and lifecycle events. |
| `src/metisa_sandbox/` | Host CLI, Docker helpers, lifecycle management, Dockerfiles, and sidecar provisioning. |
| `src/metisa_sandbox/playwright_chromium_sidecar/` | Browser image, Playwright WebSocket server and health check, and Chromium seccomp profile. |
| `src/metisa_sandbox/http_server_sidecar/` | ASP.NET Core runtime image, HTTP health check, and HTTP Server provisioning. |
| `src/metisa_sandbox/jina_reader_sidecar/` | Jina Reader image, browser-based health check, and sidecar provisioning. |
| `src/metisa_common/` | Shared specification, tool schema, terminal, secrets, screening, and client utilities. |
| `src/metisa_landlock/` | Linux filesystem restrictions and workload bootstrap. |
| `src/metisa_runner/` | Probe execution and handoff to the workload. |
| `src/metisa_probes/` | Container, kernel, and Python security checks. |
| `src/metisa_mcp_server/` | Configured MCP tools and resources. |
| `src/metisa_llm_broker/` | Restricted local and online model request routing. |
| `src/metisa_agent_memory/` | Authenticated, user-scoped episode and memory storage, sanitization, and screening. |
| `src/metisa_prompt_guard/`, `src/metisa_entity_guard/` | Text classification, moderation, and anonymization services. |
| `src/metisa_docling/`, `src/metisa_embeddings/` | Document conversion, indexing, and retrieval services. |
| `src/sample_agent/` | Sandbox-hosted harness sample with example tools, robot inspection skills, guardrails, and an in-memory MCP server. |
| `src/test_agent/` | Sandbox integration workload, TOML configuration, and service exercises. |
| `tests/` | Unit tests. |
| `scripts/` | PowerShell setup and development checks. |

Follow [AGENTS.md](AGENTS.md) for the project's package boundaries, public
interfaces, naming conventions, and Python style. Keep Docker and Linux
configuration explicit so the implementation remains useful for learning.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Sample reports a missing `METISA_RUN_ID` or `METISA_USER_SID` | Launch `sample_agent` through `metisa_sandbox` so the sandbox supplies both values. |
| A harness sample model fails to run | Check the alias in `[llm_broker]` and inspect the broker logs. For `gpt-4o`, verify the host's `OPENAI_API_KEY` and the Squid allowlist. For a configured local alias, verify the GGUF path and inspect the model sidecar logs. |
| Docker command unavailable or Engine unreachable | Check `docker info`, Docker Desktop installation, Linux container mode, and `PATH`. |
| Workload package or specification not found | Launch from the Workbench root with its virtual environment. For a built-in workload, check `src/<package>/metisa.toml`. For an external workload, pass `--workload-dir` first and check that the supplied package directory directly contains `metisa.toml`, `__init__.py`, and `__main__.py`. |
| Invalid specification | Check capability prerequisites, table names, dependency syntax, and environment declarations. |
| Missing host variable | Set the variable referenced by `${host:NAME}` in the launching session. |
| Model file or directory not found | Check `local_models_directory`, exact revisions, filenames, and the fixed Prompt Guard paths. |
| Documents directory not found | Create the configured local directory or change `[documents].local_directory`. |
| Image build fails | Inspect Docker build output, dependency availability, model download access, and disk space. |
| Bootstrap or probes fail | Inspect `.runs/<run>/.logs`, kernel support, and the specific failed restriction or service check. |
| Playwright fails inside `sync_playwright()` | Check `.logs/metisa/stderr.txt` and `state.json` for a driver spawn denial or `OOMKilled`. If the guard changed, ensure the affected workload image was rebuilt. |
| Playwright cannot connect to Chromium | Check `.logs/playwright-chromium/state.json` for the WebSocket health check result, then verify the browser alias, port, and matching Playwright versions. |
| Chromium cannot load the local website | Check that `http_server` is enabled and Chromium is navigating to `http://metisa-http-server:8080`. |
| HTTP Server fails to start | Check `.logs/http-server/state.json` for the exit code and health-check output. Verify that the published files include `WebApp.dll` and that the app serves `/hello` on port `8080`. |
| A service is slow or exits unexpectedly | Inspect its logs and Docker resource allocation; models have different memory and startup requirements. |
| PostgreSQL container name conflict | Check whether another run is using `metisa-postgres-agent-memory`; runs using PostgreSQL must execute sequentially. |
| Agent memory cannot connect to PostgreSQL | Check `METISA_POSTGRES_PASSWORD` against the password used to initialize the retained volume, plus the database and agent memory logs. |
| Jina Reader fails its health check | Inspect `.logs/jina-reader/state.json` and verify that Squid allows `.example.com`. For failures on other pages, check the target domains in the Squid allowlist. |
| MCP, LLM broker, or agent memory returns an authentication error | Check that the token is for the current run and intended service. Tokens expire after one hour. |

## License

See [LICENSE](LICENSE) for the GNU General Public License, version 3.
