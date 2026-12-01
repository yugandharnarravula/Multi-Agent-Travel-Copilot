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
    PATH="/opt/venv/bin:$PATH"

# Create an unprivileged user.
RUN groupadd --system app && useradd --system --gid app --home /app app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app agent ./agent
COPY --chown=app:app api ./api
COPY --chown=app:app app ./app
COPY --chown=app:app tools ./tools
COPY --chown=app:app utils ./utils

USER app

EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
