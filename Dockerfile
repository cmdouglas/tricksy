# The local stack's one image: compose.yaml runs the API, the emails and the bots from it. AWS does
# not use this; there the code runs in Lambda, packaged by infra/ (DESIGN.md §14).
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1

WORKDIR /app
# Dependencies first, so that changing the code does not reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra server --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --extra server

ENV PATH=/app/.venv/bin:$PATH
USER nobody
