# Design: <system name>

> Copy to `projects/pNN-*/DESIGN.md`. Aim for 2–4 pages. Delete any section that does not change a decision, and write "unknown" rather than guess.

| | |
|---|---|
| **Status** | Draft / In review / Approved / Superseded |
| **Author / reviewers** | |
| **Last updated** | YYYY-MM-DD |
| **Related ADRs** | [ADR-NNNN](adr/) |

## 1. Problem
Who has the problem, what they do today, and what a wrong answer or outage costs them. Three to five sentences, no technology.

## 2. Goals and non-goals
- **Goals:** measurable outcomes.
- **Non-goals:** what a reader might expect that this will not do, and why.

## 3. Requirements
**Functional:** the 3–6 things the system must do.

**Non-functional:** put a number on each, and say whether it is measured or a target.

| Quality | Target | Measured | How it is measured |
|---|---|---|---|
| Latency (p95, end to end) | | | |
| Availability | | | |
| Answer quality (faithfulness, recall) | | | |
| Cost per request | | | |
| Scale (users, requests/day, documents) | | | |
| Data residency / retention | | | |

## 4. Context (C4 level 1)
Diagram: users, this system, and the external systems it depends on. No internals.

## 5. Containers (C4 level 2)
Diagram: each deployable or data store, its technology, and the protocol on every arrow. Mark trust boundaries. Show what is deployed today; draw planned parts dashed.

## 6. Key flows
Number the steps of the main request. Then do the same for the most important failure.

## 7. AI design
| Concern | Decision |
|---|---|
| Model(s), and why this size | |
| Retrieval: chunking, embedding model, top-k, re-ranking | |
| Prompt and output contract (schema, citations) | |
| What stays deterministic, outside the LLM | |
| Behaviour when the model is wrong, slow or unavailable | |
| Human review: when, and by whom | |

## 8. Data
Sources, owner, classification (PII?), refresh, retention, and how a deleted source document leaves the index.

## 9. Security and threat model
Threat Dragon model: `docs/threat-models/<name>.json`

| # | Threat (STRIDE / OWASP LLM Top 10) | Where | Mitigation | Status |
|---|---|---|---|---|
| 1 | Prompt injection, direct and via retrieved documents | | | |
| 2 | Sensitive data disclosure | | | |
| 3 | Spoofed identity | | | |

For every control, state whether it **fails open or closed**.

## 10. Evaluation
Golden set size and source, metrics, pass threshold, and what the threshold blocks (merge or deploy).

## 11. Cost
`requests/month × (input tokens × input price + output tokens × output price) + fixed infrastructure`. Count every model call per request, including judges. Date the prices.

## 12. Operations
Deploy, rollback, logs/metrics/traces, alerts, and who responds.

## 13. Alternatives considered
One line each. Decisions that are expensive to reverse get their own ADR.

## 14. Risks and open questions
| Risk or question | Impact | Owner | Decide by |
|---|---|---|---|
