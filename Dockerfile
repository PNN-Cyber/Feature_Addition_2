# Use official Python slim image
FROM python:3.13-slim

# Pin uv version for reproducible builds
COPY --from=ghcr.io/astral-sh/uv:0.15.0 /uv /uvx /bin/

# Set work directory
WORKDIR /app

# Copy dependency files first (for layer caching) and install dependencies
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

# Copy all source code
COPY . .

# Set permissions on entrypoint
RUN chmod +x entrypoint.sh

# Expose FastAPI port
EXPOSE 8000

# Add the virtual environment's bin to PATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app:/app/src"

# Ensure stdout/stderr are unbuffered for live log output in docker logs
ENV PYTHONUNBUFFERED=1

# Run as non-root for security
RUN groupadd -r app && useradd -r -g app -d /app app && \
    mkdir -p /data && chown -R app:app /app /data
USER app

ENTRYPOINT ["./entrypoint.sh"]
