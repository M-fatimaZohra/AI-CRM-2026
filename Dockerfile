# ── Stage 1: dependency builder ──────────────────────────────────────────────
FROM python:3.13-slim AS builder

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency manifests only (layer cache)
COPY pyproject.toml uv.lock* ./

# Install dependencies into /app/.venv (no editable install yet)
RUN uv sync --frozen --no-install-project --no-dev

# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM python:3.13-slim AS runtime

WORKDIR /app

# Non-root user for security
RUN addgroup --system fte && adduser --system --ingroup fte fte

# Copy venv from builder
COPY --from=builder /app/.venv /app/.venv

# Copy application source
COPY production/ ./production/
COPY context/    ./context/

# Make venv python the default
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER fte

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "production.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
