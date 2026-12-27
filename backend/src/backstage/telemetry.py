"""Traces to Grafana Cloud over OpenTelemetry.

Import this before FastAPI and SQLAlchemy: it patches both as it loads.
"""

import asyncio

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.util.re import parse_env_headers

from backstage.config import settings

if settings.otel_exporter_otlp_endpoint:
    exporter = OTLPSpanExporter(
        endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces",
        headers=parse_env_headers(settings.otel_exporter_otlp_headers, liberal=True),
        timeout=3,
    )
    provider = TracerProvider(resource=Resource.create({"service.name": "backstage-api"}))
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor().instrument(excluded_urls="api/health", exclude_spans=["receive", "send"])
    SQLAlchemyInstrumentor().instrument(skip_dep_check=True)


async def flush_traces() -> None:
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        await asyncio.to_thread(provider.force_flush)
