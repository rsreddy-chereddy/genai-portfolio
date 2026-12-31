"""Policy decision point: a pure function of (config, request). No I/O, no clock, no model call.

The policy returns the complete set of models allowed for this request. Routing and fallback can only
choose from that set, so a provider outage can never widen where data goes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config
from .inspection import CLASS_FLOOR, has_credential, looks_like_injection, redact_pii
from .models import DATA_CLASSES, Request, rank


@dataclass
class Decision:
    allow: bool
    reason: str
    data_class: str                   # effective class, after inspection
    prompt: str                       # what may be sent to a provider (redacted if required)
    findings: dict[str, int] = field(default_factory=dict)
    eligible: list[str] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)
    cacheable: bool = False


def estimate_tokens(text: str) -> int:
    """About 4 characters per token. A real gateway would use each model's tokenizer."""
    return max(1, (len(text) + 3) // 4)


def evaluate(cfg: Config, req: Request) -> Decision:
    tenant = cfg.tenants[req.tenant]
    task = cfg.tasks[req.task]
    redacted, findings = redact_pii(req.prompt)
    data_class = req.data_class

    def deny(reason: str) -> Decision:
        return Decision(False, reason, data_class, "", findings)

    if has_credential(req.prompt):
        findings["credential"] = 1
        return deny("credential_in_prompt")
    if looks_like_injection(req.prompt):
        findings["injection"] = 1
        return deny("prompt_injection_suspected")

    prompt = req.prompt
    if findings:
        if tenant.on_pii == "block":
            return deny("pii_not_allowed")
        if tenant.on_pii == "redact":
            prompt = redacted
        else:                         # reroute: keep the text, raise the class
            data_class = max([data_class, *(CLASS_FLOOR[k] for k in findings)], key=DATA_CLASSES.index)

    if rank(data_class) > rank(tenant.max_data_class):
        return deny("tenant_not_cleared_for_data_class")

    needed = estimate_tokens(prompt) + req.max_output_tokens
    eligible: list[str] = []
    excluded: dict[str, str] = {}
    for m in cfg.models.values():
        if m.provider not in tenant.allowed_providers:
            excluded[m.name] = "provider_not_approved"
        elif not set(m.regions) & set(tenant.allowed_regions):
            excluded[m.name] = "region_not_allowed"
        elif rank(data_class) > rank(m.max_data_class):
            excluded[m.name] = "data_class_too_high"
        elif m.tier < task.min_tier:
            excluded[m.name] = "below_task_quality_tier"
        elif needed > m.context_tokens:
            excluded[m.name] = "context_too_small"
        else:
            eligible.append(m.name)

    if not eligible:
        d = deny("no_compliant_model")
        d.excluded = excluded
        return d
    cacheable = (req.temperature == 0 and not req.no_store
                 and rank(data_class) <= rank(cfg.settings.cache_max_data_class))
    return Decision(True, "allowed", data_class, prompt, findings, eligible, excluded, cacheable)


def region_for(cfg: Config, tenant: str, model: str) -> str:
    return next(r for r in cfg.tenants[tenant].allowed_regions if r in cfg.models[model].regions)
