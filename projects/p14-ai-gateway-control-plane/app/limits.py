"""Per-tenant rate limit, daily budget and per-provider circuit breaker (in-process state)."""
from __future__ import annotations

from .config import Config

DAY_MS = 86_400_000


class RateLimiter:
    """Token bucket: holds up to `rpm` tokens and refills continuously."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._state: dict[str, tuple[float, int]] = {}

    def allow(self, tenant: str, now_ms: int) -> bool:
        rpm = self._cfg.tenants[tenant].rpm
        tokens, last = self._state.get(tenant, (float(rpm), now_ms))
        tokens = min(rpm, tokens + (now_ms - last) * rpm / 60_000)
        ok = tokens >= 1
        self._state[tenant] = (tokens - 1 if ok else tokens, now_ms)
        return ok


class Budget:
    """Reserve the worst case before calling a provider, then settle the actual cost."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._used: dict[tuple[str, int], int] = {}

    def remaining(self, tenant: str, now_ms: int) -> int:
        return self._cfg.tenants[tenant].budget_micro_usd - self._used.get((tenant, now_ms // DAY_MS), 0)

    def reserve(self, tenant: str, amount: int, now_ms: int) -> tuple[str, int]:
        if amount > self.remaining(tenant, now_ms):
            raise ValueError("reservation exceeds budget")
        key = (tenant, now_ms // DAY_MS)
        self._used[key] = self._used.get(key, 0) + amount
        return key                    # settle against the day of the reservation

    def settle(self, key: tuple[str, int], reserved: int, actual: int) -> None:
        self._used[key] += actual - reserved


class CircuitBreaker:
    """closed -> open after N consecutive failures -> one probe after a wait -> closed or open."""

    def __init__(self, threshold: int, open_ms: int, enabled: bool = True):
        self.threshold, self.open_ms, self.enabled = threshold, open_ms, enabled
        self._failures: dict[str, int] = {}
        self._opened: dict[str, int] = {}

    def state(self, provider: str, now_ms: int) -> str:
        if not self.enabled or provider not in self._opened:
            return "closed"
        return "half_open" if now_ms - self._opened[provider] >= self.open_ms else "open"

    def available(self, provider: str, now_ms: int) -> bool:
        return self.state(provider, now_ms) != "open"

    def success(self, provider: str) -> None:
        self._failures.pop(provider, None)
        self._opened.pop(provider, None)

    def failure(self, provider: str, now_ms: int) -> None:
        self._failures[provider] = self._failures.get(provider, 0) + 1
        if self._failures[provider] >= self.threshold:
            self._opened[provider] = now_ms
