"""Append-only audit log with a hash chain.

Same idea as libs/aicommon AuditLogger, with three differences this project needs: an injected clock
(reproducible output), a chain head that can be stored elsewhere (detects removed tail entries), and
keyed pseudonyms for prompts and users (raw prompts are never written).
"""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

GENESIS = "GENESIS"


class AuditUnavailable(RuntimeError):
    pass


def _digest(entry: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()


def read_log(path: Path) -> list[dict[str, Any]]:
    try:
        entries = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as exc:
        raise AuditUnavailable(f"cannot read audit log: {exc}") from exc
    if not all(isinstance(e, dict) for e in entries):
        raise AuditUnavailable("audit log contains a line that is not a record")
    return entries


class AuditLog:
    def __init__(self, clock, path: Path | None = None, key: bytes = b"demo-only-pseudonym-key"):
        self._clock, self._path, self._key = clock, path, key
        self.entries: list[dict[str, Any]] = []
        self.head = GENESIS
        if path and path.exists():
            self.entries = read_log(path)
            if not verify(self.entries):
                raise AuditUnavailable("existing audit log fails verification")
            self.head = self.entries[-1]["hash"] if self.entries else GENESIS

    def pseudonym(self, value: str) -> str:
        return hmac.new(self._key, value.encode("utf-8", "backslashreplace"), hashlib.sha256).hexdigest()[:16]

    def write(self, event: str, request_id: str, details: dict[str, Any]) -> None:
        entry = {"seq": len(self.entries) + 1, "ts_ms": self._clock.now_ms(), "event": event,
                 "request_id": request_id, "details": details, "prev_hash": self.head}
        entry["hash"] = _digest(entry)
        if self._path:
            try:
                with self._path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, sort_keys=True) + "\n")
            except OSError as exc:
                raise AuditUnavailable(str(exc)) from exc
        self.entries.append(entry)
        self.head = entry["hash"]


def verify(entries: list[dict[str, Any]], expected_head: str | None = None) -> bool:
    """Detects edits, reordering and gaps. Pass a head saved elsewhere to detect a cut-off tail too."""
    prev = GENESIS
    for i, entry in enumerate(entries, 1):
        body = {k: v for k, v in entry.items() if k != "hash"}
        if entry.get("seq") != i or entry.get("prev_hash") != prev or _digest(body) != entry.get("hash"):
            return False
        prev = entry["hash"]
    return expected_head is None or prev == expected_head
