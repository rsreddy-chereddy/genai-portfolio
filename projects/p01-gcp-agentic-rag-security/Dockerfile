# Build from the repo root: docker build -f projects/p01-gcp-agentic-rag-security/Dockerfile -t p01 .
FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PORT=8080
COPY libs/aicommon /tmp/aicommon
# Only the providers p01 uses (all would add Databricks and a long pip resolve)
RUN pip install --no-cache-dir "/tmp/aicommon[openai,vertex]"
COPY projects/p01-gcp-agentic-rag-security/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY projects/p01-gcp-agentic-rag-security/ .
RUN useradd -m appuser && chown -R appuser /srv
USER appuser
CMD exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT}
