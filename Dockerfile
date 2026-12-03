# syntax=docker/dockerfile:1

# ---- builder: install pinned deps into a venv ----
FROM python:3.10-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# uv gives fast, reproducible installs from the pinned requirements.txt.
RUN pip install --no-cache-dir uv==0.9.9

COPY requirements.txt ./
RUN python -m venv /opt/venv \
    && VIRTUAL_ENV=/opt/venv uv pip install --no-cache -r requirements.txt

# ---- runtime: non-root, only the venv + source ----
FROM python:3.10-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    # Writable, ephemeral locations for the non-root user (hosts have read-only
    # app dirs; the SQLite runs-store and result cache are non-critical).
    ATLAS_DB=/tmp/atlas.sqlite3 \
    CACHE_DIR=/tmp/atlas-cache/http

# Create an unprivileged user.
RUN groupadd --system app && useradd --system --gid app --home /app app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app agent ./agent
COPY --chown=app:app api ./api
COPY --chown=app:app app ./app
COPY --chown=app:app tools ./tools
COPY --chown=app:app utils ./utils
# Runtime assets the backend loads from disk (versioned prompts).
COPY --chown=app:app prompts ./prompts

USER app

EXPOSE 8000
# Shell form so ${PORT} (injected by Render/Cloud hosts) is expanded; falls back
# to 8000 for local `docker run`.
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
