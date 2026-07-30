"""Settings and helpers shared by AI providers."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import requests

from taipu.logger import get_logger


@dataclass(slots=True)
class ProviderConfig:
    """Connection settings for one AI provider."""

    name: str
    api_key: str
    base_url: str
    model: str
    enabled: bool = True
    timeout: int = 60
    api_key_env: str = ""
    max_tokens: int = 4096
    temperature: float = 0.3
    provider_type: str = ""

    @classmethod
    def from_dict(cls, name: str, raw: dict[str, Any] | None) -> ProviderConfig:
        data = raw if isinstance(raw, dict) else {}
        return cls(
            name=name,
            api_key=str(data.get("api_key", "") or "").strip(),
            base_url=str(data.get("base_url", "") or "").strip().rstrip("/"),
            model=str(data.get("model", "") or "").strip(),
            enabled=bool(data.get("enabled", True)),
            timeout=int(data.get("timeout", 60) or 60),
            api_key_env=str(data.get("api_key_env", "") or "").strip(),
            max_tokens=int(data.get("max_tokens", 4096) or 4096),
            temperature=float(data.get("temperature", 0.3) or 0.3),
            provider_type=str(data.get("type", "") or "").strip().lower(),
        )

    def resolved_api_key(self) -> str:
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.environ.get(self.api_key_env, "").strip()
        return ""

    def is_ready(self) -> bool:
        """Return True when the provider can be called."""
        has_key = bool(self.api_key or self.api_key_env)
        return bool(self.enabled and self.base_url and self.model and has_key)


def openai_chat_rewrite(
    *,
    provider_name: str,
    config: ProviderConfig,
    prompt: str,
    extra_headers: dict[str, str] | None = None,
) -> str:
    """
    Call an OpenAI-compatible ``/chat/completions`` endpoint.

    ``prompt`` is the fully rendered template from ``PromptManager``.
    Returns model output text or raises ``RuntimeError`` on failure.
    """
    logger = get_logger()
    if not str(prompt or "").strip():
        raise RuntimeError(f"{provider_name}: prompt is empty")

    url = f"{config.base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    payload = {
        "model": config.model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Follow the user instructions exactly. "
                    "Return only the final result text without explanations."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=config.timeout,
        )
    except requests.Timeout as exc:
        raise RuntimeError(f"{provider_name}: request timed out") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"{provider_name}: request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RuntimeError(f"{provider_name}: HTTP {response.status_code}: {response.text[:500]}")

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError(f"{provider_name}: invalid JSON response") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        logger.error("%s: unexpected response shape: %s", provider_name, data)
        raise RuntimeError(f"{provider_name}: unexpected response shape") from exc

    text = str(content or "").strip()
    if not text:
        raise RuntimeError(f"{provider_name}: empty rewrite result")
    return text
