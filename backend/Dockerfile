FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[agent]" && useradd --create-home appuser
USER appuser
RUN DATABASE_URL=postgresql://build@localhost/build SUPABASE_URL=https://build \
    python -m backstage.worker download-files
CMD ["python", "-m", "backstage.worker", "start"]
