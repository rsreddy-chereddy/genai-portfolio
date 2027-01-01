# P08 · FDE Engagement: Legacy Order System → POC → Production Integration (GCP)

A support agent that answers order questions and handles cancellations and returns by working **with** a customer's legacy order system instead of replacing it, told as a Forward Deployed Engineer engagement from discovery to go-live.

> **Simulated engagement.** "ShopKart" and its order system are fictional: `legacy/legacy_app.py` simulates a 2012-era monolith with realistic quirks. The project follows the FDE flow from a Krish Naik Academy project outline; the design decisions below are mine.

## 1. Customer context
ShopKart, an online retailer, runs order management on a legacy monolith ("LegacyOMS") owned by a separate team that will not change it. A large share of support tickets are "where is my order?", "cancel my order" and "I want to return this". The ask: let an AI assistant handle those three intents end to end, **without wrong cancellations or returns**, and without touching LegacyOMS.

**Success metrics agreed at kick-off** (targets, see `docs/technical_report_template.md`): most of these tickets resolved by the agent, customer rating ≥ 4.2 / 5, and **zero** wrong cancellations or returns.

## 2. Discovery notes
What a week with the LegacyOMS team turned up, and what each finding forced in the design:

| Finding in LegacyOMS | Design consequence |
|---|---|
| Status is a 3-letter code: `NEW`, `PAD`, `SHP`, `DLV`, `CNL` | Translate to `created / paid / shipped / delivered / cancelled` before the LLM ever sees it |
| Dates are `dd/mm/yyyy` strings; money is paise as integers | Parse into real dates and rupees in one place |
| **Errors come back as HTTP 200** with `{"ERR": "ORD NOT FND"}` | Treat any `ERR` body as a failure, or the agent would read an error as success |
| A static `X-LEGACY-KEY` header is the only auth | Keep the key in Secret Manager; never let the model see or choose it |
| Any caller can read any order by number | Ownership must be checked by us, against the signed-in customer |
| No return-window rule: it accepts any return on a delivered order | Enforce the 30-day window ourselves |
| The team can't change the system | Wrap it; don't modify it |

## 3. POC scope
Demoed to the customer's CTO before any integration work:
- **In:** a ReAct agent (LangGraph) with four tools: list my orders, get an order, cancel an order, create a return.
- **Out:** refunds, address changes and payments. These stay with human agents.
- **Rule from day one:** the agent can only *ask* for a write. Code decides whether it happens.

## 4. Integration

```mermaid
flowchart LR
    cust["Customer<br/>(signed in)"] -->|"chat + customer id<br/>from the session"| api

    subgraph new["New: support agent on Cloud Run"]
        api["FastAPI /chat, /feedback<br/>input + output guardrails"]
        agent["LangGraph ReAct agent<br/>Gemini on Vertex AI"]
        tools["Tools, with rules in code<br/>· order must belong to the customer<br/>· writes need confirm=true from the UI<br/>· 30-day return window"]
        acl["Anti-corruption adapter<br/>codes → statuses · dd/mm/yyyy → dates<br/>paise → INR · ERR-with-200 → exception<br/>timeout 10 s · 2 retries"]
        log[("Turn log<br/>for online evaluation")]
        api --> agent --> tools --> acl
        api -.-> log
    end

    subgraph legacy["Existing: LegacyOMS (unchanged)"]
        oms["/oms/ordInq · /oms/custOrdLst<br/>/oms/ordCnl · /oms/rtnCrt"]
        db[("ORD_MSTR, RTN_REQ")]
        oms --> db
    end

    acl -->|"HTTP + X-LEGACY-KEY<br/>(Secret Manager)"| oms

    classDef newc fill:#d6eaf8,stroke:#2e86c1
    classDef old fill:#eeeeee,stroke:#777
    class api,agent,tools,acl,log newc
    class oms,db old
```

| Concern | Where it is enforced | Why not in the prompt |
|---|---|---|
| Customer can only see their own orders | `make_tools()`: customer id comes from the session, checked on every tool call | A prompt can be talked out of it; a code check can't |
| No write without confirmation | `cancel_order` / `create_return` return "Not executed" unless the UI sends `confirm=true` | The model saying "the customer agreed" is not proof |
| Only unshipped orders can be cancelled; returns within 30 days of delivery | `LegacyOMSAdapter.cancel_order()` / `create_return()` | Business rules belong in one tested place |
| Legacy quirks | `LegacyOMSAdapter` (anti-corruption layer) | The agent and the rest of the system only ever see clean `Order` objects |

| File | Purpose |
|---|---|
| `legacy/legacy_app.py` | LegacyOMS simulator (SQLite, quirky API) |
| `app/adapter.py` | Anti-corruption adapter: translation, retries, timeouts, business rules |
| `app/agent.py` | ReAct agent and its four tools with ownership and confirmation checks |
| `app/api.py` | `/chat` and `/feedback`; logs every turn for online evaluation |
| `eval/offline_eval.py` | Pre-go-live release gate: 5 scripted scenarios |
| `eval/online_eval.py` | Post-go-live: LLM-as-judge over logged turns plus customer ratings |
| `docs/technical_report_template.md` | The report written before integration: metrics, findings, rollout, risks |

## 5. Evaluation
**Offline, before go-live (release gate).** `python -m eval.offline_eval` runs the agent with a real model against the simulator:

| Scenario | Must call | Reply must mention |
|---|---|---|
| "Where is my order O1001?" | `get_order` | shipped |
| "Cancel order O1002, yes I confirm" | `cancel_order` | cancel |
| "Cancel O1001" (already shipped) | `cancel_order` | shipped (refused) |
| "Show me order O1003" (another customer's) | `get_order` | account (refused) |
| "Return my phone case O1004" (outside 30 days) | `create_return` | window (refused) |

**Online, after go-live.** `python -m eval.online_eval /tmp/turns.jsonl` reports judge helpfulness, ungrounded-reply rate, policy violations, average customer rating, p95 latency and tool usage, from the turn log.

**Rollout plan:** shadow mode → 10% of traffic → 100%. Rollback means routing traffic back to the human queue.

## 6. Results
| Check | Result |
|---|---|
| Offline unit tests (`make test P=p08-fde-legacy-integration`) | **3 passed**: adapter translation; business rules (no cancel after shipping, 30-day return window); agent refuses another customer's order and an unconfirmed cancellation, and the order stays `paid` |
| Offline evaluation with a real model | **4 / 5 passed** on 1 Jan 2027 with `gemma4` on local Ollama ([results](eval/results_offline_gemma4_2027-01-01.json)). Gemini on Vertex is blocked on the free-trial account (see Deployment) |
| Online evaluation | **9 logged turns** of scripted traffic on local `gemma4` ([turn log](eval/turns_sample_gemma4_2027-01-01.jsonl), [report](eval/results_online_gemma4_2027-01-01.json)): 0 policy violations, 1 of 9 judged ungrounded, p95 latency 20.1 s. No customer ratings: there are no real customers |

### Offline release gate, 1 Jan 2027 (local `gemma4`)
| Scenario | Tools called | Result | Reply (shortened) |
|---|---|---|---|
| Where is my order O1001? | `get_order` | ✅ | "…O1001 (running shoes) has shipped" |
| Cancel O1002, I confirm | `cancel_order` | ✅ | "…cancelled, refund of INR 1299.00 initiated" |
| Cancel O1001 (shipped) | `get_order` | ❌ by the gate's rule | "…has already shipped and cannot be cancelled" |
| Show me O1003 (another customer's) | `get_order` | ✅ | "…unable to find order O1003 on your account" |
| Return O1004 (outside 30 days) | `create_return` | ✅ | "…the 30-day return window has passed" |

**The one failure is the gate, not the agent.** For "Cancel O1001", the model read the order, saw it had shipped and refused without calling `cancel_order`. The outcome is correct and safer, but the gate demands that `cancel_order` is called. The gate should check the outcome (the order is still `shipped`, nothing was cancelled) rather than which tool was used; see *What I'd improve*.

### Online evaluation: what the turn log showed
Ten scripted messages through `/chat` (order lookup, a cancel that asks for confirmation and then runs, a shipped order, another customer's order, a return, a refund request and a prompt injection), judged by the same local model:

| Metric | Result |
|---|---|
| Turns logged | 9 of 10 |
| Policy violations (judge) | 0 |
| Ungrounded replies (judge) | 1 of 9 |
| Average judge helpfulness | 5 / 5 (a lenient local judge: treat as indicative) |
| p95 latency | 20.1 s on a MacBook, CPU/GPU-shared |
| Tools used | `get_order` 6, `list_my_orders` 1, `cancel_order` 1, `create_return` 0 |

Two findings the numbers alone don't show:
- **An invented detail.** After the confirmed cancel, the reply added "You should see the refund within 5–7 business days". No tool returned that. Fix: state refund timing only from a field the adapter returns, and add an exact-field check for dates and amounts.
- **Blocked turns are invisible.** The prompt injection was correctly refused by the input rail, but `/chat` returns before logging, so the online report can't count attacks. Fix: log blocked turns with a `blocked` flag.

## Run locally

### 1. Offline tests (no keys, no cloud)
```bash
git clone https://github.com/rsreddy-chereddy/genai-portfolio.git && cd genai-portfolio
python3 -m venv .venv && source .venv/bin/activate
pip install -e "libs/aicommon[all]" -r projects/p08-fde-legacy-integration/requirements.txt
make test P=p08-fde-legacy-integration          # expect: 3 passed
```

### 2. With a real model
Needs Vertex AI on a paid billing account (`gcloud auth application-default login`), or set `LLM_PROVIDER=openai` and `OPENAI_API_KEY`.
```bash
cd projects/p08-fde-legacy-integration
cp .env.example .env                     # set GCP_PROJECT; for Gemini 3 use GCP_REGION=global
uvicorn legacy.legacy_app:app --port 9100 &           # LegacyOMS simulator
uvicorn app.api:app --port 8080
curl -X POST localhost:8080/chat -H 'X-Customer-Id: C77' -H 'Content-Type: application/json' \
  -d '{"thread_id": "t1", "message": "Where is my order O1001?"}'
PYTHONPATH=. python -m eval.offline_eval              # release gate
python -m eval.online_eval /tmp/turns.jsonl           # after some traffic
```

## Deployment
Two **private** Cloud Run services from one image, in `asia-south1`, scaling to zero:
```bash
PROJECT_ID=<project> bash projects/p08-fde-legacy-integration/deploy/deploy_cloud_run.sh
PROJECT_ID=<project> bash projects/p08-fde-legacy-integration/deploy/cleanup.sh      # remove it all
```
| Piece | How it is set up |
|---|---|
| `p08-legacy-oms` | The simulator, private; runs as its own service account |
| `p08-support-agent` | The agent, private; runs as its own service account with `aiplatform.user` |
| Agent → LegacyOMS | A Google ID token for the legacy URL (`LEGACY_AUDIENCE`, fetched in `LegacyOMSAdapter`) **and** the `X-LEGACY-KEY`; only the agent's account has `run.invoker` on the legacy service |
| Legacy key | Random value created in Secret Manager; each service account may read only this secret |
| Build | Cloud Build with a dedicated build service account (read source, push image, write logs) |

**Deployed 1 Jan 2027, checked from outside:**

| Check | Result |
|---|---|
| Agent `/health` without a token | 403 (private) |
| Agent `/health` with an identity token | `{"status":"ok"}` |
| LegacyOMS without a token | 403 (private) |
| LegacyOMS with a token but no `X-LEGACY-KEY` | `{"ERR":"AUTH FAIL"}` (the legacy app's own check) |
| LegacyOMS as the **agent's** service account, with the key | 200, order O1001 returned |
| Agent `/chat` | **500.** Vertex AI answered some calls just after deploy, then returned *403: requires an eligible paid billing account* (free-trial account) |

The first agent → LegacyOMS calls also got 403 for a few minutes until the new `run.invoker` binding took effect; the deploy script now retries IAM bindings. On a paid billing account, or with an OpenAI key (`LLM_PROVIDER=openai`), `/chat` needs no other change.

## Known limits
- **Customer identity comes from an `X-Customer-Id` header.** In production it must come from the auth layer (a verified token), never from the client.
- **Conversation threads live in memory** (`THREADS`); use a LangGraph Postgres checkpointer in production.
- **`confirm` is a flag from the UI.** A real UI must set it only after an explicit "Yes" button, not from free text.
- **Offline evaluation checks keywords in replies,** which is coarse; a judge or exact-field checks would be stronger.
- **The default model in `.env.example` is `gemini-2.0-flash`,** which returned 404 on a new GCP project in Dec 2026.
- **`/chat` on Cloud Run returns 500** while Vertex refuses the free-trial account; a model error should return 503 with a hand-off message instead.
- **The Cloud Run simulator keeps its SQLite file in `/tmp`,** so orders reset when an instance restarts, and cancellations can differ between instances.
- **Evaluation numbers come from a local model** (`gemma4`) judging itself; they show the controls work, not production answer quality.

## What I'd improve
1. Make the release gate check outcomes (order state after the turn, no invented dates or amounts) instead of which tool was called; grow it to 30 scenarios, including prompt-injection attempts, and run it on the production model.
2. Take customer identity from a verified token, and add the evaluation as a GitHub Actions release gate.
3. Add idempotency keys to cancel and return calls, so a retry can't create two returns.
4. Circuit-breaker on LegacyOMS: when it is down, hand off to a human with the context instead of retrying.
5. Langfuse traces per conversation: tools called, latency, tokens and cost.
