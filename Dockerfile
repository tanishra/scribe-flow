# Use an official Python runtime as a parent image
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FORWARDED_ALLOW_IPS=127.0.0.1 \
    PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus

WORKDIR /app

# Runtime wheels are used for psycopg2, Pillow, nh3, and cryptography.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser \
    && mkdir -p outputs /tmp/prometheus \
    && chown -R appuser:appuser /app /tmp/prometheus

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

# Default command is the API. The worker uses the same image with:
#   arq workers.generation_worker.WorkerSettings
CMD ["gunicorn", "app.api:app", "--config", "gunicorn.conf.py"]
