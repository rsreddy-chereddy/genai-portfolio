FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PORT=8080
COPY libs/aicommon /tmp/aicommon
RUN pip install --no-cache-dir "/tmp/aicommon[openai]"
COPY projects/p06-incident-response-fde/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY projects/p06-incident-response-fde/ .
RUN useradd -m appuser && chown -R appuser /srv
USER appuser
CMD exec uvicorn app.api:app --host 0.0.0.0 --port ${PORT}
