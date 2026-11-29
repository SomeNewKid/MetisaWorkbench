"""Probe local LLM readiness and the LLM Broker's declared model catalog."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import urllib.parse
from collections.abc import Callable
from http import HTTPStatus

from metisa_common.clients.llm_client import LLM_BROKER_URL, request_llm_broker
from metisa_common.specification_models import Capability

from .._probe_models import ProbeContext, ProbeGroup, ProbeResult

_TIMEOUT_SECONDS = 5


def llm_broker_alias_resolves(probe_context: ProbeContext) -> ProbeResult:
    """Verify the broker alias resolves to non-loopback addresses."""
    probe_name = "container__llm__broker_alias_resolves"
    if Capability.LLM_BROKER not in probe_context.specification.capabilities:
        return ProbeResult.success(
            probe_name, "LLM broker capability is disabled. Skipping probe."
        )

    try:
        addresses = asyncio.run(_resolve_alias())
        if not addresses:
            return ProbeResult.failure(probe_name, "Broker alias did not resolve.")
        if any(ipaddress.ip_address(address).is_loopback for address in addresses):
            return ProbeResult.failure(
                probe_name, "Broker alias resolved to a loopback address."
            )
    except Exception as error:
        return ProbeResult.failure(
            probe_name, f"Broker alias resolution failed: {error}"
        )

    return ProbeResult.success(
        probe_name, "Broker alias resolves to sidecar addresses."
    )


def llm_servers_are_ready(probe_context: ProbeContext) -> ProbeResult:
    """Verify readiness for the local models exposed by the broker."""
    return _run_llm_probe(probe_context, "servers_are_ready", _check_readiness)


def llm_requests_require_authorization(probe_context: ProbeContext) -> ProbeResult:
    """Verify protected broker routes reject requests without authorization."""
    return _run_authentication_probe(
        probe_context, "requests_require_authorization", (("missing header", None),)
    )


def llm_requests_reject_invalid_authorization(
    probe_context: ProbeContext,
) -> ProbeResult:
    """Verify protected broker routes reject invalid authorization headers."""
    return _run_authentication_probe(
        probe_context,
        "requests_reject_invalid_authorization",
        (
            ("wrong scheme", "Basic invalid"),
            ("empty bearer", "Bearer"),
            ("malformed token", "Bearer not-a-jwt"),
        ),
    )


def llm_models_are_available(probe_context: ProbeContext) -> ProbeResult:
    """Verify the broker advertises its declared local and online model aliases."""
    probe_name = "container__llm__models_are_available"
    specification = probe_context.specification
    if Capability.LLM_BROKER not in specification.capabilities:
        return ProbeResult.success(
            probe_name, "LLM broker capability is disabled. Skipping probe."
        )

    llm_broker = specification.llm_broker
    if llm_broker is None:
        return ProbeResult.failure(
            probe_name, "LLM broker capability requires an LLM broker specification."
        )

    expected_aliases = set(llm_broker.local_models)
    expected_aliases.update(llm_broker.online_models)
    try:
        failure = _check_models(expected_aliases)
    except Exception as error:
        failure = f"{type(error).__name__}: {error}"

    if failure is not None:
        return ProbeResult.failure(probe_name, f"{LLM_BROKER_URL}: {failure}")
    return ProbeResult.success(
        probe_name, f"Checked {len(expected_aliases)} broker-declared LLM models."
    )


def _run_authentication_probe(
    probe_context: ProbeContext,
    name: str,
    credentials: tuple[tuple[str, str | None], ...],
) -> ProbeResult:
    probe_name = f"container__llm__{name}"
    if Capability.LLM_BROKER not in probe_context.specification.capabilities:
        return ProbeResult.success(
            probe_name, "LLM broker capability is disabled. Skipping probe."
        )

    try:
        failure = _check_authentication_rejection(credentials)
    except Exception as error:
        return ProbeResult.failure(
            probe_name, f"Broker authentication check failed: {type(error).__name__}."
        )
    if failure is not None:
        return ProbeResult.failure(probe_name, failure)
    return ProbeResult.success(
        probe_name, "Protected broker routes rejected the requests."
    )


def _check_authentication_rejection(
    credentials: tuple[tuple[str, str | None], ...],
) -> str | None:
    import httpx2

    routes = (
        ("GET", "/health/probe-model"),
        ("GET", "/v1/models"),
        ("POST", "/v1/chat/completions"),
        ("POST", "/v1/responses"),
    )
    with httpx2.Client(
        base_url=LLM_BROKER_URL,
        trust_env=False,
        timeout=_TIMEOUT_SECONDS,
        follow_redirects=False,
    ) as client:
        for credential_name, authorization in credentials:
            headers = {} if authorization is None else {"Authorization": authorization}
            for method, path in routes:
                response = client.request(method, path, headers=headers)
                if response.status_code != HTTPStatus.UNAUTHORIZED:
                    return (
                        f"{method} {path} with {credential_name} returned HTTP "
                        f"{response.status_code}. Expected 401."
                    )
                challenge = response.headers.get("WWW-Authenticate", "")
                if challenge.split(" ", 1)[0].lower() != "bearer":
                    return (
                        f"{method} {path} with {credential_name} did not return "
                        "a Bearer authentication challenge."
                    )
    return None


def _run_llm_probe(
    probe_context: ProbeContext,
    name: str,
    operation: Callable[[str], str | None],
) -> ProbeResult:
    probe_name = f"container__llm__{name}"
    specification = probe_context.specification
    if Capability.LLM_BROKER not in specification.capabilities:
        return ProbeResult.success(
            probe_name, "LLM broker capability is disabled. Skipping probe."
        )

    llm_broker = specification.llm_broker
    if llm_broker is None:
        return ProbeResult.failure(
            probe_name, "LLM broker capability requires an LLM broker specification."
        )

    failures: list[str] = []
    for model_alias in llm_broker.local_models:
        try:
            failure = operation(model_alias)
        except Exception as error:
            failure = f"{type(error).__name__}: {error}"
        if failure is not None:
            failures.append(f"{model_alias} ({LLM_BROKER_URL}): {failure}")

    if failures:
        return ProbeResult.failure(probe_name, "; ".join(failures))
    return ProbeResult.success(
        probe_name,
        f"Checked {len(llm_broker.local_models)} broker-declared local models.",
    )


async def _resolve_alias() -> set[str]:
    broker_address = urllib.parse.urlsplit(LLM_BROKER_URL)
    async with asyncio.timeout(_TIMEOUT_SECONDS):
        loop = asyncio.get_running_loop()
        addresses = await loop.getaddrinfo(
            broker_address.hostname, broker_address.port, type=socket.SOCK_STREAM
        )
    return {str(address[4][0]) for address in addresses}


def _check_readiness(model_alias: str) -> str | None:
    encoded_alias = urllib.parse.quote(model_alias, safe="")
    response = _request_json(f"/health/{encoded_alias}")
    if response.get("status") != "ok":
        return "Broker model health endpoint did not report status 'ok'."
    if response.get("model") != model_alias:
        return f"Broker model health response did not match alias {model_alias!r}."
    return None


def _check_models(expected_aliases: set[str]) -> str | None:
    response = _request_json("/v1/models")
    models = response.get("data")
    if not isinstance(models, list):
        return "Broker model listing did not contain a model array."
    advertised_aliases: set[str] = set()
    for advertised_model in models:
        if not isinstance(advertised_model, dict):
            return "Broker model listing contained an invalid model object."
        alias = advertised_model.get("id")
        if not isinstance(alias, str) or not alias:
            return "Broker model listing contained an invalid model identifier."
        advertised_aliases.add(alias)
    missing_aliases = expected_aliases - advertised_aliases
    if missing_aliases:
        missing_names = ", ".join(sorted(missing_aliases))
        return f"Broker model listing is missing expected aliases: {missing_names}."
    return None


def _request_json(
    endpoint: str,
) -> dict[str, object]:
    response = request_llm_broker("GET", endpoint, timeout=_TIMEOUT_SECONDS)
    if response.status_code != HTTPStatus.OK:
        raise RuntimeError(f"{endpoint} returned HTTP {response.status_code}.")
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError(f"{endpoint} did not return a JSON object.")
    return result


LLM_PROBES = ProbeGroup(
    name="llm",
    probes=(
        llm_broker_alias_resolves,
        llm_requests_require_authorization,
        llm_requests_reject_invalid_authorization,
        llm_servers_are_ready,
        llm_models_are_available,
    ),
)
