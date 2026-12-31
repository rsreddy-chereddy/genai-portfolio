"""Clocks. Everything time-based takes a clock, so the demo and tests run in virtual time."""
from __future__ import annotations

import time


class SimClock:
    """Virtual time: sleep() moves the clock and returns at once."""

    def __init__(self, now_ms: int = 0):
        self._now = now_ms

    def now_ms(self) -> int:
        return self._now

    def sleep_ms(self, ms: int) -> None:
        self._now += ms


class WallClock:
    """Real time, used by the local HTTP server."""

    def now_ms(self) -> int:
        return time.time_ns() // 1_000_000

    def sleep_ms(self, ms: int) -> None:
        time.sleep(ms / 1000)
