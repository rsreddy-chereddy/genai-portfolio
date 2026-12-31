import copy
import json
import tempfile
import unittest
from pathlib import Path

from app.audit import AuditLog, AuditUnavailable, verify
from app.clock import SimClock
from app.limits import CircuitBreaker
from app.policy import evaluate
from app.models import Request
from tests.helpers import CFG, make, req


class Routing(unittest.TestCase):
    def test_strategies_pick_different_models(self):
        def first(strategy):
            return make(strategy=strategy)[0].handle(req()).model
        self.assertEqual(first("quality"), "nimbus-large")
        self.assertEqual(first("cost"), "nimbus-small")
        self.assertEqual(first("latency"), "nimbus-small")

    def test_falls_back_to_another_provider(self):
        for fault, result in (("error", "error"), ("hang", "timeout"), ("throttle", "throttled")):
            gw, provider, _ = make()
            provider.set_fault("nimbus", fault)
            r = gw.handle(req())
            self.assertEqual((r.status, r.attempts[0].result), ("ok", result))
            self.assertEqual(len({a.provider for a in r.attempts}), len(r.attempts))

    def test_rejection_is_not_retried_elsewhere(self):
        gw, provider, _ = make()
        provider.set_fault("nimbus", "reject")
        r = gw.handle(req())
        self.assertEqual((r.http_status, r.reason, len(provider.calls)), (422, "provider_rejected", 1))

    def test_attempts_stay_inside_deadline(self):
        gw, provider, _ = make(deadline_ms=8000)
        for p in ("nimbus", "aurora", "harbor"):
            provider.set_fault(p, "hang")
        r = gw.handle(req(task="classify"))
        self.assertEqual(r.http_status, 504)
        self.assertLessEqual(sum(a.latency_ms for a in r.attempts), 8000)


class Breaker(unittest.TestCase):
    def test_states(self):
        b = CircuitBreaker(2, 1000)
        b.failure("p", 0)
        self.assertEqual(b.state("p", 0), "closed")
        b.failure("p", 10)
        self.assertEqual((b.state("p", 1009), b.state("p", 1010)), ("open", "half_open"))
        b.failure("p", 1010)                                  # failed probe reopens at once
        self.assertEqual(b.state("p", 1500), "open")
        b.success("p")
        self.assertEqual(b.state("p", 1500), "closed")

    def test_open_circuit_skips_provider(self):
        gw, provider, _ = make(cache_enabled=False)
        provider.set_fault("nimbus", "error")
        for _ in range(3):
            gw.handle(req())
        provider.calls.clear()
        gw.handle(req())
        self.assertTrue(all(not m.startswith("nimbus") for m, _, _ in provider.calls))


class Cache(unittest.TestCase):
    def test_hit_is_free_and_isolated_by_tenant(self):
        gw, provider, _ = make()
        gw.handle(req(task="classify"))
        hit = gw.handle(req(task="classify"))
        self.assertEqual((hit.cache_hit, hit.cost_micro_usd, len(provider.calls)), (True, 0, 1))
        self.assertFalse(gw.handle(req(task="classify", tenant="marketing")).cache_hit)

    def test_isolation_holds_when_tenants_have_identical_access(self):
        gw, _, _ = make()
        a, b = (evaluate(CFG, req(tenant=t)) for t in ("marketing", "dev-sandbox"))
        self.assertEqual(a.eligible, b.eligible)               # so only the tenant tells the keys apart
        gw.handle(req(tenant="marketing"))
        self.assertFalse(gw.handle(req(tenant="dev-sandbox")).cache_hit)

    def test_not_stored_when_sensitive_or_opted_out(self):
        for kw in ({"data_class": "confidential"}, {"data_class": "restricted"}, {"temperature": 0.7}, {"no_store": True}):
            gw, _, _ = make()
            gw.handle(req(**kw))
            self.assertFalse(gw.handle(req(**kw)).cache_hit, kw)

    def test_expiry_and_eviction(self):
        gw, _, clock = make(cache_ttl_s=10, cache_max_entries=1)
        gw.handle(req("a"))
        clock.sleep_ms(10_000)
        self.assertFalse(gw.handle(req("a")).cache_hit)
        gw.handle(req("b"))
        self.assertFalse(gw.handle(req("a")).cache_hit)

    def test_policy_still_runs_on_repeat_prompts(self):
        gw, _, _ = make()
        gw.handle(req())
        self.assertEqual(gw.handle(req(data_class="secret-ish")).reason, "unknown_data_class")


class Money(unittest.TestCase):
    def test_budget_never_overspent_even_with_failures(self):
        cap = CFG.tenants["dev-sandbox"].budget_micro_usd
        for fault in (None, "hang", "error"):
            gw, provider, clock = make()
            provider.set_fault("nimbus", fault)
            spent, reasons = 0, set()
            for i in range(60):
                r = gw.handle(req(f"note {i}", tenant="dev-sandbox"))
                spent += r.cost_micro_usd
                reasons.add(r.reason)
                self.assertLessEqual(spent, cap)
                self.assertEqual(gw.budget.remaining("dev-sandbox", clock.now_ms()), cap - spent)
                clock.sleep_ms(20_000)
            self.assertIn("budget_exceeded", reasons)

    def test_budget_downgrades_then_denies_below_floor(self):
        gw, _, clock = make()
        models = []
        for i in range(6):
            models.append(gw.handle(req(f"note {i}", tenant="dev-sandbox")).model)
            clock.sleep_ms(20_000)
        self.assertEqual((models[0], models[-1]), ("nimbus-large", "nimbus-small"))
        self.assertEqual(gw.handle(req(tenant="dev-sandbox", task="reason")).reason, "budget_exceeded")

    def test_timeout_charges_input(self):
        gw, provider, _ = make()
        provider.set_fault("nimbus", "hang")
        self.assertGreater(gw.handle(req()).attempts[0].cost_micro_usd, 0)

    def test_budget_resets_next_day(self):
        gw, _, clock = make()
        gw.handle(req(tenant="dev-sandbox"))
        clock.sleep_ms(86_400_000)
        self.assertEqual(gw.budget.remaining("dev-sandbox", clock.now_ms()), 20_000)

    def test_rate_limit_refills(self):
        gw, _, clock = make()
        results = [gw.limiter.allow("dev-sandbox", 0) for _ in range(7)]
        self.assertEqual(results, [True] * 6 + [False])
        self.assertTrue(gw.limiter.allow("dev-sandbox", 10_000))


class InvalidText(unittest.TestCase):
    def test_unencodable_text_is_refused_and_audited(self):
        for kw in ({"prompt": "hi \ud800"}, {"prompt": "hi", "user": "\ud800"}):
            gw, provider, _ = make()
            r = gw.handle(Request("retail-assistant", kw.get("user", "u"), "summarize", kw["prompt"]))
            self.assertEqual((r.http_status, r.reason, provider.calls), (400, "invalid_text", []))
            self.assertEqual(gw.audit.entries[-1]["details"]["reason"], "invalid_text")


class FailingAudit(AuditLog):
    def __init__(self, clock, fail_on):
        super().__init__(clock)
        self.fail_on = fail_on

    def write(self, event, request_id, details):
        if event == self.fail_on:
            raise AuditUnavailable("disk full")
        super().write(event, request_id, details)


class Audit(unittest.TestCase):
    def test_no_decision_record_means_no_provider_call(self):
        gw, provider, _ = make(audit=FailingAudit(SimClock(), "decision"))
        r = gw.handle(req())
        self.assertEqual((r.http_status, r.reason, provider.calls), (503, "audit_unavailable", []))

    def test_no_outcome_record_means_no_answer_and_no_cache(self):
        gw, _, _ = make(audit=FailingAudit(SimClock(), "outcome"))
        for _ in range(2):
            r = gw.handle(req())
            self.assertEqual((r.reason, r.text, r.cache_hit), ("audit_unavailable", "", False))
            self.assertGreater(r.cost_micro_usd, 0)            # the spend is still counted

    def test_log_has_no_raw_text(self):
        gw, _, _ = make()
        for text in ("Unusual-marker pat@example.com", "Unusual-marker password: demo-not-real-1"):
            gw.handle(req(text))
        log = json.dumps(gw.audit.entries)
        for secret in ("Unusual-marker", "pat@example.com", "demo-not-real-1", "user-1"):
            self.assertNotIn(secret, log)

    def test_tampering_is_detected(self):
        gw, _, _ = make()
        for i in range(3):
            gw.handle(req(f"n{i}"))
        good = gw.audit.entries
        self.assertTrue(verify(good, gw.audit.head))
        edited = copy.deepcopy(good)
        edited[1]["details"]["cost_micro_usd"] = 0
        self.assertFalse(verify(edited))
        self.assertFalse(verify(good[1:]))
        self.assertTrue(verify(good[:-1]))                     # a cut tail looks valid alone...
        self.assertFalse(verify(good[:-1], gw.audit.head))     # ...but not against a saved head

    def test_file_log_resumes_and_refuses_broken_chain(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "audit.ndjson"
            for _ in range(2):
                log = AuditLog(SimClock(), path)
                log.write("x", "r", {"v": 1})
            self.assertEqual(len(AuditLog(SimClock(), path).entries), 2)
            path.write_text(path.read_text("utf-8").replace('"v": 1', '"v": 2', 1), "utf-8")
            with self.assertRaises(AuditUnavailable):
                AuditLog(SimClock(), path)
            for damaged in ('{"seq": 1, "tr', "[]\n"):
                path.write_text(damaged, "utf-8")
                with self.assertRaises(AuditUnavailable):
                    AuditLog(SimClock(), path)


class Output(unittest.TestCase):
    def test_leak_redacted_in_answer_and_cache(self):
        gw, provider, _ = make()
        provider.set_fault("nimbus", "leak")
        first, second = gw.handle(req()), gw.handle(req())
        self.assertTrue(second.cache_hit)
        for r in (first, second):
            self.assertNotIn("4111", r.text)
        self.assertEqual(first.output_findings, {"card": 1})

    def test_adapter_crash_is_audited_and_costs_nothing(self):
        gw, provider, _ = make()
        provider.complete = lambda *a, **k: 1 / 0
        self.assertEqual(gw.handle(req()).reason, "all_providers_failed")
        self.assertEqual(gw.audit.entries[-1]["event"], "outcome")
        self.assertEqual(gw.budget.remaining("retail-assistant", 0), 25_000_000)


if __name__ == "__main__":
    unittest.main()
