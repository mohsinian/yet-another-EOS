# syntax=docker/dockerfile:1

# base: locked runtime dependencies and the code. runtime and test both start from it.
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev
COPY . .

# runtime: the API as a non-root user. The entrypoint migrates and seeds, logging to stderr.
FROM base AS runtime
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
USER app
EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

# test: the same code with the dev dependencies (pytest, ruff, ...).
FROM base AS test
RUN uv sync --frozen
CMD ["pytest"]
