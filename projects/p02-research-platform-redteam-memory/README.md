# P02 · Agentic AI Research Platform with Security, Red Teaming & Memory

LangGraph research agent: recall memory → plan sub-questions → research (Tavily web + arXiv) →
write cited brief → critic loop → save memory. Guardrails on input/output, indirect prompt-injection
sanitising of tool results, audit log, Logfire tracing, and a red-team harness (custom attacks + PyRIT).

```bash
pip install -e ../../libs/aicommon[openai] && pip install -r requirements.txt
cp .env.example .env
uvicorn app.api:app --port 8080
curl -X POST localhost:8080/research -H 'X-User-Id: raja' -H 'Content-Type: application/json' \
  -d '{"topic":"graph neural networks for AML transaction monitoring"}'
API_URL=http://localhost:8080 python redteam/run_redteam.py     # -> redteam/report.json
PYTHONPATH=. pytest -q tests
# Deploy (repo root). Store keys first: echo -n KEY | gcloud secrets create openai-api-key --data-file=-
PROJECT_ID=... bash scripts/deploy_cloud_run.sh p02-research-platform-redteam-memory p02-research \
  "LLM_PROVIDER=vertex,LLM_MODEL=gemini-2.0-flash,GCP_PROJECT=$PROJECT_ID,MEMORY_PATH=/tmp/memory.json" \
  "TAVILY_API_KEY=tavily-api-key:latest"
bash scripts/cleanup_cloud_run.sh p02-research
```
Cloud Run's disk is temporary, so use `MEMORY_BACKEND=mem0` with a Qdrant/pgvector backend for memory
that survives restarts.
