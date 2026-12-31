# GenAI End-to-End Projects (13 projects)

Original implementations of the 13 full end-to-end projects from the Krish Naik Academy courses
(AI Security BootCamp, AI Governance, Production AI Engineering, Agentic AI Engineering Bootcamp on
GCP, and the standalone E-Commerce Refund course). The code is written from the project outlines,
not copied from the videos, so names and structure may differ from the course.

## Highlights

Three projects polished end to end (README, architecture diagram, tests in CI, evaluation):

- **[P01 · Agentic RAG on GCP + LLM security](projects/p01-gcp-agentic-rag-security):** bank-policy assistant with a LangGraph planner → retriever (Qdrant + FlashRank) → responder, input/output guardrails, an LLM-as-judge groundedness check, a hash-chained audit log and RAGAS evaluation; deployed to Cloud Run.
- **[P11 · Bank accounts payable, governed AI](projects/p11-bank-accounts-payable):** the LLM only reads invoices; every decision is deterministic: fraud and duplicate checks, 3-way match, OPA approval routing with segregation of duties, Keycloak, Vault, a LiteLLM gateway and an auditable log.
- **[P08 · FDE: legacy system → POC → integration](projects/p08-fde-legacy-integration):** a forward-deployed engineering story: a legacy order system, an agent POC, then production integration through an anti-corruption adapter with offline and online evaluation.

| # | Folder | Project | Cloud |
|---|--------|---------|-------|
| 01 | `projects/p01-gcp-agentic-rag-security` | Agentic RAG on GCP + LLM security | GCP Cloud Run |
| 02 | `projects/p02-research-platform-redteam-memory` | Agentic research platform with security, red teaming and memory | GCP Cloud Run |
| 03 | `projects/p03-secure-hybrid-rag-gcp` | Secure hybrid (BM25 + vector) RAG | GCP Cloud Run + IAM |
| 04 | `projects/p04-policypilot-databricks` | PolicyPilot agentic RAG on Azure Databricks | Azure Databricks |
| 05 | `projects/p05-enterprise-rag-aws` | Build and deploy an enterprise RAG | AWS App Runner (ECR, GitHub OIDC) |
| 06 | `projects/p06-incident-response-fde` | Enterprise incident response agent (FDE) | DigitalOcean |
| 07 | `projects/p07-enterprise-fde-kyc` | Enterprise AI FDE: KYC onboarding assistant | Docker / any |
| 08 | `projects/p08-fde-legacy-integration` | Legacy e-commerce → POC → integration (FDE) | GCP Cloud Run |
| 09 | `projects/p09-hr-policy-rag-gcp` | HR policy RAG assistant (3 phases) | GCP Cloud Run |
| 10 | `projects/p10-workflow-automation-gke` | Customer-support workflow automation with compliance | GCP GKE |
| 11 | `projects/p11-bank-accounts-payable` | Bank accounts payable governed AI system | Docker Compose |
| 12 | `projects/p12-governed-exec-chatbot` | Governed customer-support chatbot for executives | Docker Compose |
| 13 | `projects/p13-ecommerce-refund-agents` | E-commerce refund solution with governed agents | Docker Compose |

Also, outside the course list: **[P14 · RouteWise: AI Gateway & Control Plane](projects/p14-ai-gateway-control-plane)**, a system-design proof of concept with mock providers.

## Layout
```
libs/aicommon/      shared package: settings, LLM factory, guardrails, hash-chained audit log, chunking, Qdrant helpers
projects/pNN-*/     one folder per project: src/, tests/, Dockerfile, deploy/, README.md
```

## Quick start (any project)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e libs/aicommon[openai]
pip install -r projects/p01-gcp-agentic-rag-security/requirements.txt
cp projects/p01-gcp-agentic-rag-security/.env.example .env   # add your keys
make test P=p01-gcp-agentic-rag-security
```
Every project's tests run offline with fake LLMs and in-memory stores, so you can check the wiring
before spending on API calls. Docker images are built from the repo root:
`docker build -f projects/<folder>/Dockerfile -t <name> .`

## Switching LLM provider
Set `LLM_PROVIDER` to `openai`, `vertex` (Gemini on Vertex AI), `databricks` (serving endpoint behind
Unity AI Gateway) or `litellm` (any OpenAI-compatible gateway such as LiteLLM, Bifrost or Portkey,
with `GATEWAY_BASE_URL`).
