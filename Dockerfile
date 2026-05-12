FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV UV_LINK_MODE=copy

WORKDIR /app

FROM base AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential \
       libgl1 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./
COPY uv.lock ./
COPY src ./src

RUN uv sync --frozen --no-dev

COPY core ./core
COPY api ./api
COPY cli ./cli
COPY scripts ./scripts

ARG PRELOAD_OCR_MODELS=1
RUN if [ "$PRELOAD_OCR_MODELS" = "1" ]; then \
      uv run python scripts/preload_ocr_models.py; \
    else \
      echo "Skipping OCR preload"; \
    fi

FROM base AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libmagic1 \
     libgl1 \
       file \
       libreoffice \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY --from=builder /app/core /app/core
COPY --from=builder /app/api /app/api
COPY --from=builder /app/cli /app/cli

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
