"""Rank the policy-eligible models, then build an attempt plan that fits the budget."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config, Model


@dataclass
class Plan:
    models: list[str] = field(default_factory=list)
    reserve_micro_usd: int = 0
    skipped: dict[str, str] = field(default_factory=dict)


def rank_models(cfg: Config, eligible: list[str], strategy: str, tokens_in: int, tokens_out: int) -> list[Model]:
    models = [cfg.models[name] for name in eligible]
    cost = {m.name: m.input_cost(tokens_in) + m.output_cost(tokens_out) for m in models}
    latency = {m.name: m.expected_ms(tokens_out) for m in models}
    if strategy == "cost":
        key = lambda m: (cost[m.name], latency[m.name], m.name)
    elif strategy == "latency":
        key = lambda m: (latency[m.name], cost[m.name], m.name)
    elif strategy == "quality":
        key = lambda m: (-m.tier, cost[m.name], m.name)
    else:                             # balanced: each term scaled to 0..1 within this candidate set
        w, top_cost, top_latency = cfg.weights, max(cost.values()) or 1, max(latency.values()) or 1
        key = lambda m: (w["cost"] * cost[m.name] / top_cost + w["latency"] * latency[m.name] / top_latency
                         + w["quality"] * (5 - m.tier) / 4, m.name)
    return sorted(models, key=key)


def build_plan(ranked: list[Model], *, tokens_in: int, max_output_tokens: int, expected_output: int,
               budget_left: int, deadline_ms: int, max_attempts: int, available) -> Plan:
    """At most one model per provider, so a fallback never retries the provider that just failed.

    The reservation is an upper bound: every attempt might be billed for input (a timed-out call often
    is), but only one attempt can return output.
    """
    plan = Plan()
    providers: set[str] = set()
    input_total = output_max = 0
    for m in ranked:
        if len(plan.models) == max_attempts:
            plan.skipped[m.name] = "attempt_limit"
        elif m.provider in providers:
            plan.skipped[m.name] = "provider_already_in_plan"
        elif not available(m.provider):
            plan.skipped[m.name] = "circuit_open"
        elif m.expected_ms(expected_output) > min(deadline_ms, m.timeout_ms):
            plan.skipped[m.name] = "too_slow_for_deadline"
        else:
            new_input = input_total + m.input_cost(tokens_in)
            new_output = max(output_max, m.output_cost(max_output_tokens))
            if new_input + new_output > budget_left:
                plan.skipped[m.name] = "over_budget"
                continue
            input_total, output_max = new_input, new_output
            providers.add(m.provider)
            plan.models.append(m.name)
    plan.reserve_micro_usd = input_total + output_max
    return plan
