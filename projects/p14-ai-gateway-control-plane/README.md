# P14 · RouteWise: AI Gateway & Control Plane

RouteWise is one entry point for every LLM call in a company. It decides which models a request may use, picks one on cost, latency and quality, survives provider outages, and records why.

> **Proof of concept.** Providers are deterministic mocks, and all data, prices, latencies and model names are fictional. It makes no external calls, needs no keys and installs nothing. It has never run in production.

**Start here:** [PROJECT_STEPS.md](PROJECT_STEPS.md) covers the whole project in one document. [DESIGN.md](DESIGN.md) has the system design, sizing, alternatives and interview questions.

## Problem
When each team calls LLM providers directly, nobody can say where sensitive data went, one provider's outage becomes everyone's outage, and spend appears on an invoice instead of in a budget. A gateway puts those decisions in one place.

**Design rule: policy decides what is allowed, routing decides what is best.** Fallback can only choose from the models policy already approved, so an outage never sends data somewhere it should not go.

## Architecture

```mermaid
flowchart LR
    APP["Application<br/>tenant key"] --> LIM["Validate and<br/>rate limit"]
    LIM --> POL{"Policy<br/>data class, region,<br/>provider, quality floor"}
    POL -->|denied| DENY["403 with a reason"]
    POL -->|"eligible models"| CACHE{"Cache<br/>per tenant"}
    CACHE -->|hit| OUT
    CACHE -->|miss| ROUTE["Rank by strategy<br/>reserve budget"]
    ROUTE --> TRY["Attempt and fall back<br/>circuit breaker"]
    TRY --> N["nimbus<br/>external, US"]
    TRY --> A["aurora<br/>external, US + EU"]
    TRY --> H["harbor<br/>self-hosted"]
    TRY --> CHECK["Output check"] --> OUT["Answer"]
    AUD[("Hash-chained<br/>audit log")]
    DENY -.-> AUD
    ROUTE -.->|"before any data leaves"| AUD
    CHECK -.-> AUD

    classDef rule fill:#d6eaf8,stroke:#2e86c1,color:#111
    classDef mock fill:#fde7c8,stroke:#b9770e,color:#111
    class LIM,POL,CACHE,ROUTE,TRY,CHECK rule
    class N,A,H mock
```
Blue is implemented gateway code. Orange is a mock provider.

## Run it
Python 3.11 or newer, standard library only. From this folder:
```bash
python3 -m app demo
```
```bash
python3 -m unittest
```
```bash
python3 -m app check
```
`demo` prints the walkthrough and writes [demo/output](demo/output). `check` re-runs it and confirms that the saved files are reproduced exactly.

## What the demo shows
From the captured [walkthrough](demo/output/walkthrough.txt):

| Situation | Result |
|---|---|
| Simple ticket, then a tier-5 comparison | `nimbus-small`, then `nimbus-large` |
| Same prompt again | Cache hit at no cost; another tenant asking the same thing gets a miss |
| Email and SSN in a prompt | One tenant redacts, one reroutes to the self-hosted model, one blocks |
| `nimbus` hangs | Falls back to `aurora`; after three timeouts the circuit opens and calls skip `nimbus` |
| Restricted data while `harbor` is down | Fails with 503 instead of using an external provider |
| Budget nearly spent | Drops to a cheaper model, and refuses the task that needs a stronger one |
| One audit record edited | Chain verification fails |

## Simulated results
600 synthetic requests, from the captured [experiment](demo/output/experiment.txt). These numbers follow from the fictional prices and the chosen repeat rate. They show how the tradeoffs behave, not how real models perform.

| Routing | USD per 1k answers | p50 | p95 | Mean tier |
|---|---|---|---|---|
| Quality first, no cache | 2.869 | 3,078 ms | 8,933 ms | 4.89 |
| Balanced, no cache | 1.251 | 1,485 ms | 9,334 ms | 3.05 |
| Balanced + cache | 1.025 | 421 ms | 8,878 ms | 3.05 |

Cost falls 64%, mostly because weaker models do more of the work. The slowest requests barely improve, because hard tasks still need the slow model.

| While `nimbus` hangs (200 requests) | Success | p95 |
|---|---|---|
| No fallback, no breaker | 42.3% | 12,005 ms |
| Fallback only | 96.4% | 18,716 ms |
| Fallback + circuit breaker | 99.0% | 11,096 ms |

## Implemented and proposed
| Implemented and tested | Proposed only |
|---|---|
| Policy, redaction, routing, fallback, breaker | Real provider adapters and streaming |
| Exact-match cache, budgets, rate limits | Shared state in Redis, semantic cache |
| Audit chain, metrics, traces | Append-only audit storage, OpenTelemetry export |
| Loopback HTTP server with demo keys | SSO, mTLS, high availability, a signed policy release process |

## Files
| Path | Purpose |
|---|---|
| [app/gateway.py](app/gateway.py) | The request pipeline |
| [app/policy.py](app/policy.py), [app/inspection.py](app/inspection.py) | What is allowed; PII, credential and injection checks |
| [app/router.py](app/router.py), [app/limits.py](app/limits.py), [app/cache.py](app/cache.py) | Ranking, budgets, breaker, cache |
| [app/audit.py](app/audit.py), [app/telemetry.py](app/telemetry.py) | Evidence and metrics |
| [app/providers.py](app/providers.py) | Provider interface and the mock |
| [config/gateway.toml](config/gateway.toml) | Models, tenants, tasks and limits |
| [tests](tests) | 42 tests, including one that checks fallback against every tenant, task, data class and fault |
