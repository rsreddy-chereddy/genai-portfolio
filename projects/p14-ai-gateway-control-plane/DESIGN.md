# Design: RouteWise: AI Gateway & Control Plane

| | |
|---|---|
| **Status** | Draft. Proof of concept implemented; production design proposed |
| **Last updated** | 2026-12-31 |
| **Evidence** | [demo/output](demo/output) · [tests](tests) |

Labels used here: **[Built]** exists in this folder and is tested. **[Proposed]** is design only. **[Assumed]** is an illustrative number.

## 1. Problem
Teams call LLM providers directly, each with its own keys, retries and logging. Security cannot show where sensitive text went. Finance sees the cost after the fact. When a provider fails, every team fails separately. A wrong routing decision can breach a residency or confidentiality commitment, which is worse than an unavailable answer.

## 2. Goals and non-goals
**Goals**
- No request reaches a model that policy does not allow, including during outages.
- Every decision can be explained later from a record.
- Survive the loss of one provider for data that more than one provider may process.
- Keep each tenant inside its budget.

**Non-goals:** training or hosting models, prompt management, retrieval, agent orchestration, or judging whether an answer is correct.

## 3. Requirements
**Functional:** authenticate a tenant; classify and inspect the request; route by task; fall back; cache; enforce rate and budget; check output; record decisions.

| Quality | Target **[Assumed]** | Evidence in this project |
|---|---|---|
| Gateway overhead, p95 | < 30 ms with network hops | 116 µs of in-process code only ([bench](demo/output/bench.txt)); no network measured |
| Availability with one provider down | ≥ 99% of allowed requests | 99.0% in simulation ([experiment](demo/output/experiment.txt)) |
| Policy violations | 0 | 0 across the tested combinations |
| Budget overshoot | 0 | 0 in tests, single process |
| Scale | 1M requests/day, 5× peak | Arithmetic only (section 11) |
| Audit retention | 365 days | Not implemented |

**Assumptions:** callers declare a data class honestly but not perfectly. Tasks are declared by the application. Provider contracts for retention and training use are settled before a provider appears in config.

## 4. Context and target topology
Solid parts are built, as one local process. Dashed parts are proposed.

```mermaid
flowchart TB
    subgraph clients["Company applications"]
        A1["Retail assistant"]
        A2["EU claims"]
        A3["Marketing"]
    end
    subgraph data["Data plane, one per region"]
        GW["Gateway<br/>policy, routing, fallback"]
        ST[("In-process state<br/>cache, budget, breaker")]
        RD[("Redis<br/>shared state")]
    end
    subgraph control["Control plane"]
        CFG["Versioned config<br/>tenants, models, tasks"]
        REL["Review, replay,<br/>signed release"]
        IDP["SSO and<br/>workload identity"]
    end
    subgraph evidence["Evidence"]
        AL[("Hash-chained<br/>audit log")]
        WORM[("Append-only storage<br/>and external chain head")]
        MET["Metrics and traces"]
    end
    subgraph models["Models"]
        EXT["External providers<br/>mocks here"]
        SELF["Self-hosted model<br/>mock here"]
    end
    A1 & A2 & A3 --> GW
    GW --> ST
    CFG --> GW
    GW --> AL & MET
    GW --> EXT & SELF
    GW -.-> RD
    REL -.-> CFG
    IDP -.-> GW
    AL -.-> WORM
    classDef proposed stroke-dasharray:5 5,fill:#f4f4f4,stroke:#777,color:#111
    class RD,REL,IDP,WORM proposed
```

**Trust boundaries:** application to gateway (the tenant comes from the credential, never the body); gateway to external provider (only policy-approved, possibly redacted text crosses); config change to data plane (whoever edits config controls where data goes).

**If the control plane is down [Proposed]:** replicas keep serving the last valid signed config, within a maximum age. In the current code, config is read once at start-up.

## 5. Interfaces
| Interface | Contract |
|---|---|
| `POST /v1/chat/completions` **[Built]** | OpenAI-style subset: `messages[].content` (text), `max_tokens`, `temperature`, and `metadata` with `task`, `data_class`, `user`, `no_store`. The gateway picks the model. |
| `GET /healthz` **[Built]** | Liveness and policy version. No key needed. |
| `GET /metrics`, `GET /audit/verify` **[Built]** | Need a tenant key here; production would use a separate operator role. |
| `Provider.complete(...)` **[Built]** | The adapter contract. Raises `ProviderError` with `timeout`, `error`, `throttled` or `rejected`. |

| Status | Reasons | Should the caller retry? |
|---|---|---|
| 400, 413 | Invalid task, class, text encoding, prompt or body | No |
| 401 | Unknown key | No |
| 403 | PII, credential or injection found; tenant not cleared; no compliant model | No, change the request |
| 422 | Provider rejected the content | No |
| 429 | `rate_limited`, `budget_exceeded` | Later; budget resets at 00:00 UTC |
| 503, 504 | Providers failed, no route, audit unavailable, deadline exceeded | Yes, with backoff |

Message roles are joined into one prompt string in this version. A real adapter must preserve them.

## 6. Key flows
**Normal:** validate → rate limit → inspect and apply policy → cache → rank and plan → audit decision → reserve budget → call → settle → check output → audit outcome → cache → return.

Three orderings matter:
1. **Policy before cache.** A cached answer is still subject to today's policy.
2. **Audit before the call.** If the record cannot be written, no data leaves.
3. **Output check before cache.** Otherwise a leaked value would be served again.

**Failure:** see the sequence diagram in [PROJECT_STEPS.md](PROJECT_STEPS.md#3-architecture).

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: 3 consecutive failures
    Open --> HalfOpen: 30 s pass
    HalfOpen --> Closed: probe succeeds
    HalfOpen --> Open: probe fails
```

## 7. Routing design
| Concern | Decision |
|---|---|
| Quality floor | Each task has a minimum tier. Budget pressure may choose a cheaper model above the floor, never one below it. |
| Balanced score | `0.4 × cost + 0.3 × latency + 0.3 × quality gap`; cost and latency are scaled to the largest value among the eligible models. Lowest wins. |
| Plan | Best-ranked model from each provider, three at most |
| Not retried | Provider rejections, so fallback cannot be used to find a more permissive model |
| Same provider | Never retried within a request. This limits retry storms but gives up on brief glitches. |

**Weakness of the score:** adding or removing one expensive model rescales the others and can change their order. A production version should use fixed reference values.

## 8. Data
| Data | Stored | Handling |
|---|---|---|
| Prompt | Never | HMAC pseudonym in audit |
| Answer | Cache only, public and internal classes | One-hour TTL, per tenant |
| User ID | Never in raw form | HMAC pseudonym |
| Decision metadata | Audit log | Retention **[Proposed]** |

Pseudonyms are still personal data if the key is available. Destroying a key makes its pseudonyms unlinkable, which supports erasure without breaking the chain.

## 9. Security and governance
| # | Threat | Mitigation **[Built]** | What remains | If the control fails |
|---|---|---|---|---|
| 1 | Sensitive data sent to the wrong provider | Eligibility by class, region and provider; fallback limited to that set | Wrong declared class plus a detector miss | Closed |
| 2 | Prompt injection | Phrase check blocks obvious cases | Rephrased and indirect injection. Tools need their own authorization. | Open: a miss passes through |
| 3 | Data leaking between tenants through the cache | Tenant in the key; tested with identical access | Timing differences within a tenant | Closed |
| 4 | Credential in a prompt | Blocked, not redacted, so the caller learns to rotate it | Unusual formats | Open: a miss passes through |
| 5 | Caller claims another tenant | Tenant derived from the key | Demo keys are static; use workload identity | Closed |
| 6 | Audit tampering | Hash chain, optional external head | A full rewrite if the head is not stored elsewhere | Closed: no record, no answer |
| 7 | Cost exhaustion | Rate limit, worst-case reservation | Not shared across replicas | Closed |
| 8 | Malicious or mistaken config | Validation, digest in every record | No review or signing yet | Closed at start-up |
| 9 | Sensitive data in output | Redacted before return and cache | Detector misses | Open: a miss passes through |
| 10 | Input crafted to stall inspection | Prompt size limit and bounded patterns; tested at the limit | One request at a time, so one slow caller still delays others | Closed |

**Governance [Proposed]:** the security team owns data-class ceilings and approved providers. Platform owns limits and timeouts. Application teams own task choice. A new provider needs a contract review and an evaluation. Exceptions expire.

## 10. Failure modes
| Failure | Behaviour | Accepted cost |
|---|---|---|
| Provider errors or throttles | Next provider in the plan | A short delay |
| Provider hangs | Timeout, then next provider; three failures open the circuit | The first few callers wait |
| Slow timeout on a hard task | The second model may not fit in the deadline: 2 of 200 failed this way with the breaker, 7 without | Known defect. A 9.5 s timeout on `nimbus-large` removed these failures in simulation, but cut off a few slow normal answers (99.8% success) |
| Self-hosted model down, restricted data | 503 | Availability given up for compliance |
| All circuits open | 503 at once | No queueing |
| Audit write fails | 503, no answer. Spend already incurred is still counted | Audit becomes a critical dependency |
| Budget used up | Cheaper model above the floor, then 429 | Work stops for that tenant |
| Timed-out call | Input tokens charged, since the provider may bill them | Slight over-count |
| Process restart | Budget, limiter, breaker and cache are empty | Budget could be spent twice; needs shared state |

## 11. Evaluation
**Built:** 46 tests; a test over all tenant, task, class and fault combinations; an experiment on 600 seeded requests; manual removal of four safeguards to check that the tests notice.

**Proposed before real use:** a labelled set per task to set tiers; detector precision and recall on representative text; replay of past decisions against each policy change; shadow traffic; a small canary judged on success rate, cost per successful task and user corrections.

**Useful metrics:** success rate by reason, fallback rate, circuit-open time, cache hit rate, cost per successful answer, denials by policy, and budget remaining. A sudden drop in denials can mean a broken detector, so alert on both directions.

## 12. Sizing and cost
All inputs are **[Assumed]** and all prices fictional. Calculated by [app/sizing.py](app/sizing.py); output in [sizing.txt](demo/output/sizing.txt).

| Quantity | Working | Result |
|---|---|---|
| Average load | 1,000,000 / 86,400 | 11.6 requests/s |
| Peak load | × 5 | 57.9 requests/s |
| In flight at peak | 57.9 × 3.0 s (Little's law) | 174 |
| Replicas | 174 / (150 × 0.6), rounded up, + 2 spare | 4 |
| Provider tokens at peak | 57.9 × 60 × 0.8 × 1,500 | 4.2 million/min |
| Audit storage | 1M × 2 records × 1.5 KB | 3.0 GB/day, 1.09 TB/year |
| All-premium spend | $0.00810 per call × 30M calls | $243,000 per 30 days |
| Routed spend, 20% cache hits | $0.00196 per call × 24M calls | $46,962 per 30 days |

**What this says:** the gateway itself is small, because it mostly waits. The provider token quota is the likelier limit, and model spend dwarfs compute. The routed mix is assumed, so the saving is only as good as the evaluation that justifies sending 85% of traffic to weaker models.

**Scaling path [Proposed]:** asynchronous I/O for open connections; Redis with atomic scripts for budgets and limits; per-replica breaker state, since each replica sees failures itself; one deployment per region so EU text is never processed in the US; audit through a durable queue once direct writes become the bottleneck.

## 13. Alternatives considered
| Decision | Chosen | Alternative | Why, and when to change |
|---|---|---|---|
| Build or buy | Build, to show the mechanisms | LiteLLM, Portkey, a cloud provider's gateway | For real use, start with an existing gateway and keep only company-specific policy custom |
| Placement | Central service | Library in each app | A library avoids a hop but cannot be enforced or updated centrally |
| Policy engine | Python function | OPA/Rego | OPA suits several services sharing policy. [P11](../p11-bank-accounts-payable) in this repo uses it. |
| Routing | Rules and a score | A learned router | Rules can be explained in an audit. Consider learning once outcome labels exist. |
| Cache | Exact match | Semantic | Similar questions can need different answers ("refund for case 7" and "case 8"). Try it on public FAQ content first, with a measured false-hit rate. |
| Audit failure | Fail closed | Fail open with a buffer | Closed suits regulated data. Low-risk tenants could accept a durable local buffer. |
| PII | Tenant chooses | One global rule | Claims work needs the details; marketing does not |
| Budget | Reserve, then settle | Count afterwards | Counting afterwards overspends under concurrency |

## 14. Risks and open questions
| Question | Impact |
|---|---|
| Who verifies the declared data class? | The main input to policy is self-reported |
| Do redacted prompts still give good answers? | Quality loss is unmeasured |
| Will providers' real error behaviour fit four error kinds? | Wrong mapping causes bad retries |
| Is a gateway outage worse than the outages it prevents? | It is a shared dependency and needs its own redundancy |

## 15. Interview questions, answered from this project
**1. Why have a gateway at all?**
Policy, spend and evidence need one enforcement point. The price is an extra hop and a shared dependency, so I would keep it stateless where possible and run several replicas per region.

**2. How do you stop fallback from causing a data breach?**
Policy returns the full eligible set before routing starts, and fallback only walks a plan built from that set. In the demo, restricted data gets a 503 when the self-hosted model is down. A test checks every call the providers receive, across tenants, tasks, classes and faults.

**3. What do you check first: cache or policy?**
Policy. Otherwise a tenant that lost access could still read an old answer. The key also includes the policy version, so a config change makes old entries unreachable.

**4. Did routing save money?**
In simulation, 64% per answer with the cache on. The prices are fictional and the mean tier fell from 4.89 to 3.05. I would call it a saving only after an evaluation shows that the weaker models are good enough for those tasks.

**5. Why did p95 not improve?**
Caching and small models help easy, repeated work. The tail is mostly tier-5 tasks that need a slow model. To improve it I would stream output, shorten answers or change the model, not tune the router.

**6. What does the circuit breaker add if you already have fallback?**
Fallback alone kept 96.4% of requests working but pushed p95 to 18.7 seconds, because every caller waited for the timeout. The breaker cut that to 11.1 seconds and raised success to 99.0%.

**7. What failed in your own experiment?**
Two requests, even with the breaker. The first model used 12 of the 20 seconds, so the second could not finish. Lowering its timeout to 9.5 seconds gave 100% in the same outage, but normal success slipped to 99.8% because some slow answers were cut off. So the timeout has to come from the real latency distribution, not a round number.

**8. How do you enforce a budget when the cost is unknown in advance?**
Reserve an upper bound: input tokens for every planned attempt, plus the largest possible output once. Then settle the actual cost. Across replicas the reservation must be atomic, for example in a Redis script. That part is not built.

**9. Is your audit log tamper-proof?**
No, it is tamper-evident. Editing a record breaks the chain. Removing the last records does not, unless the latest hash is kept elsewhere, and the demo shows both cases. Production needs append-only storage and separate access.

**10. Why hash prompts with a key?**
A plain hash of a short prompt can be reversed by guessing. A keyed hash cannot without the key, yet it still lets an investigator match a known prompt.

**11. Why not retry when a provider refuses?**
A refusal may be a safety decision. Trying other providers until one agrees defeats it.

**12. How would this grow to 1 million requests a day?**
That is about 58 requests per second at a 5× peak and 174 in flight at 3 seconds each. The arithmetic gives four replicas, using an assumed capacity I would load-test. Provider quota is the more likely limit, so I would settle that first.

**13. Does regex inspection make it safe?**
No. It catches well-formed identifiers and misses names and rephrased attacks; one test records that gap. The stronger control is limiting which models each class may reach, because it does not depend on detection when the class is declared correctly.

**14. Tell me about a bug you found in your own design.**
The email pattern was quadratic, so one long prompt could stall the gateway. Normal tests passed because their prompts were short. I found it by testing at the size limit, bounded the pattern, and kept that test. A shared gateway has to treat its own inspection code as attack surface.

**15. What would you do differently for a real company?**
Start with an existing gateway, put this policy model in front of it, and spend the time on identity, evaluation and audit storage.

**Two-minute version:** state the problem (data, cost, outages) → "policy decides what is allowed, routing decides what is best" → walk through the outage demo → give the 96.4% to 99.0% result and the two failures → name the limits: mock providers, one process, assumed tiers.
