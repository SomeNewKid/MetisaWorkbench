"""Open authenticated connections to the LLM Broker sidecar."""

from __future__ import annotations

from typing import TYPE_CHECKING

from metisa_common.secrets_helper import load_secrets

if TYPE_CHECKING:
    import httpx2
    from openai import AsyncOpenAI

LLM_BROKER_URL = "http://metisa-llm-broker:8000"

_TOKEN_SECRET = "METISA_LLM_BROKER_TOKEN"


def open_llm_broker() -> AsyncOpenAI:
    """Create an async OpenAI client for use in an async with block."""
    import httpx2
    from openai import AsyncOpenAI

    token = _load_broker_token()
    http_client = httpx2.AsyncClient(
        trust_env=False,
        follow_redirects=False,
    )

    return AsyncOpenAI(
        base_url=f"{LLM_BROKER_URL}/v1",
        api_key=token,
        http_client=http_client,
    )


def request_llm_broker(
    method: str,
    path: str,
    *,
    timeout: float | httpx2.Timeout,
    json_body: dict[str, object] | None = None,
) -> httpx2.Response:
    """Send an authenticated request to a broker route."""
    import httpx2

    if not path.startswith("/") or path.startswith("//"):
        raise ValueError("Expected a broker route beginning with '/'.")

    token = _load_broker_token()
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}",
    }
    url = f"{LLM_BROKER_URL}{path}"

    with httpx2.Client(
        trust_env=False,
        follow_redirects=False,
        timeout=timeout,
    ) as client:
        response = client.request(method, url, headers=headers, json=json_body)

    return response


def _load_broker_token() -> str:
    secrets = load_secrets()
    token = secrets.get(_TOKEN_SECRET)
    if not token:
        raise RuntimeError(f"{_TOKEN_SECRET} secret is not set.")
    return token
