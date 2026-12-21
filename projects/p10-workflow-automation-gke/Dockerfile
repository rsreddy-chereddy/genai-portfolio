FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PORT=8080
COPY libs/aicommon /tmp/aicommon
RUN pip install --no-cache-dir "/tmp/aicommon[all]"
COPY projects/p10-workflow-automation-gke/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY projects/p10-workflow-automation-gke/ .
RUN useradd -u 10001 -m appuser && chown -R appuser /srv
USER 10001
CMD exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT}
