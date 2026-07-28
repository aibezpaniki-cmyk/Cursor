"""Settings and helpers shared by AI providers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from logger import get_logger
from providers.prompt import REWRITE_SYSTEM_PROMPT


@dataclass(slots=True)
class ProviderConfig:
    """Connection settings for one AI provider."""

    name: str
    api_key: str
    base_url: str
    model: str
    enabled: bool = True
    timeout: int = 60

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
        )

    def is_ready(self) -> bool:
        """Return True when the provider can be called."""
        return bool(self.enabled and self.api_key and self.base_url and self.model)


def openai_chat_rewrite(
    *,
    provider_name: str,
    config: ProviderConfig,
    source_text: str,
    extra_headers: dict[str, str] | None = None,
) -> str:
    """
    Call an OpenAI-compatible ``/chat/completions`` endpoint.

    Returns rewritten text or raises ``RuntimeError`` on failure.
    """
    logger = get_logger()
    if not source_text.strip():
        raise RuntimeError(f"{provider_name}: source text is empty")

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
            {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
            {"role": "user", "content": source_text},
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
        raise RuntimeError(
            f"{provider_name}: HTTP {response.status_code}: {response.text[:500]}"
        )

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
