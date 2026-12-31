"""Provider interface and a deterministic mock. No code in this project calls a real model."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol

from .config import Model


class ProviderError(Exception):
    """kind: timeout | error | throttled (try another provider) or rejected (do not)."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind

    @property
    def retryable(self) -> bool:
        return self.kind != "rejected"


@dataclass(frozen=True)
class Completion:
    text: str
    output_tokens: int


class Provider(Protocol):
    def complete(self, model: Model, region: str, task: str, prompt: str, *, typical_output: int,
                 max_output_tokens: int, timeout_ms: int) -> Completion: ...


_CANNED = {
    "classify": "category=billing; confidence=high",
    "summarize": "Three-point summary of the supplied text (canned mock answer).",
    "draft": "Draft reply for the agent to review (canned mock answer).",
    "reason": "Step-by-step comparison with a recommendation (canned mock answer).",
}
FAULTS = ("error", "hang", "throttle", "reject", "leak")


class MockProvider:
    """Same input, same output, tokens and latency. Faults are switched on by name.

    The text is a stub. Token counts are simulated, so they do not match the length of the text.
    """

    def __init__(self, clock):
        self._clock = clock
        self.faults: dict[str, str] = {}
        self.calls: list[tuple[str, str, str]] = []      # (model, region, prompt) as received

    def set_fault(self, provider: str, kind: str | None) -> None:
        if kind is None:
            self.faults.pop(provider, None)
        elif kind in FAULTS:
            self.faults[provider] = kind
        else:
            raise ValueError(f"unknown fault {kind}")

    def complete(self, model: Model, region: str, task: str, prompt: str, *, typical_output: int,
                 max_output_tokens: int, timeout_ms: int) -> Completion:
        self.calls.append((model.name, region, prompt))
        fault = self.faults.get(model.provider)
        if fault == "hang":
            self._clock.sleep_ms(timeout_ms)
            raise ProviderError("timeout")
        if fault in ("error", "throttle", "reject"):
            self._clock.sleep_ms(50)
            raise ProviderError({"error": "error", "throttle": "throttled", "reject": "rejected"}[fault])

        digest = hashlib.sha256(f"{model.name}|{task}|{prompt}".encode()).digest()
        tokens = min(max_output_tokens, max(1, typical_output * (80 + digest[0] % 41) // 100))   # +/- 20%
        latency = model.expected_ms(tokens) * (90 + digest[1] % 31) // 100                       # -10..+20%
        if latency > timeout_ms:
            self._clock.sleep_ms(timeout_ms)
            raise ProviderError("timeout")
        self._clock.sleep_ms(latency)
        text = f"[mock:{model.name}] {_CANNED.get(task, 'Canned mock answer.')}"
        if fault == "leak":
            text += " Card on file: 4111 1111 1111 1111."                  # well-known test number
        return Completion(text, tokens)
