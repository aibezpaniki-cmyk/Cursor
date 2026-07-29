"""In-process LRU-ish cache for memory lookups."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Generic, TypeVar

from taipu.logger import get_memory_logger

T = TypeVar("T")


class MemoryCache(Generic[T]):
    """Simple bounded cache for hot memory queries."""

    def __init__(self, max_size: int = 256) -> None:
        self.max_size = max(8, int(max_size))
        self._data: OrderedDict[str, T] = OrderedDict()
        self.logger = get_memory_logger()

    def get(self, key: str) -> T | None:
        if key not in self._data:
            return None
        self._data.move_to_end(key)
        return self._data[key]

    def set(self, key: str, value: T) -> None:
        if key in self._data:
            self._data.move_to_end(key)
        self._data[key] = value
        while len(self._data) > self.max_size:
            self._data.popitem(last=False)

    def clear(self) -> None:
        self._data.clear()

    def stats(self) -> dict[str, Any]:
        return {"size": len(self._data), "max_size": self.max_size}
