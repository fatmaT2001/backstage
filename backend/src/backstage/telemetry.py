"""Traces to Grafana Cloud over OpenTelemetry: the API's requests, database queries, and the
agents' runs, model calls and tools, without any conversation text.

LangSmith gets the AI's work with its text: LangChain's runs from here, and calls from the voice
worker, which sends nothing to Grafana."""

import asyncio
import os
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


def start_tracing(service: str, app: FastAPI) -> None:
    """Call once per process. Does nothing when no endpoint is set."""
    if not settings.otel_exporter_otlp_endpoint:
        return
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
    FastAPIInstrumentor.instrument_app(
        app, excluded_urls="api/health", exclude_spans=["receive", "send"]
    )


@cache
def trace_agents() -> None:
    """Separate from start_tracing because it loads LangChain, which most API requests don't need."""
    # True only where start_tracing ran, so the voice worker's runs reach LangSmith once.
    if SQLAlchemyInstrumentor().is_instrumented_by_opentelemetry:
        from opentelemetry.instrumentation.genai.langchain import LangChainInstrumentor

        LangChainInstrumentor().instrument()
    if settings.langsmith_api_key:
        # LangChain reads these from the environment, which .env doesn't fill.
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project


def flush_langsmith() -> None:
    if settings.langsmith_api_key and trace_agents.cache_info().currsize:
        from langchain_core.tracers.langchain import get_client

        get_client().flush(timeout=3)


async def flush_traces() -> None:
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        await asyncio.to_thread(provider.force_flush)
    await asyncio.to_thread(flush_langsmith)
