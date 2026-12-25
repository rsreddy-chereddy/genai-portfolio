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
| Offline evaluation with a real model | **Not run yet.** Attempted 25 Dec 2026 with Gemini 3 Flash (preview) on Vertex AI; blocked by *403: requires an eligible paid billing account* on a free-trial account |
| Online evaluation | Needs live traffic; not applicable to the simulation |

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
Two Cloud Run services from the repo root, with the legacy key in Secret Manager:
```bash
PROJECT_ID=... bash scripts/deploy_cloud_run.sh p08-fde-legacy-integration p08-legacy-oms "SERVICE=legacy" "LEGACY_KEY=legacy-key:latest"
PROJECT_ID=... bash scripts/deploy_cloud_run.sh p08-fde-legacy-integration p08-support-agent \
  "LLM_PROVIDER=vertex,LLM_MODEL=<model>,GCP_PROJECT=$PROJECT_ID,LEGACY_URL=<legacy-url>" "LEGACY_KEY=legacy-key:latest"
bash scripts/cleanup_cloud_run.sh p08-support-agent && bash scripts/cleanup_cloud_run.sh p08-legacy-oms
```
If the legacy service is private, the agent must send a Google ID token. For the demo, the simulator is deployed with `--allow-unauthenticated` behind the shared `LEGACY_KEY`.

## Known limits
- **Customer identity comes from an `X-Customer-Id` header.** In production it must come from the auth layer (a verified token), never from the client.
- **Conversation threads live in memory** (`THREADS`); use a LangGraph Postgres checkpointer in production.
- **`confirm` is a flag from the UI.** A real UI must set it only after an explicit "Yes" button, not from free text.
- **Offline evaluation checks keywords in replies,** which is coarse; a judge or exact-field checks would be stronger.
- **The default model in `.env.example` is `gemini-2.0-flash`,** which returned 404 on a new GCP project in Dec 2026.

## What I'd improve
1. Run the offline evaluation on a paid account and record the pass rate here; grow it to 30 scenarios, including prompt-injection attempts.
2. Take customer identity from a verified token, and add the evaluation as a GitHub Actions release gate.
3. Add idempotency keys to cancel and return calls, so a retry can't create two returns.
4. Circuit-breaker on LegacyOMS: when it is down, hand off to a human with the context instead of retrying.
5. Langfuse traces per conversation: tools called, latency, tokens and cost.
