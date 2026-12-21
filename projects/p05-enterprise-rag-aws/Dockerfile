FROM python:3.11-slim AS base
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PORT=8080
COPY libs/aicommon /tmp/aicommon
RUN pip install --no-cache-dir "/tmp/aicommon[openai]"
COPY projects/p05-enterprise-rag-aws/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY projects/p05-enterprise-rag-aws/ .
RUN useradd -m appuser && chown -R appuser /srv
USER appuser
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8080/health')"
CMD exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT} --workers 2
