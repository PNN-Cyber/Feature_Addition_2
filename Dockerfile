# Use official Python slim image
FROM python:3.13-slim

# The uv binary is available as a separate image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set work directory
WORKDIR /app

# Install system-level dependencies for WeasyPrint (Cairo/Pango/Glib/shared-mime-info)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libcairo2 \
    libglib2.0-0 \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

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
