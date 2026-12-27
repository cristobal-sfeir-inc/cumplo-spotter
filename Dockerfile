# syntax=docker/dockerfile:1

# Base container with Python official image
FROM python:3.13-slim-bookworm AS base

# Set up Python environment variables
ENV LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=random \
    PYTHONFAULTHANDLER=1 \
    PYTHONUNBUFFERED=1

# Set up base work directory
WORKDIR /app

# =================================================================

# Build container with Poetry
FROM base AS builder

# Set Poetry and pip environment variables
ENV POETRY_VERSION=2.4.1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100

# Install Poetry
RUN pip install --no-cache-dir "poetry==$POETRY_VERSION"

# Copy only the dependencies related files
COPY pyproject.toml poetry.lock ./
COPY cumplo_spotter ./cumplo_spotter

# Install dependencies and the project globally.
# The registry token is short-lived and mounted only for this step, so it never reaches an image layer.
RUN --mount=type=secret,id=cumplo_pypi_token,required=true \
    POETRY_HTTP_BASIC_CUMPLO_PYPI_USERNAME=oauth2accesstoken \
    POETRY_HTTP_BASIC_CUMPLO_PYPI_PASSWORD="$(cat /run/secrets/cumplo_pypi_token)" \
    poetry install --without dev --no-cache

# =================================================================

# Runtime container with the app
FROM base AS runtime

# Copy global site-packages from builder
COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy the rest of the code
COPY . ./

# =================================================================

# Local development container, reloads on code changes
FROM runtime AS development
CMD ["uvicorn", "--reload", "--host", "0.0.0.0", "--port", "8080", "cumplo_spotter.main:app"]

# =================================================================

# Production container (default target)
FROM runtime AS production
# NOTE: A single worker, because the cache of details lives in memory
CMD ["uvicorn", "--host", "0.0.0.0", "--port", "8080", "cumplo_spotter.main:app"]
