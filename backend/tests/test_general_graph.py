"""Run the compiled agent with scripted model replies, and the consent around it."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage, messages_to_dict

from backstage.agent.general import card, consent, graph, middleware, tools
from backstage.agent.general.context import GeneralContext


class Scripted(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        assert len(tools) == 5
        return self


@pytest.fixture
def db(monkeypatch):
    session = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    session.get.return_value = SimpleNamespace(name="Mona", long_term_memory="Short replies")
    session.scalar.return_value = uuid4()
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
    context = GeneralContext(uuid4(), uuid4())

    *shown, last = await collect(
        graph.stream_events([HumanMessage("Who can I practice with?")], "", context)
    )

    assert shown == [
        {"type": "tool_start", "name": "list_agents"},
        {"type": "tool_end", "name": "list_agents", "ok": True},
        {"type": "text", "text": "No partners yet."},
    ]
    assert last["type"] == "steps"
    call, answer, reply = graph.to_messages("assistant", "No partners yet.", last["steps"])
    assert [item["id"] for item in call.tool_calls] == ["1"]
    assert answer.tool_call_id == "1"
    assert reply == AIMessage("No partners yet.")
    tools.agents.list_for_user.assert_awaited_once_with(db, context.user_id)


@pytest.mark.asyncio
async def test_a_plain_yes_to_the_question_deletes_without_the_model(monkeypatch):
    partner = str(uuid4())
    delete = AsyncMock(return_value={"deleted": partner, "name": "Daniel"})
    monkeypatch.setattr(consent, "manage_agents", SimpleNamespace(ainvoke=delete))
    monkeypatch.setattr(graph, "get_graph", lambda: pytest.fail("the model must not run"))

    events = await collect(
        consent.stream_answer([HumanMessage("أيوه")], "", GeneralContext(uuid4(), uuid4()), partner)
    )

    assert delete.call_args.kwargs["config"]["configurable"]["confirmed_delete_id"] == partner
    assert [event["type"] for event in events] == ["tool_start", "tool_end", "text", "steps"]
    assert events[2]["text"] == "مسحت الشخصية وكل تدريباتها."
    assert consent.asked_to_delete(events[3]["steps"]) is None


@pytest.mark.asyncio
async def test_any_other_answer_goes_to_the_model(db, monkeypatch):
    script(monkeypatch, AIMessage("Okay, I'll keep Daniel."))
    delete = AsyncMock()
    monkeypatch.setattr(consent, "manage_agents", SimpleNamespace(ainvoke=delete))

    events = await collect(
        consent.stream_answer(
            [HumanMessage("No, keep him")], "", GeneralContext(uuid4(), uuid4()), str(uuid4())
        )
    )

    delete.assert_not_awaited()
    assert {"type": "text", "text": "Okay, I'll keep Daniel."} in events


@pytest.mark.asyncio
async def test_a_delete_request_ends_with_the_fixed_question(monkeypatch):
    partner = str(uuid4())

    async def run(messages, summary, context):
        yield {"type": "tool_start", "name": "manage_agents"}
        context.pending = {"confirmation_required": partner, "name": "Daniel"}
        yield {"type": "tool_end", "name": "manage_agents", "ok": True}
        yield {"type": "text", "text": "Deleted Daniel."}
        yield {"type": "steps", "steps": []}

    monkeypatch.setattr(consent, "stream_events", run)

    events = await collect(
        consent.stream_answer(
            [HumanMessage("Delete Daniel")], "", GeneralContext(uuid4(), uuid4()), None
        )
    )

    texts = [event["text"] for event in events if event["type"] == "text"]
    assert texts == [consent.question("Daniel", arabic=False)]


def test_a_question_the_user_did_not_hear_is_dropped():
    partner = str(uuid4())
    steps = messages_to_dict(
        [
            AIMessage(
                "",
                tool_calls=[
                    {"id": "1", "name": "list_agents", "args": {}},
                    {"id": "2", "name": "manage_agents", "args": {"action": "delete"}},
                ],
            ),
            ToolMessage(json.dumps({"agents": []}), tool_call_id="1", name="list_agents"),
            ToolMessage(
                json.dumps({"confirmation_required": partner, "name": "Daniel"}),
                tool_call_id="2",
                name="manage_agents",
            ),
        ]
    )

    assert consent.asked_to_delete(steps) == partner
    kept = consent.without_question(steps)
    assert consent.asked_to_delete(kept) is None
    call, answer = graph.to_messages("assistant", "", kept)[:2]
    assert [item["id"] for item in call.tool_calls] == ["1"]
    assert answer.tool_call_id == "1"


def test_steps_saved_in_another_shape_are_skipped():
    call = AIMessage("", tool_calls=[{"name": "list_agents", "args": {}, "id": "c1"}])
    steps = [{"name": "list_agents"}, *messages_to_dict([call])]

    messages = graph.to_messages("assistant", "Here they are.", steps)

    assert [type(message) for message in messages] == [AIMessage, AIMessage]
    assert consent.asked_to_delete([{"name": "manage_agents"}]) is None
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
async def test_a_proposal_saves_nothing_and_leaves_a_plan_card(db, monkeypatch):
    db.scalar.side_effect = [uuid4(), 0]
    call = {"id": "1", "name": "manage_agents", "args": {"action": "create", **PLAN}}
    script(monkeypatch, AIMessage("", tool_calls=[call]), AIMessage("Here's Tarek."))

    *_, last = await collect(
        graph.stream_events([HumanMessage("Go")], "", GeneralContext(uuid4(), uuid4()))
    )

    assert db.scalar.await_count == 2
    assert card.proposed_agent(last["steps"]) == PLAN
    assert card.agent_card(last["steps"]) == {"status": "plan", "agent_id": None, **PLAN}


@pytest.mark.asyncio
async def test_a_plain_yes_to_the_plan_saves_it_without_the_model(monkeypatch):
    agent_id = str(uuid4())
    save = AsyncMock(return_value={"created": agent_id, **PLAN})
    monkeypatch.setattr(consent, "save_agent", save)
    monkeypatch.setattr(graph, "get_graph", lambda: pytest.fail("the model must not run"))
    context = GeneralContext(uuid4(), uuid4())

    events = await collect(
        consent.stream_answer([HumanMessage("Create it")], "", context, None, PLAN)
    )

    save.assert_awaited_once_with(context.user_id, PLAN)
    assert [event["type"] for event in events] == ["tool_start", "tool_end", "text", "steps"]
    assert events[2]["text"] == consent.ready("Tarek", arabic=False)
    assert card.agent_card(events[3]["steps"])["agent_id"] == agent_id
    assert card.proposed_agent(events[3]["steps"]) is None


@pytest.mark.asyncio
async def test_a_change_to_the_plan_goes_to_the_model(db, monkeypatch):
    script(monkeypatch, AIMessage("Sure, a tougher Tarek."))
    save = AsyncMock()
    monkeypatch.setattr(consent, "save_agent", save)

    events = await collect(
        consent.stream_answer(
            [HumanMessage("Make him tougher")], "", GeneralContext(uuid4(), uuid4()), None, PLAN
        )
    )

    save.assert_not_awaited()
    assert {"type": "text", "text": "Sure, a tougher Tarek."} in events
