"""Metrics and trace spans. Labels are low-cardinality and never contain prompt text."""
from __future__ import annotations

from collections import Counter
from math import ceil


def percentile(values: list[int], p: float) -> int:
    """Nearest-rank percentile."""
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[max(0, ceil(len(ordered) * p / 100) - 1)]


class Metrics:
    BUCKETS = (100, 500, 1000, 2500, 5000, 10000, 20000)

    def __init__(self):
        self.counters: Counter[tuple[str, tuple[tuple[str, str], ...]]] = Counter()
        self._buckets: Counter[int] = Counter()
        self._sum = self._count = 0

    def inc(self, name: str, value: int = 1, **labels: str) -> None:
        self.counters[(name, tuple(sorted(labels.items())))] += value

    def observe_latency(self, ms: int) -> None:
        self._sum += ms
        self._count += 1
        for b in self.BUCKETS:
            if ms <= b:
                self._buckets[b] += 1

    def render(self) -> str:
        """Prometheus text format."""
        lines, last = [], ""
        for (name, labels), value in sorted(self.counters.items()):
            if name != last:
                lines.append(f"# TYPE {name} counter")
                last = name
            label_text = ",".join(f'{k}="{v}"' for k, v in labels)
            lines.append(f"{name}{{{label_text}}} {value}" if labels else f"{name} {value}")
        lines.append("# TYPE gateway_latency_ms histogram")
        lines += [f'gateway_latency_ms_bucket{{le="{b}"}} {self._buckets[b]}' for b in self.BUCKETS]
        lines += [f'gateway_latency_ms_bucket{{le="+Inf"}} {self._count}',
                  f"gateway_latency_ms_sum {self._sum}", f"gateway_latency_ms_count {self._count}"]
        return "\n".join(lines) + "\n"


class Trace:
    def __init__(self, clock):
        self._clock = clock
        self.start = clock.now_ms()
        self.spans: list[dict] = []

    def add(self, name: str, started_ms: int, **attrs) -> None:
        now = self._clock.now_ms()
        self.spans.append({"span": name, "start_ms": started_ms - self.start,
                           "duration_ms": now - started_ms, **attrs})

    def elapsed(self) -> int:
        return self._clock.now_ms() - self.start
