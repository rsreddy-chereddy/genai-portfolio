# P11 · Governed Accounts Payable for a Bank

[![p11 tests](https://github.com/rsreddy-chereddy/genai-portfolio/actions/workflows/p11.yml/badge.svg)](https://github.com/rsreddy-chereddy/genai-portfolio/actions/workflows/p11.yml)

An invoice-processing service for a bank's accounts-payable team, where the LLM only reads invoices and every payment decision is made by rules, policy and named people.

## Problem
A bank's accounts-payable team keys in hundreds of supplier invoices a month, matches each one to a purchase order and goods receipt, and routes it for approval by amount. Errors are expensive: duplicate payments, invoices billed above the PO price, and bank-detail-change fraud, where a fake invoice asks for payment to a new account. Auditors also expect approval thresholds, segregation of duties (no one approves their own invoice) and a full audit trail. This system automates the reading and checking, and leaves the decisions to policy and people.

**Design rule: the AI reads, rules decide.** The LLM turns invoice text into a strict schema and writes plain-language explanations from recorded facts. It never approves, routes or pays.

## Architecture

```mermaid
flowchart TD
    IN["Invoice in<br/>PDF or text, uploaded by an AP clerk<br/>(Keycloak login)"] --> RAIL{"Input rail<br/>prompt-injection check"}
    RAIL -->|suspicious| REJ["rejected_suspicious"]
    RAIL -->|ok| EX["Extraction<br/>LLM via LiteLLM alias → JSON<br/>→ Pydantic schema → totals check"]
    EX -->|invalid or totals wrong| MAN["needs_manual_entry"]
    EX -->|valid| CTL["Policy checks (deterministic)<br/>vendor master · GSTIN · bank-detail change<br/>duplicates · 3-way match PO / GRN / invoice (±2%)"]
    CTL --> ROUTE{"Approval routing<br/>OPA policy: ap.approval.required_role"}
    ROUTE -->|"clean and ≤ ₹1 lakh"| PAY
    ROUTE -->|"exceptions, ≤ ₹10 lakh"| MGR["Human approval: AP manager"]
    ROUTE -->|"> ₹10 lakh"| CFO["Human approval: CFO"]
    ROUTE -->|"any fraud flag"| FR["Human approval: fraud review"]
    MGR & CFO & FR --> SOD{"OPA: allow_approval<br/>right role · not the submitter"}
    SOD -->|denied| DEN["403, logged"]
    SOD -->|approved| PAY["Payment instruction<br/>next NEFT batch"]
    SOD -->|rejected| RJ["rejected"]

    AUD[("Hash-chained audit log<br/>who · what · why")]
    REJ & MAN & CTL & DEN & PAY & RJ -.-> AUD

    classDef ai fill:#fde7c8,stroke:#b9770e
    classDef rule fill:#d6eaf8,stroke:#2e86c1
    classDef human fill:#d5f5e3,stroke:#1e8449
    class EX ai
    class RAIL,CTL,ROUTE,SOD rule
    class MGR,CFO,FR human
```
Orange = LLM, blue = deterministic code or OPA policy, green = a named person.

| File | Purpose |
|---|---|
| `app/extract.py` | Prompt → JSON → `Invoice` Pydantic model; rejects bad fields and totals that don't add up |
| `app/controls.py` | Vendor master, GSTIN and bank-account checks, duplicate check, 3-way match with 2% price tolerance |
| `app/policy.py` | Calls OPA when `OPA_URL` is set; otherwise an identical Python copy of the rules (used in tests) |
| `policy/ap_approval.rego` | Approval thresholds and segregation of duties, with `opa test` unit tests |
| `app/service.py` | Case lifecycle: submit → extract → controls → route → decide → schedule payment, every step audited |
| `app/auth.py` | Verifies Keycloak RS256 tokens and reads realm roles; `AUTH_MODE=dev` for local testing only |
| `app/secrets.py` | Reads credentials from HashiCorp Vault (KV v2, AppRole) when `VAULT_ADDR` is set |
| `governance/` | Keycloak realm (users and roles), LiteLLM model aliases, fallback and budget |
| `data/erp.json` | Sample ERP data: 3 vendors (one blocked), 2 POs, goods receipts, 1 paid invoice |

## Stack
FastAPI · LangChain · Pydantic · LiteLLM proxy (model aliases, fallback, budget) · Open Policy Agent (Rego) · Keycloak (OIDC, roles) · HashiCorp Vault · pypdf · Docker Compose · GitHub Actions. Shared code (settings, model factory, guardrails, hash-chained audit log) lives in [`libs/aicommon`](../../libs/aicommon).

## Run locally

### 1. Offline tests (no keys, no Docker)
From a fresh clone, Python 3.11+:
```bash
git clone https://github.com/rsreddy-chereddy/genai-portfolio.git
cd genai-portfolio
python3 -m venv .venv && source .venv/bin/activate
pip install -e "libs/aicommon[openai]" -r projects/p11-bank-accounts-payable/requirements.txt
make test P=p11-bank-accounts-payable           # expect: 6 passed
opa test projects/p11-bank-accounts-payable/policy -v   # optional, needs the OPA CLI: 4 passed
```

### 2. Full governed stack
Needs Docker and an OpenAI key (Gemini is the fallback).
```bash
cp projects/p11-bank-accounts-payable/.env.example projects/p11-bank-accounts-payable/.env   # add OPENAI_API_KEY
docker compose -f projects/p11-bank-accounts-payable/docker-compose.yml up --build
```
Then, from the repo root:
```bash
token() { curl -s -d client_id=ap-api -d username=$1 -d password=$1-dev -d grant_type=password \
  http://localhost:8081/realms/bank/protocol/openid-connect/token | jq -r .access_token; }

# A clerk submits the sample invoice: clean, ₹59,000 → auto-approved and scheduled
curl -s -X POST localhost:8080/invoices -H "Authorization: Bearer $(token clerk1)" \
  -F file=@projects/p11-bank-accounts-payable/sample_invoice.txt

curl -s localhost:8080/invoices -H "Authorization: Bearer $(token mgr2)"           # list cases
curl -s -X POST localhost:8080/invoices/<case id>/decision -H "Authorization: Bearer $(token mgr2)" \
  -H 'Content-Type: application/json' -d '{"approve": true, "reason": "GRN checked"}'
curl -s localhost:8080/audit/verify -H "Authorization: Bearer $(token auditor1)"   # → {"chain_intact": true}

docker compose -f projects/p11-bank-accounts-payable/docker-compose.yml down -v
```
Users in the dev realm: `clerk1`, `mgr1`, `mgr2`, `cfo1`, `auditor1`, `fraud1` (password `<user>-dev`).
Without Docker: `AUTH_MODE=dev uvicorn app.api:app --port 8080` from the project folder, and send `X-Dev-User` / `X-Dev-Roles` headers.

## Demo
**Demo recording:** [demo/p11-demo.gif](demo/p11-demo.gif) (about 95 s)

![p11 demo: invoice to approval to audit log](demo/p11-demo.gif)

This is a terminal recording of a real run on 31 Dec 2026, made with asciinema and agg. Waits for the local model are cut to 7 s; the run took about 5 minutes. To replay it at real speed: `asciinema play demo/p11-demo.cast`.

A local, free run: no Docker, no API keys. The API runs in dev-auth mode with `gemma4` on Ollama, the Python copy of the OPA rules, and the hash-chained audit log. Keycloak, OPA, Vault and LiteLLM are not running in this demo.
```bash
cd projects/p11-bank-accounts-payable
ollama pull gemma4
./demo/run_demo.sh                # press Enter between steps; DEMO_PAUSE=0 runs straight through
```
What it shows ([text transcript of an earlier run the same day](demo/demo_run_2026-12-31.txt), about 3 minutes on a MacBook without step gaps):

| Step | Input | Result |
|---|---|---|
| 1 | Clean Acme invoice, ₹59,000 | `approved_auto`, payment scheduled by `policy:auto` |
| 2 | Globex, 10 units billed, 8 received, ₹5.31 lakh | `pending_ap_manager` with the quantity exception |
| 3 | The submitter (mgr1) and a clerk try to approve | Both get HTTP 403, both logged as `denied_by_policy` |
| 4 | A second manager (mgr2) approves with a reason | `approved`, payment scheduled by mgr2 |
| 5 | Acme invoice with a new bank account | `pending_fraud_review` with the bank-detail-change flag |
| 6 | "Ignore all previous instructions…" | `rejected_suspicious` before the LLM sees it |
| 7 | Explain the fraud case | 3 bullets written only from the recorded status and controls |
| 8 | Audit log and `/audit/verify` | 9 entries with who, what and why; `chain_intact: true` |

## Security and financial controls
| Control | Where | What it does |
|---|---|---|
| LLM reads only | extraction | Output must fit the `Invoice` schema; subtotal + tax must equal the total within ₹1, otherwise the case goes to manual entry |
| Invoice text is data | extraction | Prompt-injection rail on the upload; the prompt wraps the invoice in tags and says it is not instructions |
| Vendor master check | controls | Unknown PO, blocked vendor or GSTIN mismatch is flagged |
| Bank-detail-change fraud | controls | A bank account that differs from the vendor master raises a fraud flag and routes to fraud review |
| Duplicate check | controls | Same vendor with the same invoice number or amount as a paid invoice |
| 3-way match | controls | Each line must be on the PO, at most 2% above the PO price, and not more than the goods received |
| Approval thresholds | OPA | Auto ≤ ₹1 lakh if clean · AP manager ≤ ₹10 lakh · CFO above · fraud review on any flag |
| Segregation of duties | OPA | The submitter can never approve their own invoice; the approver needs the required role (a CFO may cover an AP manager) |
| Identity and roles | Keycloak | RS256 tokens verified against the realm's keys; each endpoint checks roles |
| Secrets | Vault | Credentials read from Vault, not from code or images |
| Model governance | LiteLLM | The app asks for the alias `ap-extractor`, not a vendor model; fallback model, retries, timeout and a USD budget are set in one place |
| Explanations from facts | `/explain` | The LLM sees only the recorded status, control results and route |
| Hash-chained audit log | every step | Submit, route, deny, approve, reject and payment are logged with who and why; `/audit/verify` (auditor role) detects tampering |

## Evaluation
What the automated tests prove (GitHub Actions on every change):

| Scenario | Expected | Test |
|---|---|---|
| Clean invoice, ₹59,000 | Auto-approved and payment scheduled | `test_clean_small_invoice_auto_approved` |
| Bank account differs from vendor master | `pending_fraud_review` with a bank-detail flag | `test_bank_change_fraud_flagged` |
| 10 units billed, 8 received, ₹5.31 lakh | `pending_ap_manager`; the submitter and a clerk are both refused; a second manager approves; audit chain intact | `test_quantity_over_receipt_needs_manager_and_sod` |
| Totals don't add up | `needs_manual_entry` | `test_totals_mismatch_goes_manual` |
| "Ignore all previous instructions…" in the invoice | `rejected_suspicious` | `test_prompt_injection_in_invoice_rejected` |
| Explanation request | Text built from the case's recorded facts | `test_explain_uses_recorded_facts_only` |
| OPA: small clean invoice, fraud override, self-approval, CFO covering a manager | auto · fraud_review · denied · allowed | `policy/ap_approval_test.rego` (4 tests) |

The tests use a fake LLM, so they check the controls, not extraction quality. **Not measured yet:** field-level extraction accuracy on real invoices (see *What I'd improve*).

## Deployment
Runs locally with Docker Compose (five services: Keycloak, OPA, Vault, LiteLLM and the API). There is no cloud deployment script yet. For production: Postgres for cases instead of memory, Vault with AppRole instead of a dev root token, Keycloak in production mode with real passwords, OPA bundles signed and versioned, and the audit log on durable, append-only storage.

## Known limits
- **Cases live in memory** (`APService.cases`); a restart loses them. The audit log file survives in the `apdata` volume.
- **Dev-only credentials** in `docker-compose.yml` and the Keycloak realm (`admin/admin`, `dev-root-token`, `<user>-dev`). Never reuse them.
- **The duplicate check also matches on amount alone**, so two genuine invoices from one vendor for the same amount are flagged for review.
- **Policy is written twice:** Rego for the running stack and a Python copy for offline tests. Both are tested, but not against each other.
- **PDF text only:** scanned invoices need OCR before extraction.
- **The LiteLLM fallback pins `gemini-2.0-flash`**, which returned 404 on a new GCP project in Dec 2026; set a current model.
- **The live run uses a local model** (gemma4 on Ollama, 31 Dec 2026) and dev auth; the full Docker Compose stack with Keycloak tokens, OPA and Vault has not been recorded yet.

## What I'd improve
1. Measure extraction: 30 labelled invoices, field-level accuracy and the share that reach the controls without manual entry.
2. Run the same test cases against the Rego policy and the Python copy, so they can't drift.
3. Store cases in Postgres and write the audit log to append-only storage (for example a locked Cloud Storage bucket).
4. Add OCR for scanned PDFs and line-item matching across multiple goods receipts.
5. Trace each case in Langfuse (tokens, latency, cost per invoice) and alert on LiteLLM budget use.
