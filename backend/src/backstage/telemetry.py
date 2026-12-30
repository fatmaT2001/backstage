"""Traces, logs and metrics to Grafana Cloud over OpenTelemetry. Traces: the API's requests, database
queries, and the agents' runs, model calls and tools, plus LiveKit's calls in the voice worker.
Logs: Backstage's own messages. Metrics: the voice worker's CPU and memory."""

import asyncio
import logging
from functools import cache

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk._logs import LoggerProvider, LogRecordProcessor, ReadWriteLogRecord
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.util.re import parse_env_headers

from backstage.config import settings
from backstage.data.session import engine

providers: list[TracerProvider | LoggerProvider | MeterProvider] = []


class HideErrorText(LogRecordProcessor):
    """An error's text can quote the conversation, so only its type is sent."""

    def on_emit(self, log_record: ReadWriteLogRecord) -> None:
        record = log_record.log_record
        hidden = ("exception.message", "exception.stacktrace")
        record.attributes = {
            key: value for key, value in record.attributes.items() if key not in hidden
        }

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def export_to(signal: str) -> dict:
    return {
        "endpoint": f"{settings.otel_exporter_otlp_endpoint}/v1/{signal}",
        "headers": parse_env_headers(settings.otel_exporter_otlp_headers, liberal=True),
        "timeout": 3,
    }


def start_tracing(service: str, app: FastAPI | None = None) -> TracerProvider | None:
    """Call once per process, with the app when there is one. None when no endpoint is set."""
    if not settings.otel_exporter_otlp_endpoint:
        return None
    resource = Resource.create({"service.name": service, "agento11y.record": "true"})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(**export_to("traces"))))
    trace.set_tracer_provider(provider)
    providers.append(provider)
    start_logs(resource)

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine, skip_dep_check=True)
    if app:
        FastAPIInstrumentor.instrument_app(
            app, excluded_urls="api/health", exclude_spans=["receive", "send"]
        )
    return provider


def start_logs(resource: Resource) -> None:
    """Not set as the global provider, so libraries can't send their own records, which can hold
    the conversation."""
    provider = LoggerProvider(resource=resource)
    provider.add_log_record_processor(HideErrorText())
    provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(**export_to("logs"))))
    providers.append(provider)
    handler = LoggingHandler(level=logging.INFO, logger_provider=provider, log_code_attributes=True)
    logging.getLogger("backstage").addHandler(handler)


def start_metrics(resource: Resource) -> None:
    """Only for the voice worker: Vercel pauses the API between requests, so its CPU and memory
    would mislead."""
    from opentelemetry.instrumentation.system_metrics import SystemMetricsInstrumentor

    reader = PeriodicExportingMetricReader(OTLPMetricExporter(**export_to("metrics")))
    provider = MeterProvider(resource=resource, metric_readers=[reader])
    providers.append(provider)
    SystemMetricsInstrumentor(
        config={"process.cpu.time": ["user", "system"], "process.memory.usage": None}
    ).instrument(meter_provider=provider)


@cache
def trace_agents() -> None:
    """Separate from start_tracing because it loads LangChain, which most API requests don't need."""
    if settings.otel_exporter_otlp_endpoint:
        from opentelemetry.instrumentation.genai.langchain import LangChainInstrumentor

        LangChainInstrumentor().instrument()


async def flush_telemetry() -> None:
    await asyncio.gather(*(asyncio.to_thread(provider.force_flush) for provider in providers))
