FROM python:3.13.9-slim-bookworm@sha256:b685a4fa58bb19d1814d78a1ec0f0208f351452724f78b20212c984d6e124a34
WORKDIR /workspace
COPY pyproject.toml uv.lock* ./
RUN pip install --no-cache-dir "uv==0.11.29" && uv sync --locked --no-dev
COPY apps/api ./apps/api
COPY alembic.ini ./alembic.ini
COPY workers ./workers
COPY scripts ./scripts
CMD ["uv", "run", "--no-dev", "uvicorn", "app.main:app", "--app-dir", "apps/api", "--host", "0.0.0.0", "--port", "8000"]
