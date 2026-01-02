# syntax=docker/dockerfile:1

# =============================================================================
# Google Maps Lead Scraper - Production Dockerfile (Optimized)
# =============================================================================
# Optimizations applied:
# - Multi-stage build (3 stages)
# - Single layer for file copies + permissions
# - Aggressive cleanup of caches and temp files
# - Only Chromium browser (not all Playwright browsers)
# - Non-root user for security
# =============================================================================

ARG PYTHON_VERSION=3.13

# -----------------------------------------------------------------------------
# Stage 1: Builder - Install Python dependencies
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install --no-cache-dir uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

# Copy dependency files and install
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# Copy source and install project
COPY src/ ./src/
COPY config/ ./config/
COPY main.py ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Clean up unnecessary files from venv
RUN find /app/.venv -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true && \
    find /app/.venv -type f -name "*.pyc" -delete 2>/dev/null || true && \
    find /app/.venv -type f -name "*.pyo" -delete 2>/dev/null || true && \
    rm -rf /app/.venv/share/doc 2>/dev/null || true

# -----------------------------------------------------------------------------
# Stage 2: Playwright - Install Chromium browser
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS playwright

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/app/ms-playwright

# Install Playwright Chromium
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
        libcups2 libdrm2 libdbus-1-3 libxkbcommon0 \
        libatspi2.0-0 libxcomposite1 libxdamage1 libxfixes3 \
        libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 && \
    python -m playwright install chromium && \
    python -m playwright install-deps chromium && \
    # Cleanup
    rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/* && \
    # Remove Playwright cache files we don't need
    find /app/ms-playwright -name "*.debug" -delete 2>/dev/null || true

# -----------------------------------------------------------------------------
# Stage 3: Runtime - Final minimal image
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

LABEL org.opencontainers.image.title="Google Maps Lead Scraper" \
      org.opencontainers.image.version="0.1.0"

# Install runtime deps + create user in single layer
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
        libcups2 libdrm2 libdbus-1-3 libxkbcommon0 \
        libatspi2.0-0 libxcomposite1 libxdamage1 libxfixes3 \
        libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 \
        fonts-liberation curl && \
    rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/* && \
    groupadd --gid 1000 appgroup && \
    useradd --uid 1000 --gid appgroup --shell /bin/bash --create-home appuser

WORKDIR /app

# Copy all files in single layer, then fix permissions in same RUN
COPY --from=builder /app/.venv ./.venv
COPY --from=playwright /app/ms-playwright ./ms-playwright
COPY --from=builder /app/src ./src
COPY --from=builder /app/config ./config
COPY --from=builder /app/main.py ./

# Fix permissions and create output dir in single layer
RUN chown -R appuser:appgroup /app && mkdir -p /app/output

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/app/ms-playwright \
    ENVIRONMENT=production \
    HOST=0.0.0.0 \
    PORT=8000

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:${PORT}/api/health || exit 1

CMD ["python", "-m", "src.main", "serve", "--host", "0.0.0.0", "--port", "8000"]
