# One image, two services: the agent (default) and the legacy simulator (SERVICE=legacy)
FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PORT=8080 SERVICE=agent
COPY libs/aicommon /tmp/aicommon
RUN pip install --no-cache-dir "/tmp/aicommon[openai,vertex]"
COPY projects/p08-fde-legacy-integration/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY projects/p08-fde-legacy-integration/ .
RUN useradd -m appuser && chown -R appuser /srv
USER appuser
CMD if [ "$SERVICE" = "legacy" ]; then exec uvicorn legacy.legacy_app:app --host 0.0.0.0 --port ${PORT}; \
    else exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT}; fi
