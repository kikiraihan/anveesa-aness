# --- Builder stage ---
FROM python:3.12-slim AS builder

WORKDIR /build

# Install build deps
RUN pip install --upgrade pip hatchling

# Copy project metadata first (layer cache)
COPY pyproject.toml .
COPY aness/ aness/

# Install project and dependencies into a virtual env
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir -e .

# --- Final stage ---
FROM python:3.12-slim

WORKDIR /app

# Copy virtualenv from builder
COPY --from=builder /opt/venv /opt/venv

# Copy app source
COPY aness/ aness/
COPY config.yaml .
COPY alembic.ini .

ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000

CMD ["uvicorn", "aness.main:app", "--host", "0.0.0.0", "--port", "8000"]
