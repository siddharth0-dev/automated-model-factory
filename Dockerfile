FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY src ./src
RUN python -m pip install --no-cache-dir uv==0.13.7 \
    && uv sync --locked --no-dev \
    && rm -rf /root/.cache

COPY alembic.ini .
COPY alembic ./alembic

USER nobody

EXPOSE 8000

CMD ["/app/.venv/bin/uvicorn", "amf.app:app", "--host", "0.0.0.0", "--port", "8000"]
