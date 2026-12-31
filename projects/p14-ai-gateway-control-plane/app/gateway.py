"""The request pipeline (policy enforcement point).

validate -> rate limit -> policy -> cache -> route -> reserve budget -> audit decision
-> attempt / fallback -> settle budget -> output check -> cache store -> audit outcome
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, replace

from .audit import AuditLog, AuditUnavailable
from .cache import ResponseCache, cache_key
from .config import Config
from .inspection import redact_credentials, redact_pii
from .limits import Budget, CircuitBreaker, RateLimiter
from .models import DATA_CLASSES, Attempt, Request, Response
from .policy import Decision, estimate_tokens, evaluate, region_for
from .providers import Completion, Provider, ProviderError
from .router import Plan, build_plan, rank_models
from .telemetry import Metrics, Trace

MAX_PROMPT_CHARS = 400_000


def _is_text(value: str) -> bool:
    """False for lone surrogates, which JSON can carry but UTF-8 cannot encode."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


class Gateway:
    def __init__(self, cfg: Config, provider: Provider, clock, audit: AuditLog,
                 new_id: Callable[[], str] | None = None):
        s = cfg.settings
        self.cfg, self.provider, self.clock, self.audit = cfg, provider, clock, audit
        self.metrics = Metrics()
        self.limiter = RateLimiter(cfg)
        self.budget = Budget(cfg)
        self.breaker = CircuitBreaker(s.breaker_failure_threshold, s.breaker_open_s * 1000, s.breaker_enabled)
        self.cache = ResponseCache(s.cache_ttl_s * 1000, s.cache_max_entries)
        self._count = 0
        self._new_id = new_id or self._sequential_id

    def _sequential_id(self) -> str:
        self._count += 1
        return f"req-{self._count:06d}"

    # ------------------------------------------------------------------ pipeline
    def handle(self, req: Request) -> Response:
        trace = Trace(self.clock)
        resp = Response(self._new_id(), "error", 500, "internal")
        self.clock.sleep_ms(self.cfg.settings.simulated_overhead_ms)
        try:
            self._run(req, resp, trace)
        except AuditUnavailable:
            # Fail closed: no audit record means no answer.
            resp.status, resp.http_status, resp.reason, resp.text = "error", 503, "audit_unavailable", ""
        resp.latency_ms = trace.elapsed()
        resp.trace = trace.spans
        tenant = req.tenant if req.tenant in self.cfg.tenants else "unknown"
        self.metrics.inc("gateway_requests_total", tenant=tenant, status=resp.status, reason=resp.reason)
        self.metrics.observe_latency(resp.latency_ms)
        return resp

    def _run(self, req: Request, resp: Response, trace: Trace) -> None:
        problem = self._validate(req)
        if problem:
            return self._deny(req, resp, *problem)
        if not self.limiter.allow(req.tenant, self.clock.now_ms()):
            return self._deny(req, resp, 429, "rate_limited")

        t = self.clock.now_ms()
        decision = evaluate(self.cfg, req)
        resp.data_class, resp.findings, resp.excluded = decision.data_class, decision.findings, decision.excluded
        trace.add("policy", t, decision=decision.reason)
        if not decision.allow:
            return self._deny(req, resp, 403, decision.reason)

        resp.input_tokens = estimate_tokens(decision.prompt)
        key = self._cache_key(req, decision)
        if key and self._from_cache(req, resp, decision, key, trace):
            return

        plan = self._plan(req, resp, decision)
        if not plan.models:
            over_budget = "over_budget" in plan.skipped.values()
            return self._deny(req, resp, 429 if over_budget else 503,
                              "budget_exceeded" if over_budget else "no_route_available", skipped=plan.skipped)

        # The decision is recorded before any data leaves the gateway.
        self._audit_decision(req, resp, decision, source="provider", plan=plan.models, skipped=plan.skipped)
        reservation = self.budget.reserve(req.tenant, plan.reserve_micro_usd, self.clock.now_ms())
        completion = None
        try:
            completion = self._attempt_all(req, resp, decision, plan, trace)
        finally:
            resp.cost_micro_usd = sum(a.cost_micro_usd for a in resp.attempts)
            self.budget.settle(reservation, plan.reserve_micro_usd, resp.cost_micro_usd)
            self.metrics.inc("gateway_cost_micro_usd_total", resp.cost_micro_usd, tenant=req.tenant)

        if completion:
            text, resp.output_findings = redact_pii(completion.text)
            text, credentials = redact_credentials(text)
            if credentials:
                resp.output_findings["credential"] = credentials
            resp.status, resp.http_status, resp.reason, resp.text = "ok", 200, "served", text
            resp.output_tokens = completion.output_tokens
        self._audit_outcome(resp)
        if completion and key:        # stored only after the outcome is on record
            self.cache.put(key, resp.text, resp.model, resp.region, resp.tier, self.clock.now_ms())

    # ------------------------------------------------------------------ stages
    def _validate(self, req: Request) -> tuple[int, str] | None:
        if req.tenant not in self.cfg.tenants:
            return 401, "unknown_tenant"
        if req.task not in self.cfg.tasks:
            return 400, "unknown_task"
        if req.data_class not in DATA_CLASSES:
            return 400, "unknown_data_class"
        if not (_is_text(req.prompt) and _is_text(req.user)):
            return 400, "invalid_text"
        if not req.prompt.strip():
            return 400, "empty_prompt"
        if len(req.prompt) > MAX_PROMPT_CHARS:
            return 413, "prompt_too_large"
        if req.max_output_tokens < 1:
            return 400, "bad_max_output_tokens"
        return None

    def _cache_key(self, req: Request, decision: Decision) -> str | None:
        if not (self.cfg.settings.cache_enabled and decision.cacheable):
            return None
        return cache_key(tenant=req.tenant, policy=self.cfg.settings.policy_version, task=req.task,
                         prompt=decision.prompt, data_class=decision.data_class,
                         max_output_tokens=req.max_output_tokens, eligible=decision.eligible)

    def _from_cache(self, req: Request, resp: Response, decision: Decision, key: str, trace: Trace) -> bool:
        t = self.clock.now_ms()
        entry = self.cache.get(key, t)
        trace.add("cache", t, hit=entry is not None)
        self.metrics.inc("gateway_cache_lookups_total", result="hit" if entry else "miss")
        if entry is None:
            return False
        self._audit_decision(req, resp, decision, source="cache", plan=[entry.model], skipped={})
        resp.status, resp.http_status, resp.reason, resp.cache_hit = "ok", 200, "served", True
        resp.text, resp.model, resp.region, resp.tier = entry.text, entry.model, entry.region, entry.tier
        self._audit_outcome(resp)
        return True

    def _plan(self, req: Request, resp: Response, decision: Decision) -> Plan:
        s, now = self.cfg.settings, self.clock.now_ms()
        expected = min(self.cfg.tasks[req.task].typical_output_tokens, req.max_output_tokens)
        ranked = rank_models(self.cfg, decision.eligible, self.cfg.tenants[req.tenant].strategy,
                             resp.input_tokens, expected)
        return build_plan(ranked, tokens_in=resp.input_tokens, max_output_tokens=req.max_output_tokens,
                          expected_output=expected, budget_left=self.budget.remaining(req.tenant, now),
                          deadline_ms=s.deadline_ms, max_attempts=s.max_attempts if s.fallback_enabled else 1,
                          available=lambda p: self.breaker.available(p, now))

    def _attempt_all(self, req: Request, resp: Response, decision: Decision, plan: Plan,
                     trace: Trace) -> Completion | None:
        deadline = self.clock.now_ms() + self.cfg.settings.deadline_ms
        resp.http_status, resp.reason = 503, "all_providers_failed"
        for name in plan.models:
            model = self.cfg.models[name]
            t = self.clock.now_ms()
            time_left = deadline - t
            if time_left <= 0:
                resp.http_status, resp.reason = 504, "deadline_exceeded"
                break
            region = region_for(self.cfg, req.tenant, name)
            completion, result, cost = None, "ok", 0
            retryable = True
            try:
                completion = self.provider.complete(
                    model, region, req.task, decision.prompt,
                    typical_output=self.cfg.tasks[req.task].typical_output_tokens,
                    max_output_tokens=req.max_output_tokens, timeout_ms=min(model.timeout_ms, time_left))
                cost = model.input_cost(resp.input_tokens) + model.output_cost(completion.output_tokens)
                self.breaker.success(model.provider)
            except ProviderError as exc:
                result, retryable = exc.kind, exc.retryable
                if result == "timeout":       # the provider may still have done, and billed, the work
                    cost = model.input_cost(resp.input_tokens)
            except Exception:                 # a crashing adapter is a provider failure, not a lost request
                result = "error"
            if result != "ok" and retryable:
                self.breaker.failure(model.provider, self.clock.now_ms())
            took = self.clock.now_ms() - t
            resp.attempts.append(Attempt(name, model.provider, result, took, cost))
            trace.add("provider", t, model=name, region=region, result=result)
            self.metrics.inc("gateway_provider_attempts_total", provider=model.provider, result=result)
            if completion:
                resp.model, resp.region, resp.tier = name, region, model.tier
                return completion
            if not retryable:                 # another provider must not be used to get round a refusal
                resp.http_status, resp.reason = 422, "provider_rejected"
                break
        return None

    # ------------------------------------------------------------------ audit
    def _deny(self, req: Request, resp: Response, http_status: int, reason: str, **extra) -> None:
        resp.status = "error" if http_status >= 500 else "denied"
        resp.http_status, resp.reason = http_status, reason
        self.audit.write("denied", resp.request_id, {**self._who(req), "reason": reason,
                         "data_class": resp.data_class, "findings": resp.findings,
                         "excluded": resp.excluded, **extra})

    def _who(self, req: Request) -> dict[str, str]:
        known = req.tenant in self.cfg.tenants
        return {"tenant": req.tenant if known else "unknown", "user": self.audit.pseudonym(req.user),
                "task": req.task if req.task in self.cfg.tasks else "unknown",
                "prompt": self.audit.pseudonym(req.prompt),
                "policy_version": self.cfg.settings.policy_version}

    def _audit_decision(self, req: Request, resp: Response, decision: Decision, *, source: str,
                        plan: list[str], skipped: dict[str, str]) -> None:
        self.audit.write("decision", resp.request_id, {
            **self._who(req), "declared_class": req.data_class, "data_class": decision.data_class,
            "findings": decision.findings, "redacted": decision.prompt != req.prompt,
            "strategy": self.cfg.tenants[req.tenant].strategy, "source": source,
            "eligible": decision.eligible, "excluded": decision.excluded, "plan": plan, "skipped": skipped})

    def _audit_outcome(self, resp: Response) -> None:
        self.audit.write("outcome", resp.request_id, {
            "status": resp.status, "reason": resp.reason, "model": resp.model, "region": resp.region,
            "cache_hit": resp.cache_hit, "cost_micro_usd": resp.cost_micro_usd,
            "attempts": [asdict(a) for a in resp.attempts], "output_findings": resp.output_findings})


def with_settings(cfg: Config, *, strategy: str | None = None, **changes) -> Config:
    """Copy of a config with settings changed, for experiments. `strategy` applies to every tenant."""
    tenants = cfg.tenants
    if strategy:
        tenants = {n: replace(t, strategy=strategy) for n, t in tenants.items()}
    return replace(cfg, settings=replace(cfg.settings, **changes), tenants=tenants)
