# RouteWise: AI Gateway & Control Plane

**The complete project, step by step**

Project folder: `projects/p14-ai-gateway-control-plane` in `rsreddy-chereddy/genai-portfolio`. File paths below are relative to that folder.

**What it is:** RouteWise is a runnable proof of concept of the service that sits between a company's applications and its LLM providers. It enforces policy, chooses a model, handles outages, controls spend and keeps an audit trail.

**What it is not:** a production system. Providers are deterministic mocks. All data, model names, prices, latencies and quality tiers are fictional. Nothing leaves the machine.

1. [Setup](#1-setup)
2. [Run it](#2-run-it)
3. [Architecture](#3-architecture)
4. [How each part works](#4-how-each-part-works)
5. [Tests](#5-tests)
6. [Output and what it means](#6-output-and-what-it-means)
7. [Change something yourself](#7-change-something-yourself)
8. [Limitations](#8-limitations)
9. [Next steps](#9-next-steps)

## 1. Setup
You need Python 3.11 or newer. There are no packages to install, no keys and no accounts.

```bash
cd projects/p14-ai-gateway-control-plane
```
```bash
python3 --version
```

Tested on macOS with Python 3.12.13 and 3.13.2.

## 2. Run it
Run every command from the project folder.

**Step 1. Run the demo.** It prints a ten-part walkthrough, an experiment and a sizing estimate, then writes seven files to `demo/output/`.
```bash
python3 -m app demo
```

**Step 2. Run the tests.** Expect `Ran 46 tests` and `OK`.
```bash
python3 -m unittest
```

**Step 3. Confirm the saved output is real.** This re-runs the demo and compares it with the saved files.
```bash
python3 -m app check
```
Expected: `reproduced: all saved output files are identical`

**Step 4. Send your own request.** The reply shows the chosen model, the excluded models with reasons, the cost and the trace.
```bash
python3 -m app ask "Summarize the note from pat@example.com" --tenant eu-claims
```

**Step 5. Try the HTTP interface.** It listens on this machine only. Start it in one terminal:
```bash
python3 -m app serve
```
Then, in a second terminal:
```bash
curl -s localhost:8414/v1/chat/completions -H "Authorization: Bearer demo-retail" -d '{"messages":[{"role":"user","content":"Classify: my parcel is late"}],"metadata":{"task":"classify"}}'
```
```bash
curl -s localhost:8414/audit/verify -H "Authorization: Bearer demo-retail"
```
The `demo-…` keys are synthetic values from `config/gateway.toml`.

**Other commands**

| Command | What it does |
|---|---|
| `python3 -m app verify-audit demo/output/audit_log.ndjson` | Verifies a saved audit log |
| `python3 -m app sizing` | Recalculates capacity and cost from `config/sizing.toml` |
| `python3 -m app bench` | Times the gateway code on your machine; results vary |
| `make test P=p14-ai-gateway-control-plane` | The repository's usual test command, from the repo root; needs `pytest` |

## 3. Architecture
The project separates two questions. **Policy** asks which models this request may use. **Routing** asks which of those is best right now. Fallback picks only from policy's answer.

```mermaid
flowchart TD
    REQ["Request<br/>tenant, task, prompt, data class"] --> V["Step 1: Validate and rate limit"]
    V --> P["Step 2: Inspect and apply policy<br/>redact, reroute or block"]
    P -->|"no model allowed"| D["Denied, with a reason"]
    P -->|"eligible models"| C{"Step 3: In this tenant's cache?"}
    C -->|yes| R["Answer"]
    C -->|no| T["Step 4: Rank, plan and check budget"]
    T --> W["Step 5: Write the audit decision"]
    W --> S["Step 6: Reserve budget, call a provider,<br/>fall back if it fails"]
    S --> O["Step 7: Settle cost, check the output"]
    O --> E["Step 8: Write the audit outcome, then cache"]
    E --> R
```

**One request, with a failing provider**

```mermaid
sequenceDiagram
    participant App
    participant GW as Gateway
    participant Audit
    participant N as nimbus (mock)
    participant A as aurora (mock)
    App->>GW: draft request
    GW->>GW: policy, cache miss, plan nimbus then aurora
    GW->>Audit: decision
    GW->>N: attempt 1
    N--xGW: timeout after 6,000 ms
    GW->>A: attempt 2
    A-->>GW: answer after 6,032 ms
    GW->>GW: settle cost, check output
    GW->>Audit: outcome with both attempts
    GW-->>App: answer in 12,037 ms
```
These timings are in virtual time, from `demo/output/trace_fallback.json`.

**Control plane and data plane.** `config/gateway.toml` is the control plane: tenants, models, tasks and limits. `app/gateway.py` is the data plane: it applies that config to each request. Here both live in one process. Every audit record carries the policy version plus a digest of the config file, so a decision can be traced to the exact rules behind it.

## 4. How each part works

| Step | Code | Behaviour |
|---|---|---|
| Load config | `app/config.py` | Rejects unknown providers, negative prices, misspelled settings, and any external model marked for restricted data. A bad config stops start-up. |
| Inspect | `app/inspection.py` | Finds emails, phone numbers, SSNs, checksum-valid cards, credentials and obvious injection phrases with regular expressions. |
| Apply policy | `app/policy.py` | A pure function. Returns the eligible models and a reason for each exclusion. Inspection can raise the data class, never lower it. |
| Look in cache | `app/cache.py` | Exact match only. The key includes tenant, policy version, task, data class and eligible models. Confidential and restricted answers are never stored. |
| Rank | `app/router.py` | By cost, latency, quality, or a weighted balance. |
| Plan | `app/router.py` | At most one model per provider, so a fallback never goes back to the provider that just failed. |
| Budget | `app/limits.py` | Reserves the worst case, then settles the actual cost, in whole micro-dollars. |
| Attempt | `app/gateway.py` | Falls back on timeouts, errors and throttling. A provider rejection is final. |
| Circuit breaker | `app/limits.py` | Three consecutive failures open it for 30 seconds. Then one probe decides. |
| Check output | `app/gateway.py` | Redacts PII and credentials before the answer is returned or cached. |
| Audit | `app/audit.py` | Each record includes the hash of the one before. Prompts and users appear only as keyed pseudonyms. |
| Measure | `app/telemetry.py` | Counters and a latency histogram in Prometheus format, plus spans per request. |

**The four tenants show four policies**

| Tenant | Region | On finding PII | Strategy |
|---|---|---|---|
| `retail-assistant` | US | Redact, then continue | Balanced |
| `eu-claims` | EU only | Keep the text, route to a model cleared for it | Balanced |
| `marketing` | US | Block | Lowest cost |
| `dev-sandbox` | US | Block | Quality first, with a $0.02 daily budget |

## 5. Tests
46 tests passed on 2027-01-01. The full list is in `demo/output/test_run.txt`.

| Area | What is proved |
|---|---|
| Policy | Across every tenant, task, data class and fault combination in the test, a provider only ever receives a request that policy allows, in an allowed region |
| Budget | Spend never passes the cap, including when providers fail |
| Cache | No sharing between tenants, even when both may use exactly the same models |
| Audit | No decision record means no provider call. No outcome record means no answer. Edits and gaps are detected. |
| Resilience | Fallback, deadlines, breaker states, and an adapter that crashes |
| Hostile input | Text at the size limit cannot stall inspection. Invalid Unicode is refused and audited. |
| Server | Bad keys and malformed bodies are refused; a caller cannot name its own tenant |
| Demo | The saved output is reproduced exactly |

**Are the tests strict enough?** Four safeguards were removed one at a time from a scratch copy: policy in routing, the tenant in the cache key, the budget check and the data-class check. The first pass missed the cache-key change. A stronger test was added, and all four are now caught.

**What a later review found.** Trying hostile inputs exposed four defects that the first 42 tests missed. All are fixed, and each has a regression test.

| Defect | Effect | Fix |
|---|---|---|
| The email pattern took quadratic time | An 80,000-character prompt took 8 seconds, on a server that handles one request at a time | Limited the length of each match |
| Invalid Unicode or deeply nested JSON | The connection dropped, with no audit record for the Unicode case | Refused with a 400 |
| Injection phrase split over lines | The check missed it | The pattern now spans line breaks |
| Cut-off audit file | A raw error | A clear message and a refusal to start |

The tests check the gateway's logic. They say nothing about answer quality, because the answers are canned.

## 6. Output and what it means

| File in `demo/output/` | Contents |
|---|---|
| `walkthrough.txt` | Ten scenarios with model, cost, latency and reason |
| `experiment.txt`, `experiment.json` | 600 requests replayed under each setting |
| `sizing.txt` | Capacity and cost arithmetic |
| `audit_log.ndjson` | 47 chained audit records from the walkthrough |
| `trace_fallback.json` | The spans of one fallback |
| `metrics.prom` | Final counters |
| `test_run.txt`, `bench.txt` | One real run on a laptop; these vary, so `check` skips them |

An excerpt from the walkthrough:
```text
5. Outage, fallback and circuit breaker
  nimbus hangs. Three timeouts open its circuit; later calls skip it.
  draft 1                            200 nimbus-small(timeout) -> aurora-large(ok)  region=us class=internal 12037 ms  $0.005218
  draft 2                            200 nimbus-small(timeout) -> aurora-large(ok)  region=us class=internal 11376 ms  $0.004882
  draft 3                            200 nimbus-small(timeout) -> aurora-large(ok)  region=us class=internal 10149 ms  $0.004594
  draft 4                            200 aurora-large(ok)  region=us class=internal 5063 ms  $0.004112
  after recovery (probe)             200 nimbus-small(ok)  region=us class=internal 2431 ms  $0.000404
```

**Routing and caching** (600 requests, 17 denied by policy in every run)

| Setting | USD per 1k answers | p50 | p95 | Cache hits | Mean tier |
|---|---|---|---|---|---|
| Quality first, no cache | 2.869 | 3,078 ms | 8,933 ms | 0% | 4.89 |
| Quality first + cache | 2.058 | 1,170 ms | 8,476 ms | 36.2% | 4.89 |
| Balanced, no cache | 1.251 | 1,485 ms | 9,334 ms | 0% | 3.05 |
| Balanced + cache | 1.025 | 421 ms | 8,878 ms | 36.2% | 3.05 |
| Lowest cost + cache | 1.022 | 386 ms | 8,878 ms | 36.2% | 2.79 |
| Lowest latency + cache | 1.408 | 386 ms | 7,950 ms | 36.2% | 3.09 |

- Balanced routing with a cache costs 64% less than quality first. The saving is paid for with a lower mean tier: 3.05 instead of 4.89.
- p95 changes little. The slowest requests are mostly tier-5 tasks, and routing cannot avoid a slow model when the task needs one.
- The 36.2% hit rate comes from how often the workload generator repeats prompts. Real traffic could be far lower.

**Provider outage** (`nimbus` hangs for 200 requests)

| Setting | Success | Failed | p95 |
|---|---|---|---|
| No fallback, no breaker | 42.3% | 112 | 12,005 ms |
| Fallback only | 96.4% | 7 | 18,716 ms |
| Fallback + circuit breaker | 99.0% | 2 | 11,096 ms |

Fallback restores availability but makes callers wait through each timeout. The breaker removes most of that wait. The remaining failures have a specific cause: a tier-5 request can spend 12 seconds timing out, which leaves only 8 of its 20 seconds for the second model. Section 7 tries a fix.

**Gateway code time**, measured on one arm64 laptop: p50 59 µs, p95 116 µs over 5,000 requests. That excludes HTTP, network, disk and model time, so it is not a service latency.

## 7. Change something yourself
Work on a copy of the config so the saved output still matches:
```bash
cp config/gateway.toml config/experiment.toml
```
Edit `config/experiment.toml`, then write the results to a separate folder:
```bash
python3 -m app --config config/experiment.toml demo --out demo/experiment
```

These were run on 2026-12-31. The results are simulated, like the rest.

| Try | Result |
|---|---|
| `timeout_ms = 9500` for `nimbus-large` | With the breaker, outage success rises from 99.0% to 100%, because the second model has time to finish. In normal running, success slips to 99.8%, because a few slow answers are cut off. |
| `timeout_ms = 8000` for `nimbus-large` | The router expects tier-5 answers to take longer than that, so it stops choosing this model for them |
| `breaker_failure_threshold = 1` | Fewer callers wait (22 fallbacks instead of 24), but success is 97.9%: the probes happened to land on tier-5 requests, which cannot absorb a timeout |
| `quality = 0.8` under `[weights]` | Mean tier rises from 3.05 to 3.78, and cost with the cache from $1.025 to $1.410 per 1,000 answers |
| Remove `"harbor"` from the `eu-claims` providers | Its restricted requests are denied with `no_compliant_model`, not sent elsewhere |

If you change `config/gateway.toml` itself, run `python3 -m app demo` to refresh the saved output. Otherwise `check` and one test will fail, as intended.

## 8. Limitations
- **Mocks only.** No real model has been called. Quality tiers are configured numbers, not evaluation results.
- **Regex inspection misses things.** It does not find names or addresses, and rephrased injection gets past it. Treat it as a floor.
- **State lives in one process.** Budgets, limits, breaker and cache are not shared and are lost on restart.
- **One request at a time.** The server handles requests in sequence, and the experiment has a single client, so queueing is not modelled.
- **Demo authentication.** Static keys in a config file, no TLS, no user identity check. Any tenant key can read `/metrics` and `/audit/verify`. Keep it on loopback.
- **Audit tampering is detectable, not impossible.** Someone who can rewrite the whole file can rebuild the chain, unless the latest hash is also stored elsewhere.
- **Estimated tokens.** Four characters per token, not a real tokenizer.
- **No streaming, tool calls, images or embeddings.**

## 9. Next steps
In order, with what would show that each one is done:

1. **One real provider adapter** behind the existing `Provider` interface. Done when the same tests pass against recorded responses.
2. **Tiers from evaluation.** Score each model per task on a labelled set and derive `min_tier` from the results.
3. **Shared state in Redis**, with atomic budget reservation. Done when a concurrent test across two replicas cannot overspend.
4. **Real identity:** SSO tokens and per-workload credentials in place of demo keys.
5. **Durable audit:** append-only storage, with the chain head saved in a separate account.
6. **Load test**, then replace the assumptions in `config/sizing.toml`.
7. **Safe policy changes:** review, replay against past decisions, gradual rollout and rollback.

`DESIGN.md` covers the requirements, threat model, failure modes, alternatives and project-specific interview questions. The repository's general interview guide is a separate supplement.
