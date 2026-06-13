# Use official Python slim image
FROM python:3.13-slim

# The uv binary is available as a separate image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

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

ENTRYPOINT ["./entrypoint.sh"]
