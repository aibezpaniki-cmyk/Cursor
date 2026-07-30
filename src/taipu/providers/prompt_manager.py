"""Load, cache, and render prompt templates from the prompts/ directory."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from taipu.logger import get_logger
from taipu.paths import resolve_project_root


class PromptNotFoundError(FileNotFoundError):
    """Raised when a prompt template file cannot be found."""

    def __init__(self, name: str, path: Path) -> None:
        self.name = name
        self.path = path
        super().__init__(f"Prompt not found: {name!r}. Expected file: {path}")


@dataclass(slots=True)
class _CacheEntry:
    """Cached prompt file content with filesystem mtime."""

    content: str
    mtime_ns: int


class PromptManager:
    """
    Manage UTF-8 prompt templates stored as ``*.txt`` files.

    Templates support placeholders:
    ``{{text}}``, ``{{title}}``, ``{{source}}``, ``{{url}}``, ``{{date}}``.

    Content is cached in memory and automatically reloaded when the file
    modification time changes.
    """

    DEFAULT_VARIABLES = ("text", "title", "source", "url", "date")

    def __init__(self, prompts_dir: str | Path | None = None) -> None:
        self.logger = get_logger()
        if prompts_dir is None:
            prompts_dir = resolve_project_root() / "prompts"
        self.prompts_dir = Path(prompts_dir)
        self._cache: dict[str, _CacheEntry] = {}

    def _prompt_path(self, name: str) -> Path:
        clean = str(name or "").strip()
        if not clean:
            raise PromptNotFoundError(name or "", self.prompts_dir / "<empty>.txt")
        if clean.endswith(".txt"):
            clean = clean[:-4]
        # Prevent path traversal: only a plain file name is allowed.
        candidate = Path(clean).name
        return self.prompts_dir / f"{candidate}.txt"

    def load(self, name: str) -> str:
        """
        Load a prompt template by name (without path).

        Reloads from disk when the file mtime changes.
        """
        path = self._prompt_path(name)
        if not path.is_file():
            self.logger.error("Prompt file missing: %s", path)
            raise PromptNotFoundError(name, path)

        try:
            mtime_ns = path.stat().st_mtime_ns
        except OSError as exc:
            self.logger.error("Unable to stat prompt file %s: %s", path, exc)
            raise PromptNotFoundError(name, path) from exc

        cached = self._cache.get(path.stem)
        if cached is not None and cached.mtime_ns == mtime_ns:
            self.logger.debug("Prompt cache hit: %s", path.stem)
            return cached.content

        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            self.logger.error("Unable to read prompt file %s: %s", path, exc)
            raise PromptNotFoundError(name, path) from exc

        self._cache[path.stem] = _CacheEntry(content=content, mtime_ns=mtime_ns)
        self.logger.info("Prompt loaded: %s (%s bytes)", path.stem, len(content))
        return content

    def render(self, name: str, variables: Mapping[str, str] | None = None) -> str:
        """
        Load ``name`` and substitute ``{{key}}`` placeholders.

        Unknown placeholders are left unchanged.
        """
        template = self.load(name)
        values = {key: "" for key in self.DEFAULT_VARIABLES}
        if variables:
            for key, value in variables.items():
                values[str(key)] = "" if value is None else str(value)

        rendered = template
        for key, value in values.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", value)
        return rendered

    def version(self, name: str) -> str:
        """Return a short fingerprint of the on-disk template (mtime + sha256)."""

        path = self._prompt_path(name)
        content = self.load(name)
        digest = hashlib.sha256(content.encode()).hexdigest()[:16]
        try:
            mtime_ns = path.stat().st_mtime_ns
        except OSError:
            mtime_ns = 0
        return f"{mtime_ns}:{digest}"

    def clear_cache(self) -> None:
        """Drop all cached prompt contents."""
        self._cache.clear()
        self.logger.debug("Prompt cache cleared")
