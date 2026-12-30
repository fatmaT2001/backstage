"""Run by test_telemetry.py in its own process, since tracing is set up once, at import. Prints the
spans that a local receiver got after each request, and the logs."""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

received = []
logs = []


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/v1/logs":
            for resource in ExportLogsServiceRequest.FromString(body).resource_logs:
                for scope in resource.scope_logs:
                    logs.extend(scope.log_records)
        else:
            for resource in ExportTraceServiceRequest.FromString(body).resource_spans:
                for scope in resource.scope_spans:
                    received.extend(scope.spans)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


receiver = HTTPServer(("127.0.0.1", 0), Receiver)
threading.Thread(target=receiver.serve_forever, daemon=True).start()
os.environ.update(
    DATABASE_URL="postgresql://user:password@127.0.0.1:1/test",
    SUPABASE_URL="https://example.supabase.co",
    OTEL_EXPORTER_OTLP_ENDPOINT=f"http://127.0.0.1:{receiver.server_port}",
    OTEL_EXPORTER_OTLP_HEADERS="",
    # Long enough that only the flush can export.
    OTEL_BSP_SCHEDULE_DELAY="600000",
    OTEL_BLRP_SCHEDULE_DELAY="600000",
)

from backstage import main

assert "langchain_core" not in sys.modules, "The API must start without LangChain"

# isort: split
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from backstage.data.session import engine
from backstage.telemetry import trace_agents


@main.app.get("/api/broken")
async def broken():
    raise RuntimeError("a secret line")


@main.app.get("/api/streamed")
async def streamed():
    async def chunks():
        for _ in range(5):
            yield "chunk"

    return StreamingResponse(chunks())


@main.app.get("/api/queried")
async def queried():
    async with engine.connect():
        pass


class NamedModel(FakeListChatModel):
    model_name: str = "fake"


@main.app.get("/api/asked")
async def asked():
    trace_agents()
    agent = create_agent(NamedModel(responses=["a private answer"]))
    await agent.ainvoke({"messages": [("user", "a private question")]})


client = TestClient(main.app, raise_server_exceptions=False)
result = {}
for path in ("me", "broken", "streamed", "queried", "asked", "health"):
    received.clear()
    client.get(f"/api/{path}")
    result[path] = [span.name for span in received]
    assert "private" not in str(received)
assert "secret" not in str(logs)
result["logs"] = [log.body.string_value for log in logs]
print(json.dumps(result))
