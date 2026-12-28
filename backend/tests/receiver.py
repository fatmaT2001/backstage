"""A local stand-in for Grafana and LangSmith, for the scripts that test_telemetry.py runs."""

import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import zstandard
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

grafana = []
langsmith_calls = []
langsmith_runs = bytearray()


def spans(body: bytes) -> list:
    return [
        span
        for resource in ExportTraceServiceRequest.FromString(body).resource_spans
        for scope in resource.scope_spans
        for span in scope.spans
    ]


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/v1/traces":
            grafana.extend(spans(body))
        elif self.path == "/otel/v1/traces":
            langsmith_calls.extend(spans(body))
        else:
            if self.headers.get("Content-Encoding") == "zstd":
                body = zstandard.ZstdDecompressor().decompressobj().decompress(body)
            langsmith_runs.extend(body)
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Receiver)
threading.Thread(target=server.serve_forever, daemon=True).start()
address = f"http://127.0.0.1:{server.server_port}"
os.environ.update(
    DATABASE_URL="postgresql://user:password@127.0.0.1:1/test",
    SUPABASE_URL="https://example.supabase.co",
    OTEL_EXPORTER_OTLP_ENDPOINT=address,
    OTEL_EXPORTER_OTLP_HEADERS="",
    # Long enough that only the flush can export.
    OTEL_BSP_SCHEDULE_DELAY="600000",
    LANGSMITH_ENDPOINT=address,
    LANGSMITH_API_KEY="test-key",
    LANGSMITH_PROJECT="test",
)
