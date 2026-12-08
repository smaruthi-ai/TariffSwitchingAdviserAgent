# syntax=docker/dockerfile:1
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Install dependencies first so this layer is cached when only source changes.
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --frozen --no-install-project --no-dev

COPY tariff_adviser ./tariff_adviser
COPY synthetic_data ./synthetic_data
RUN uv sync --frozen --no-dev

RUN useradd --create-home app
USER app

# Week 1 has no API yet: the container runs the engine over every persona.
# From Week 3 this becomes: uvicorn tariff_adviser.api.main:app --host 0.0.0.0 --port 8080
ENTRYPOINT ["uv", "run", "--no-dev", "tariff-switching-adviser"]
CMD ["--all"]
