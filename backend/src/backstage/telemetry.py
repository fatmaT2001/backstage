"""Traces to Grafana Cloud over OpenTelemetry: the API's requests, database queries, and the
agents' runs, model calls and tools. The voice worker adds LiveKit's calls."""

import asyncio
from functools import cache

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.util.re import parse_env_headers

from backstage.config import settings
from backstage.data.session import engine


def start_tracing(service: str, app: FastAPI | None = None) -> TracerProvider | None:
    """Call once per process, with the app when there is one. None when no endpoint is set."""
    if not settings.otel_exporter_otlp_endpoint:
        return None
    exporter = OTLPSpanExporter(
        endpoint=f"{settings.otel_exporter_otlp_endpoint}/v1/traces",
        headers=parse_env_headers(settings.otel_exporter_otlp_headers, liberal=True),
        timeout=3,
    )
    resource = Resource.create({"service.name": service, "agento11y.record": "true"})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine, skip_dep_check=True)
    if app:
        FastAPIInstrumentor.instrument_app(
            app, excluded_urls="api/health", exclude_spans=["receive", "send"]
        )
    return provider


@cache
def trace_agents() -> None:
    """Separate from start_tracing because it loads LangChain, which most API requests don't need."""
    if settings.otel_exporter_otlp_endpoint:
        from opentelemetry.instrumentation.genai.langchain import LangChainInstrumentor

        LangChainInstrumentor().instrument()


async def flush_traces() -> None:
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        await asyncio.to_thread(provider.force_flush)
