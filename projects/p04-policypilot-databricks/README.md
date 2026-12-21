# P04 · PolicyPilot – Agentic RAG with LangGraph on Azure Databricks

Unity Catalog (catalog/schema/volume + grants) → PDFs in a UC Volume → Delta bronze/silver (CDF on)
→ Vector Search Delta Sync index (managed embeddings, hybrid search) → LangGraph agent
(route → retrieve → grade → answer) → LLM via a serving endpoint governed by Unity AI Gateway
(rate limits, PII guardrails, usage tracking, inference tables) → Databricks App (Streamlit)
→ Asset Bundles + GitHub Actions OIDC CI/CD.

```bash
cd infra && terraform init && terraform apply          # RG, Premium workspace, ADLS + access connector
# In the workspace: attach a Unity Catalog metastore using the outputs (Account console)
cd .. && databricks auth login --host <workspace_url>
databricks bundle validate -t dev && databricks bundle deploy -t dev
databricks fs cp ./sample_pdfs/ dbfs:/Volumes/policypilot/core/raw_policies/ --recursive   # name files health__x.pdf etc.
databricks bundle run -t dev policypilot_pipeline     # UC setup → ingest → vector index → AI Gateway
databricks bundle run -t dev policypilot_app          # starts the Databricks App
python -m pytest -q tests                              # offline agent tests
# Clean up: databricks bundle destroy -t dev; delete the VS endpoint; terraform destroy
```
