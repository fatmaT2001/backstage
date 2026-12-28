import os

os.environ.update(
    DATABASE_URL="postgresql://user:password@localhost:5432/test",
    SUPABASE_URL="https://example.supabase.co",
    OTEL_EXPORTER_OTLP_ENDPOINT="",
    LANGSMITH_API_KEY="",
)
