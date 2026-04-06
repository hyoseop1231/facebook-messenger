# Multi-stage Dockerfile for fb-messenger
# NOTE: Chrome CDP extraction is NOT supported inside Docker.
# Docker is intended for: parse, merge, sync, status commands only.

# =============================================================================
# Stage 1: Dependencies
# =============================================================================
FROM python:3.12-slim AS builder

WORKDIR /build

# Install build dependencies
COPY pyproject.toml ./
COPY src/ ./src/

RUN pip install --no-cache-dir --prefix=/install .
RUN pip install --no-cache-dir --prefix=/install ".[neo4j]"

# =============================================================================
# Stage 2: Runtime
# =============================================================================
FROM python:3.12-slim AS runtime

LABEL maintainer="Hyo-Seop Kim"
LABEL description="Facebook Messenger data extraction and processing toolkit"

# Create non-root user
RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid 1000 --create-home appuser

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
WORKDIR /app
COPY src/ ./src/
COPY pyproject.toml ./

# Create directories for volume mounts
RUN mkdir -p /app/output /app/messenger_backup && \
    chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Default environment variables
ENV OUTPUT_DIR=/app/output \
    BACKUP_DIR=/app/messenger_backup \
    LOG_LEVEL=INFO \
    LOG_FORMAT=json \
    PYTHONUNBUFFERED=1

# Health check: verify CLI is functional
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -m fb_messenger info || exit 1

# Default command: show status
ENTRYPOINT ["python", "-m", "fb_messenger"]
CMD ["status"]
