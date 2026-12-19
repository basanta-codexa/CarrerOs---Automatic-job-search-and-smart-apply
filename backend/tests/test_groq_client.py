import json

import httpx
import pytest

from app.config import Settings
from app.integrations.llm.groq import GroqClient, GroqError, build_groq_client

SECRET = "gsk_test_secret_key_123456"


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_complete_json_parses_content_and_sends_auth() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("authorization")
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '```json\n{"titles": ["AI Engineer", '
                                '"ML Engineer"]}\n```'
                            )
                        }
                    }
                ]
            },
        )

    client = GroqClient(
        api_key=SECRET,
        model="openai/gpt-oss-20b",
        client=_client(handler),
    )
    result = client.complete_json(system="sys", user="hi")

    assert result == {"titles": ["AI Engineer", "ML Engineer"]}
    assert seen["path"] == "/openai/v1/chat/completions"
    assert seen["auth"] == f"Bearer {SECRET}"
    assert seen["payload"]["response_format"] == {"type": "json_object"}
    assert seen["payload"]["model"] == "openai/gpt-oss-20b"


def test_http_error_raises_groq_error_without_leaking_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    client = GroqClient(api_key=SECRET, model="m", client=_client(handler))

    with pytest.raises(GroqError) as exc_info:
        client.complete_json(system="s", user="u")

    assert "HTTP 429" in str(exc_info.value)
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(client)


def test_network_error_raises_groq_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    client = GroqClient(api_key=SECRET, model="m", client=_client(handler))

    with pytest.raises(GroqError):
        client.complete_json(system="s", user="u")


def test_invalid_or_non_object_content_raises_groq_error() -> None:
    def handler_invalid(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "not json"}}]}
        )

    client = GroqClient(api_key=SECRET, model="m", client=_client(handler_invalid))
    with pytest.raises(GroqError):
        client.complete_json(system="s", user="u")

    def handler_array(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "[1, 2]"}}]}
        )

    client = GroqClient(api_key=SECRET, model="m", client=_client(handler_array))
    with pytest.raises(GroqError):
        client.complete_json(system="s", user="u")


def test_blank_api_key_or_model_rejected() -> None:
    with pytest.raises(ValueError):
        GroqClient(api_key="  ", model="m")
    with pytest.raises(ValueError):
        GroqClient(api_key=SECRET, model=" ")


def test_build_client_none_without_key() -> None:
    settings = Settings(_env_file=None)

    assert build_groq_client(settings) is None


def test_build_client_uses_settings_and_hides_key() -> None:
    settings = Settings(_env_file=None, groq_api_key=SECRET)

    client = build_groq_client(settings)

    assert client is not None
    assert client.model == "openai/gpt-oss-20b"
    assert SECRET not in repr(client)
    assert SECRET not in repr(settings)
