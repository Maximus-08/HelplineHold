# api service. Build context = repo root (docker-compose: context ".", dockerfile api/Dockerfile).
# Multi-arch: python:3.12-slim + wheels for numpy/onnxruntime exist for amd64 and arm64.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY api/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY api/ /app/
COPY data/ /app/data/

RUN useradd --system --uid 10001 --no-create-home api
USER api

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
