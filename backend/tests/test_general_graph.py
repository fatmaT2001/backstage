"""Exercise the compiled LangGraph with deterministic chat completions."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage

from backstage.agent.general import chat, graph, middleware, tools
from backstage.agent.general.context import GeneralContext


class Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        assert len(tools) == 5
        return self


@pytest.fixture
def setup_turn(monkeypatch):
    db = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = db
    db.get.return_value = SimpleNamespace(name="Fatma", long_term_memory="Short replies")
    db.scalar.return_value = uuid4()
    for module in (middleware, tools):
        monkeypatch.setattr(module, "SessionFactory", factory)
    monkeypatch.setattr(tools.agents, "list_for_user", AsyncMock(return_value=[]))
    model = Scripted(
        responses=[
            AIMessage(
                content="pre-tool text",
                tool_calls=[{"id": "lookup", "name": "list_agents", "args": {}}],
            ),
            AIMessage(content="No saved agents yet."),
        ]
    )
    compiled = graph.build_graph(model)
    monkeypatch.setattr(graph, "get_graph", lambda: compiled)
    return db


@pytest.mark.asyncio
async def test_graph_and_speech_order(setup_turn):
    async def before(name):
        assert name == "list_agents"
        setup_turn.scalar.assert_not_awaited()

    ctx = GeneralContext(uuid4(), uuid4(), "voice", before)
    events = [
        e async for e in graph.stream_events([HumanMessage("Who can I practice with?")], "", ctx)
    ]
    assert events == [
        {"type": "tool_start", "name": "list_agents"},
        {"type": "tool_end", "name": "list_agents"},
        {"type": "text", "text": "No saved agents yet."},
    ]
    tools.agents.list_for_user.assert_awaited_once_with(setup_turn, ctx.user_id)


@pytest.mark.asyncio
async def test_cancel_before_tool(setup_turn):
    async def interrupt(_):
        raise InterruptedError

    ctx = GeneralContext(uuid4(), uuid4(), "voice", interrupt)
    with pytest.raises(InterruptedError):
        async for _ in graph.stream_events([HumanMessage("List partners")], "", ctx):
            pass
    setup_turn.scalar.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirm_delete_only_after_matching_prompt(monkeypatch):
    owner, thread, partner = uuid4(), uuid4(), str(uuid4())
    monkeypatch.setattr(
        chat, "load_turn", AsyncMock(return_value=([HumanMessage("yes")], "", partner))
    )
    monkeypatch.setattr(chat, "save_reply", AsyncMock())
    delete = AsyncMock(return_value={"deleted": partner})
    monkeypatch.setattr(chat, "manage_agents", SimpleNamespace(ainvoke=delete))
    events = [
        event async for event in chat.conversation_events(GeneralContext(owner, thread), "yes")
    ]
    assert events[-1]["type"] == "text"
    assert delete.call_args.kwargs["config"]["configurable"]["confirmed_delete_id"] == partner
