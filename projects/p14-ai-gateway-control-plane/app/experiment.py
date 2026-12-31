"""Run one workload under different settings and compare cost, latency and availability.

The simulation is a closed loop with one client: requests never overlap, so queueing is not modelled.
"""
from __future__ import annotations

from dataclasses import asdict

from .audit import AuditLog
from .clock import SimClock
from .config import Config
from .gateway import Gateway, with_settings
from .models import Request, Response
from .providers import MockProvider
from .telemetry import percentile
from .workload import generate

THINK_MS = 500
OUTAGE = range(200, 400)              # request indexes during which one provider hangs

ROUTING = (
    ("quality first, no cache", {"strategy": "quality", "cache_enabled": False}),
    ("quality first + cache", {"strategy": "quality"}),
    ("balanced, no cache", {"strategy": "balanced", "cache_enabled": False}),
    ("balanced + cache", {"strategy": "balanced"}),
    ("lowest cost + cache", {"strategy": "cost"}),
    ("lowest latency + cache", {"strategy": "latency"}),
)
RESILIENCE = (
    ("no fallback, no breaker", {"fallback_enabled": False, "breaker_enabled": False}),
    ("fallback only", {"breaker_enabled": False}),
    ("fallback + circuit breaker", {}),
)


def replay(cfg: Config, requests: list[Request], outage: str | None = None) -> list[Response]:
    clock = SimClock()
    provider = MockProvider(clock)
    gateway = Gateway(cfg, provider, clock, AuditLog(clock))
    out = []
    for i, req in enumerate(requests):
        if outage:
            provider.set_fault(outage, "hang" if i in OUTAGE else None)
        out.append(gateway.handle(req))
        clock.sleep_ms(THINK_MS)
    return out


def summarize(responses: list[Response]) -> dict:
    allowed = [r for r in responses if r.status != "denied"]
    ok = [r for r in allowed if r.status == "ok"]
    latencies = [r.latency_ms for r in allowed]
    cost = sum(r.cost_micro_usd for r in responses)
    return {
        "requests": len(responses), "denied_by_policy": len(responses) - len(allowed),
        "answered": len(ok), "failed": len(allowed) - len(ok),
        "success_pct": round(100 * len(ok) / len(allowed), 1),
        "cache_hit_pct": round(100 * sum(r.cache_hit for r in ok) / max(1, len(ok)), 1),
        "fell_back": sum(len(r.attempts) > 1 for r in ok),
        "p50_ms": percentile(latencies, 50), "p95_ms": percentile(latencies, 95),
        "usd_per_1k_answers": round(cost / max(1, len(ok)) / 1000, 3),
        "mean_tier": round(sum(r.tier for r in ok) / max(1, len(ok)), 2),
    }


def run(cfg: Config) -> dict:
    requests = generate()
    routing = {name: summarize(replay(with_settings(cfg, **change), requests)) for name, change in ROUTING}
    resilience = {}
    for name, change in RESILIENCE:
        variant = with_settings(cfg, strategy="balanced", cache_enabled=False, **change)
        window = replay(variant, requests, outage="nimbus")[OUTAGE.start:OUTAGE.stop]
        resilience[name] = summarize(window)
    return {"note": "Simulated with fictional prices and latencies. Not a benchmark of any real model.",
            "workload_sample": asdict(requests[0]), "routing": routing, "nimbus_outage_window": resilience}


def render(result: dict) -> str:
    def table(rows: dict[str, dict], cols: list[tuple[str, str]]) -> list[str]:
        out = [f"{'':<28}" + "".join(f"{title:>12}" for _, title in cols)]
        out += [f"{name:<28}" + "".join(f"{row[key]:>12}" for key, _ in cols) for name, row in rows.items()]
        return out

    first = next(iter(result["routing"].values()))
    return "\n".join([
        result["note"], "",
        f"A. Routing and caching: {first['requests']} synthetic requests, "
        f"{first['denied_by_policy']} denied by policy in every run", "",
        *table(result["routing"], [("usd_per_1k_answers", "USD/1k ans"), ("p50_ms", "p50 ms"), ("p95_ms", "p95 ms"),
                                   ("cache_hit_pct", "cache hit %"), ("mean_tier", "mean tier"),
                                   ("success_pct", "success %")]),
        "", f"B. Provider 'nimbus' hangs for {len(OUTAGE)} requests (balanced routing, cache off); outage window only", "",
        *table(result["nimbus_outage_window"], [("success_pct", "success %"), ("failed", "failed"),
                                                ("fell_back", "fell back"), ("p50_ms", "p50 ms"),
                                                ("p95_ms", "p95 ms"), ("usd_per_1k_answers", "USD/1k ans")]),
        "", "Percentiles cover all requests that policy allowed, including failures. Mean tier is the configured",
        "model tier (1-5), not measured answer quality.", ""])
