"""Lightweight async-safe in-memory TTL cache for aviation API responses."""

import time
from typing import Any


class TTLCache:
    """Simple key-value cache with per-entry expiration in seconds."""

    def __init__(self, default_ttl: int = 30) -> None:
        self.default_ttl = default_ttl
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        duration = self.default_ttl if ttl is None else ttl
        self._store[key] = (time.monotonic() + duration, value)

    def clear(self) -> None:
        self._store.clear()

    def size(self) -> int:
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._store.items() if now >= exp]
        for k in expired:
            self._store.pop(k, None)
        return len(self._store)
