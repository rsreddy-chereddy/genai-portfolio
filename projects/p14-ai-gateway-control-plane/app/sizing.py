"""Back-of-envelope sizing from config/sizing.toml. Arithmetic on assumptions, not a load test."""
from __future__ import annotations

import tomllib
from math import ceil

from .config import ROOT, Config


def calculate(cfg: Config, a: dict) -> dict:
    avg_rps = a["requests_per_day"] / 86_400
    peak_rps = avg_rps * a["peak_to_average"]
    in_flight = peak_rps * a["avg_latency_s"]                       # Little's law: L = arrival rate x time
    replicas = ceil(in_flight / (a["in_flight_per_replica"] * a["target_utilisation"])) + a["spare_replicas"]
    calls = a["requests_per_day"] * (1 - a["cache_hit_rate"])
    spend = {}
    for name, mix in a["mix"].items():
        if abs(sum(mix.values()) - 1) > 1e-9:
            raise ValueError(f"mix {name} must sum to 1")
        per_call = sum(share * (cfg.models[m].input_cost(a["avg_input_tokens"])
                                + cfg.models[m].output_cost(a["avg_output_tokens"])) for m, share in mix.items())
        spend[name] = {"usd_per_call": per_call / 1e6, "usd_per_30_days_no_cache": per_call * a["requests_per_day"] * 30 / 1e6,
                       "usd_per_30_days_with_cache": per_call * calls * 30 / 1e6}
    audit_gb_day = a["requests_per_day"] * a["audit_events_per_request"] * a["audit_bytes_per_event"] / 1e9
    return {"avg_rps": avg_rps, "peak_rps": peak_rps, "peak_in_flight": in_flight, "replicas": replicas,
            "peak_provider_tokens_per_min": peak_rps * 60 * (1 - a["cache_hit_rate"])
            * (a["avg_input_tokens"] + a["avg_output_tokens"]),
            "audit_gb_per_day": audit_gb_day, "audit_tb_retained": audit_gb_day * a["audit_retention_days"] / 1000,
            "spend": spend}


def render(cfg: Config) -> str:
    a = tomllib.loads((ROOT / "config" / "sizing.toml").read_text("utf-8"))
    r = calculate(cfg, a)
    lines = ["Sizing from ASSUMED inputs (config/sizing.toml) and FICTIONAL prices. Nothing here was load-tested.", ""]
    lines += [f"  {k:<28}{v}" for k, v in a.items() if k != "mix"]
    lines += ["", f"  Average / peak requests/s   {r['avg_rps']:.1f} / {r['peak_rps']:.1f}",
              f"  Peak requests in flight     {r['peak_in_flight']:.0f}   (peak requests/s x average latency)",
              f"  Gateway replicas            {r['replicas']}   (in flight / (per replica x utilisation), plus spares)",
              f"  Peak provider tokens/min    {r['peak_provider_tokens_per_min'] / 1e6:.1f} million   (after cache hits)",
              f"  Audit storage               {r['audit_gb_per_day']:.1f} GB/day, {r['audit_tb_retained']:.2f} TB retained", "",
              f"  {'Model spend, 30 days':<28}{'USD/call':>10}{'no cache':>14}{'with cache':>14}"]
    lines += [f"  {n:<28}{s['usd_per_call']:>10.5f}{s['usd_per_30_days_no_cache']:>14,.0f}"
              f"{s['usd_per_30_days_with_cache']:>14,.0f}" for n, s in r["spend"].items()]
    return "\n".join(lines) + "\n"
