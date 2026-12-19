"""Minimal Groq chat-completions client (OpenAI-compatible endpoint)."""

import json
from typing import Any

import httpx

from app.config import Settings


class GroqError(RuntimeError):
    """Groq could not be reached or returned an unusable response."""


class GroqClient:
    """Calls Groq chat completions and returns a parsed JSON object.

    The API key is held in a private attribute and never appears in reprs or
    error messages.
    """

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        api_base: str = "https://api.groq.com/openai/v1",
        client: httpx.Client | None = None,
        timeout: float = 20.0,
    ) -> None:
        key = api_key.strip()
        if not key:
            raise ValueError("api_key is required")
        if not model.strip():
            raise ValueError("model is required")
        self._api_key = key
        self._model = model.strip()
        self._api_base = api_base.rstrip("/")
        self._client = client or httpx.Client(timeout=timeout)

    def __repr__(self) -> str:
        return f"GroqClient(model={self._model!r}, api_base={self._api_base!r})"

    @property
    def model(self) -> str:
        return self._model

    def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int = 900,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        try:
            response = self._client.post(
                f"{self._api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise GroqError(f"Groq request failed: {exc}") from exc
        if response.status_code >= 400:
            detail = response.text.strip()[:300]
            raise GroqError(f"Groq returned HTTP {response.status_code}: {detail}")
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise GroqError("Groq response was missing message content") from exc
        if not isinstance(content, str):
            raise GroqError("Groq message content was not text")
        return _parse_json_content(content)


def _parse_json_content(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise GroqError("Groq returned invalid JSON content") from exc
    if not isinstance(parsed, dict):
        raise GroqError("Groq JSON content must be an object")
    return parsed


def build_groq_client(settings: Settings) -> GroqClient | None:
    """Return a configured Groq client, or None when no key is set."""
    secret = settings.groq_api_key
    if secret is None:
        return None
    key = secret.get_secret_value().strip()
    if not key:
        return None
    return GroqClient(
        api_key=key,
        model=settings.groq_model,
        api_base=settings.groq_api_base,
        timeout=settings.groq_timeout_seconds,
    )
