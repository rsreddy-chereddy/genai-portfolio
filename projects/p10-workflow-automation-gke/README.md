# P10 · Business Workflow Automation with Compliance (customer support agent) on GKE

Ticket → PII redaction → LLM understands intent/amount/sentiment → CRM enrichment → **OPA policy
decides** (auto-resolve / human review / specialist-only) → execute + reply, or queue → hash-chained
audit of every decision with its reason. Runs on GKE Autopilot: 2–6 replicas (HPA), OPA sidecar,
Cloud SQL via the Auth Proxy sidecar, Workload Identity (no keys), NetworkPolicy, GCE Ingress.

```bash
pip install -e ../../libs/aicommon[all] && pip install -r requirements.txt
uvicorn app.api:app --port 8080            # local: Python copy of the policy, SQLite queue
curl -X POST localhost:8080/tickets -H 'Content-Type: application/json' \
  -d '{"customer_id":"C1","text":"Please refund INR 499 for order O123, the item was damaged"}'
curl localhost:8080/queue
curl -X POST localhost:8080/queue/T-xxxx/resolve -H 'X-Agent-Id: raja' -H 'Content-Type: application/json' \
  -d '{"approve":true,"note":"verified damage photos"}'
opa test policy/ -v                        # policy unit tests
PYTHONPATH=. pytest -q tests
PROJECT_ID=... DB_PASS=... bash projects/p10-workflow-automation-gke/deploy/deploy_gke.sh   # repo root
PROJECT_ID=... bash projects/p10-workflow-automation-gke/deploy/cleanup_gke.sh
```
