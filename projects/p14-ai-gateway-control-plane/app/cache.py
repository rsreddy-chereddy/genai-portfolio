"""Exact-match response cache with tenant isolation, TTL and LRU eviction."""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    text: str
    model: str
    region: str
    tier: int
    expires_ms: int


def cache_key(**parts) -> str:
    """Every input that could change the answer or who may see it belongs in the key."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


class ResponseCache:
    def __init__(self, ttl_ms: int, max_entries: int):
        self.ttl_ms, self.max_entries = ttl_ms, max_entries
        self._data: OrderedDict[str, Entry] = OrderedDict()

    def get(self, key: str, now_ms: int) -> Entry | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        if now_ms >= entry.expires_ms:
            del self._data[key]
            return None
        self._data.move_to_end(key)
        return entry

    def put(self, key: str, text: str, model: str, region: str, tier: int, now_ms: int) -> None:
        self._data[key] = Entry(text, model, region, tier, now_ms + self.ttl_ms)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)
