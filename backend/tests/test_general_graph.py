"""Run the compiled agent with scripted model replies."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, messages_to_dict

from backstage.agent.general import graph, middleware, tools
from backstage.agent.general.context import GeneralContext


class Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        assert len(tools) == 7
        return self


@pytest.fixture
def db(monkeypatch):
    session = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    session.get.return_value = SimpleNamespace(name="Mona", long_term_memory="Short replies")
    for module in (middleware, tools):
        monkeypatch.setattr(module, "SessionFactory", factory)
    monkeypatch.setattr(tools.agents, "list_for_user", AsyncMock(return_value=[]))
    return session


def script(monkeypatch, *replies):
    compiled = graph.build_graph(Scripted(responses=list(replies)))
    monkeypatch.setattr(graph, "get_graph", lambda: compiled)


async def collect(events):
    return [event async for event in events]


@pytest.mark.asyncio
async def test_events_report_each_tool_then_the_answer_then_the_steps(db, monkeypatch):
    script(
        monkeypatch,
        AIMessage("Let me look.", tool_calls=[{"id": "1", "name": "list_agents", "args": {}}]),
        AIMessage("No partners yet."),
    )
    context = GeneralContext(uuid4())

    *shown, last = await collect(
        graph.stream_events([HumanMessage("Who can I practice with?")], "", context)
    )

    assert shown == [
        {"type": "tool_start", "name": "list_agents"},
        {"type": "tool_end", "name": "list_agents", "ok": True, "card": None},
        {"type": "text", "text": "No partners yet."},
    ]
    assert last["type"] == "steps"
    call, answer, reply = graph.to_messages("assistant", "No partners yet.", last["steps"])
    assert [item["id"] for item in call.tool_calls] == ["1"]
    assert answer.tool_call_id == "1"
    assert reply == AIMessage("No partners yet.")
    tools.agents.list_for_user.assert_awaited_once_with(db, context.user_id)


def test_steps_saved_in_another_shape_are_skipped():
    call = AIMessage("", tool_calls=[{"name": "list_agents", "args": {}, "id": "c1"}])
    steps = [{"name": "list_agents"}, *messages_to_dict([call])]

    messages = graph.to_messages("assistant", "Here they are.", steps)

    assert [type(message) for message in messages] == [AIMessage, AIMessage]
    assert graph.to_messages("user", "Hi", None)[0].content == "Hi"


PLAN = {
    "name": "Tarek",
    "role": "Your manager",
    "persona": "Calm and brief.",
    "scenario": "You ask Tarek for a raise.",
    "difficulty": "medium",
    "avatar": "tarek",
    "language": "English",
    "training_objectives": [{"title": "Say your number early"}],
}


@pytest.mark.asyncio
async def test_a_created_partner_is_the_card_in_its_tool_end_and_its_steps(db, monkeypatch):
    agent_id = uuid4()
    created = SimpleNamespace(id=agent_id, **PLAN)
    monkeypatch.setattr(tools.agents, "create", AsyncMock(return_value=created))
    call = {"id": "1", "name": "create_agent", "args": {"partner": PLAN}}
    script(monkeypatch, AIMessage("", tool_calls=[call]), AIMessage("Here's Tarek."))
    context = GeneralContext(uuid4())

    *shown, last = await collect(graph.stream_events([HumanMessage("Go")], "", context))

    card = {"agent_id": str(agent_id), "status": "created", **PLAN}
    tools.agents.create.assert_awaited_once_with(db, context.user_id, PLAN)
    assert [event["type"] for event in shown] == ["tool_start", "tool_end", "text"]
    assert shown[1]["card"] == card
    _, answer, _ = graph.to_messages("assistant", "Here's Tarek.", last["steps"])
    assert graph.AgentCard.from_answer(answer.text).model_dump(mode="json") == card
