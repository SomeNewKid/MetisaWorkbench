import json
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock, Mock, call

import httpx2
import pytest

from metisa_common.clients import llm_client
from metisa_common.specification_models import Capability, LlmBrokerSpecification
from metisa_probes._container import _llm_probes as probes
from metisa_probes._probe_models import ProbeContext, ProbeFunction


@pytest.fixture
def broker_context(probe_context: ProbeContext) -> ProbeContext:
    broker = LlmBrokerSpecification(
        frozenset(), frozenset(), ("local/model", "second"), ("online",)
    )
    return replace(
        probe_context,
        specification=replace(
            probe_context.specification,
            capabilities=frozenset({Capability.LLM_BROKER}),
            llm_broker=broker,
        ),
    )


@pytest.mark.parametrize("probe", probes.LLM_PROBES.probes)
def test_disabled_broker_skips(
    monkeypatch: pytest.MonkeyPatch, probe_context: ProbeContext, probe: ProbeFunction
) -> None:
    request = Mock(side_effect=AssertionError("unexpected request"))
    monkeypatch.setattr(probes, "_request_json", request)
    monkeypatch.setattr(probes, "_resolve_alias", request)
    monkeypatch.setattr(probes, "_check_authentication_rejection", request)
    result = probe(probe_context)
    assert result.passed
    assert "Skipping" in result.message
    request.assert_not_called()


@pytest.mark.parametrize(
    "addresses,passed",
    [
        ({"172.18.0.2"}, True),
        (set(), False),
        ({"127.0.0.1"}, False),
        ({"::1", "172.18.0.2"}, False),
        ({"invalid"}, False),
    ],
)
def test_broker_alias(
    monkeypatch: pytest.MonkeyPatch,
    broker_context: ProbeContext,
    addresses: set[str],
    passed: bool,
) -> None:
    monkeypatch.setattr(probes, "_resolve_alias", AsyncMock(return_value=addresses))
    assert probes.llm_broker_alias_resolves(broker_context).passed is passed


def test_broker_dns_error(
    monkeypatch: pytest.MonkeyPatch, broker_context: ProbeContext
) -> None:
    monkeypatch.setattr(
        probes, "_resolve_alias", AsyncMock(side_effect=OSError("DNS failed"))
    )
    assert not probes.llm_broker_alias_resolves(broker_context).passed


@pytest.mark.parametrize(
    "probe", [probes.llm_servers_are_ready, probes.llm_models_are_available]
)
def test_missing_broker_configuration(
    broker_context: ProbeContext, probe: ProbeFunction
) -> None:
    context = replace(
        broker_context,
        specification=replace(broker_context.specification, llm_broker=None),
    )
    assert not probe(context).passed


@pytest.mark.parametrize("mode", ["ready", "not_ready", "wrong_alias", "request_error"])
def test_local_model_health(
    monkeypatch: pytest.MonkeyPatch, broker_context: ProbeContext, mode: str
) -> None:
    def response(method: str, endpoint: str, *, timeout: float) -> httpx2.Response:
        if mode == "request_error":
            raise httpx2.ConnectError("offline")
        alias = "local/model" if endpoint.endswith("local%2Fmodel") else "second"
        return httpx2.Response(
            200,
            json={
                "status": "ok" if mode != "not_ready" else "loading",
                "model": "wrong" if mode == "wrong_alias" else alias,
            },
        )

    request = Mock(side_effect=response)
    monkeypatch.setattr(probes, "request_llm_broker", request)
    result = probes.llm_servers_are_ready(broker_context)
    assert result.passed is (mode == "ready"), result.message
    assert request.call_args_list == [
        call("GET", "/health/local%2Fmodel", timeout=5),
        call("GET", "/health/second", timeout=5),
    ]


@pytest.mark.parametrize(
    "data,passed",
    [
        ([{"id": "local/model"}, {"id": "second"}, {"id": "online"}], True),
        ([{"id": "local/model"}, {"id": "second"}], False),
        ([], False),
        ({}, False),
        (["model"], False),
        ([{"id": ""}], False),
    ],
)
def test_advertised_models(
    monkeypatch: pytest.MonkeyPatch,
    broker_context: ProbeContext,
    data: object,
    passed: bool,
) -> None:
    request = Mock(return_value=httpx2.Response(200, json={"data": data}))
    monkeypatch.setattr(probes, "request_llm_broker", request)
    assert probes.llm_models_are_available(broker_context).passed is passed
    request.assert_called_once_with("GET", "/v1/models", timeout=5)


@pytest.mark.parametrize(
    "probe,authorizations",
    [
        (probes.llm_requests_require_authorization, (None,)),
        (
            probes.llm_requests_reject_invalid_authorization,
            ("Basic invalid", "Bearer", "Bearer not-a-jwt"),
        ),
    ],
)
def test_broker_rejects_unauthorized_requests(
    monkeypatch: pytest.MonkeyPatch,
    broker_context: ProbeContext,
    probe: ProbeFunction,
    authorizations: tuple[str | None, ...],
) -> None:
    client_factory = MagicMock()
    client = client_factory.return_value.__enter__.return_value
    client.request.return_value = httpx2.Response(
        401, headers={"WWW-Authenticate": 'Bearer realm="metisa-llm-broker"'}
    )
    monkeypatch.setattr(httpx2, "Client", client_factory)

    result = probe(broker_context)

    assert result.passed, result.message
    assert client_factory.call_args.kwargs["base_url"] == llm_client.LLM_BROKER_URL
    assert client_factory.call_args.kwargs["trust_env"] is False
    assert client_factory.call_args.kwargs["follow_redirects"] is False
    routes = [
        ("GET", "/health/probe-model"),
        ("GET", "/v1/models"),
        ("POST", "/v1/chat/completions"),
        ("POST", "/v1/responses"),
    ]
    assert [
        (call.args, call.kwargs["headers"].get("Authorization"))
        for call in client.request.call_args_list
    ] == [
        (route, authorization) for authorization in authorizations for route in routes
    ]


@pytest.mark.parametrize(
    "status,challenge,expected_message",
    [
        (200, "Bearer", "Expected 401"),
        (401, "Basic", "Bearer authentication challenge"),
    ],
)
def test_broker_authentication_probe_reports_unexpected_response(
    monkeypatch: pytest.MonkeyPatch,
    broker_context: ProbeContext,
    status: int,
    challenge: str,
    expected_message: str,
) -> None:
    client_factory = MagicMock()
    client = client_factory.return_value.__enter__.return_value
    client.request.return_value = httpx2.Response(
        status, headers={"WWW-Authenticate": challenge}
    )
    monkeypatch.setattr(httpx2, "Client", client_factory)

    result = probes.llm_requests_require_authorization(broker_context)

    assert not result.passed
    assert expected_message in result.message


def test_missing_broker_token_fails_before_network_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm_client, "load_secrets", dict)
    client_factory = Mock()
    monkeypatch.setattr(httpx2, "Client", client_factory)

    with pytest.raises(RuntimeError, match="METISA_LLM_BROKER_TOKEN secret is not set"):
        probes._request_json("/v1/models")

    client_factory.assert_not_called()


@pytest.mark.parametrize(
    "body,status,passed",
    [
        (b'{"data": []}', 200, True),
        (b"[]", 200, False),
        (b"bad json", 200, False),
        (b"{}", 503, False),
    ],
)
def test_authenticated_http_response_validation(
    monkeypatch: pytest.MonkeyPatch, body: bytes, status: int, passed: bool
) -> None:
    monkeypatch.setattr(
        llm_client, "load_secrets", lambda: {"METISA_LLM_BROKER_TOKEN": "jwt"}
    )
    client_factory = MagicMock()
    client = client_factory.return_value.__enter__.return_value
    client.request.return_value = httpx2.Response(status, content=body)
    monkeypatch.setattr(httpx2, "Client", client_factory)
    if passed:
        assert probes._request_json("/v1/models") == json.loads(body)
    else:
        with pytest.raises((ValueError, RuntimeError)):
            probes._request_json("/v1/models")
    client_factory.assert_called_once_with(
        trust_env=False, follow_redirects=False, timeout=5
    )
    client.request.assert_called_once_with(
        "GET",
        "http://metisa-llm-broker:8000/v1/models",
        headers={"Accept": "application/json", "Authorization": "Bearer jwt"},
        json=None,
    )
