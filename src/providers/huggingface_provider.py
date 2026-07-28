"""HuggingFace Inference API provider."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, TYPE_CHECKING

import requests

from logger import get_logger
from providers.base_provider import BaseProvider
from providers.prompt import REWRITE_SYSTEM_PROMPT
from providers.settings import ProviderConfig, openai_chat_rewrite

if TYPE_CHECKING:
    from processor import Publication


class HuggingFaceProvider(BaseProvider):
    """
    Rewrite publication text via HuggingFace.

    Supports:
    - OpenAI-compatible base URLs (``.../v1`` + chat completions)
    - Classic Inference API (``api-inference.huggingface.co/models/{model}``)
    """

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.logger = get_logger()

    def rewrite(self, publication: Publication) -> Publication:
        """Return a copy of ``publication`` with rewritten ``text`` only."""
        source = (publication.text or publication.title or "").strip()
        if self._is_openai_compatible():
            rewritten = openai_chat_rewrite(
                provider_name="huggingface",
                config=self.config,
                source_text=source,
            )
        else:
            rewritten = self._inference_api_rewrite(source)

        updated = replace(publication, text=rewritten)
        self.logger.info("HuggingFaceProvider rewrite succeeded: %s", publication.url)
        return updated

    def _is_openai_compatible(self) -> bool:
        base = self.config.base_url.lower()
        return base.endswith("/v1") or "/v1/" in f"{base}/"

    def _inference_api_rewrite(self, source_text: str) -> str:
        if not source_text.strip():
            raise RuntimeError("huggingface: source text is empty")

        base = self.config.base_url.rstrip("/")
        if base.endswith("/models"):
            url = f"{base}/{self.config.model}"
        else:
            url = f"{base}/models/{self.config.model}"

        prompt = (
            f"{REWRITE_SYSTEM_PROMPT}\n\n"
            f"Текст:\n{source_text}"
        )
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": 400,
                "return_full_text": False,
                "temperature": 0.3,
            },
        }

        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.config.timeout,
            )
        except requests.Timeout as exc:
            raise RuntimeError("huggingface: request timed out") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"huggingface: request failed: {exc}") from exc

        if response.status_code >= 400:
            raise RuntimeError(
                f"huggingface: HTTP {response.status_code}: {response.text[:500]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("huggingface: invalid JSON response") from exc

        text = self._extract_generated_text(data)
        if not text:
            raise RuntimeError("huggingface: empty rewrite result")
        return text

    def _extract_generated_text(self, data: Any) -> str:
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, dict):
                return str(first.get("generated_text", "")).strip()
        if isinstance(data, dict):
            if "generated_text" in data:
                return str(data.get("generated_text", "")).strip()
            if "error" in data:
                raise RuntimeError(f"huggingface: {data['error']}")
        return ""
