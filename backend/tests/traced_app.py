"""Run by test_telemetry.py in its own process, since tracing is set up once, at import. Prints the
spans that a local receiver got after each request."""

import json
import sys

from receiver import grafana, langsmith_runs

# isort: split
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
    raise RuntimeError("broken")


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
    grafana.clear()
    langsmith_runs.clear()
    client.get(f"/api/{path}")
    result[path] = [span.name for span in grafana]
    assert "private" not in str(grafana)
    for text in (b"a private question", b"a private answer"):
        assert (text in langsmith_runs) == (path == "asked"), (path, text)
print(json.dumps(result))
