"""OpenAI-chat-compatible provider driven purely by config data."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from taipu.errors import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTransientError,
)
from taipu.logger import get_logger
from taipu.providers.base_provider import BaseProvider
from taipu.providers.settings import ProviderConfig

if TYPE_CHECKING:
    from taipu.processor import Publication

# Mirror telegram_client._GET_RETRY: GET-only adapter retries; POST is never auto-retried.
_GET_RETRY = Retry(
    total=3,
    connect=3,
    read=3,
    status=3,
    backoff_factor=0.5,
    status_forcelist=(500, 502, 503, 504),
    allowed_methods=frozenset({"GET"}),
    raise_on_status=False,
)


class OpenAICompatibleProvider(BaseProvider):
    """Rewrite publication text via any OpenAI-compatible ``/chat/completions`` API."""

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.logger = get_logger()
        self._session = self._build_session()
        self._closed = False

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        adapter = HTTPAdapter(max_retries=_GET_RETRY)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._session.close()

    def rewrite(self, publication: Publication, prompt: str) -> Publication:
        """Return a copy of ``publication`` with rewritten ``text`` only."""
        if self._closed:
            raise ProviderTransientError(f"{self.config.name}: provider session is closed")
        rewritten = self._chat_completion(prompt)
        updated = replace(publication, text=rewritten)
        self.logger.info("%s rewrite succeeded: %s", self.config.name, publication.url)
        return updated

    def _chat_completion(self, prompt: str) -> str:
        if not str(prompt or "").strip():
            raise ProviderTransientError(f"{self.config.name}: prompt is empty")

        api_key = self.config.resolved_api_key()
        if not api_key:
            raise ProviderAuthError(f"{self.config.name}: API key is not configured")

        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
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
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }

        try:
            response = self._session.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.config.timeout,
            )
        except requests.Timeout as exc:
            raise ProviderTransientError(f"{self.config.name}: request timed out") from exc
        except requests.RequestException as exc:
            raise ProviderTransientError(f"{self.config.name}: request failed: {exc}") from exc

        if response.status_code in {401, 403}:
            raise ProviderAuthError(
                f"{self.config.name}: HTTP {response.status_code}: {response.text[:500]}"
            )
        if response.status_code == 429:
            retry_after = _parse_retry_after(response)
            raise ProviderRateLimitError(
                f"{self.config.name}: HTTP 429: {response.text[:500]}",
                retry_after=retry_after,
            )
        if response.status_code >= 500:
            raise ProviderTransientError(
                f"{self.config.name}: HTTP {response.status_code}: {response.text[:500]}"
            )
        if response.status_code >= 400:
            raise ProviderTransientError(
                f"{self.config.name}: HTTP {response.status_code}: {response.text[:500]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderTransientError(f"{self.config.name}: invalid JSON response") from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            self.logger.error("%s: unexpected response shape: %s", self.config.name, data)
            raise ProviderTransientError(f"{self.config.name}: unexpected response shape") from exc

        text = str(content or "").strip()
        if not text:
            raise ProviderTransientError(f"{self.config.name}: empty rewrite result")
        return text


def _parse_retry_after(response: requests.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None
