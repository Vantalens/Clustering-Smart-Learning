FROM python:3.13-slim
WORKDIR /workspace
COPY pyproject.toml uv.lock* ./
RUN pip install --no-cache-dir "uv==0.11.29" && uv sync --locked --no-dev
COPY apps/api ./apps/api
COPY alembic.ini ./alembic.ini
COPY workers ./workers
CMD ["uv", "run", "uvicorn", "app.main:app", "--app-dir", "apps/api", "--host", "0.0.0.0", "--port", "8000"]
