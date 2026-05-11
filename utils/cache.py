"""
utils/cache.py
Simple TTL-based in-memory cache.
"""

import time
from typing import Any, Optional
from core.logger import setup_logger

logger = setup_logger("cache")


class TTLCache:
    """
    Thread-safe in-memory key-value cache with TTL expiry.
    """

    def __init__(self, default_ttl: int = 300):
        self._store: dict[str, tuple[Any, float]] = {}
        self.default_ttl = default_ttl

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        ttl = ttl if ttl is not None else self.default_ttl
        expires_at = time.time() + ttl
        self._store[key] = (value, expires_at)

    def get(self, key: str) -> Optional[Any]:
        if key not in self._store:
            return None
        value, expires_at = self._store[key]
        if time.time() > expires_at:
            del self._store[key]
            return None
        return value

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()
        logger.debug("Cache cleared.")

    def purge_expired(self) -> int:
        now = time.time()
        expired = [k for k, (_, exp) in self._store.items() if now > exp]
        for k in expired:
            del self._store[k]
        return len(expired)

    def __len__(self) -> int:
        self.purge_expired()
        return len(self._store)

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None
