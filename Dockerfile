FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/src/app/.venv/bin:$PATH"

WORKDIR /usr/src/app

COPY pyproject.toml uv.lock LICENSE ./

RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --extra server

COPY portainer_utils ./portainer_utils

EXPOSE 80

CMD ["sh", "-c", "exec gunicorn --bind ${HOST:-127.0.0.1}:${PORT:-80} portainer_utils.app:app"]
