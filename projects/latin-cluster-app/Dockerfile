FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Create non-root runtime user
RUN useradd --system --no-create-home appuser

# Install minimal Python dependencies (no CLTK / Stanza / PyTorch needed!)
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source (trained model can be mounted/baked or downloaded from MODEL_GCS_URI)
COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8080

CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 1 --worker-class gthread --threads 8 --timeout 120 wsgi:app"]
