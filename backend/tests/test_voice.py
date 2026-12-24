"""Offline tests for token grants and the call's answers."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, ToolMessage, messages_to_dict
from livekit import api

from backstage import voice


def test_voice_token(monkeypatch):
    key, secret = "test-key", "local-only-test-secret-for-livekit-1234"
    monkeypatch.setattr(
        voice,
        "settings",
        SimpleNamespace(
            livekit_url="wss://example.test", livekit_api_key=key, livekit_api_secret=secret
        ),
    )
    user_id, conversation_id = uuid4(), uuid4()
    rooms = set()
    for _ in range(2):
        result = voice.create_voice_token(user_id, conversation_id)
        assert result["url"] == "wss://example.test"
        claims = api.TokenVerifier(key, secret).verify(result["token"])
        assert claims.identity == f"user-{user_id}"
        assert claims.video.room_join
        assert claims.video.can_publish_data
        assert claims.video.room.startswith(f"backstage-{conversation_id}-")
        rooms.add(claims.video.room)
        (dispatch,) = claims.room_config.agents
        assert dispatch.agent_name == voice.AGENT_NAME
        assert json.loads(dispatch.metadata) == {
            "agent_type": "general",
            "user_id": str(user_id),
            "conversation_id": str(conversation_id),
        }
    assert len(rooms) == 2


@pytest.fixture
def assistant(monkeypatch):
    pytest.importorskip("livekit.agents", reason="requires the agent extra")
    from backstage.agent.general import assistant

    monkeypatch.setattr(assistant, "get_graph", lambda: object())
    return assistant


def make_agent(assistant, chat_ctx):
    from backstage.agent.general.context import GeneralContext

    return assistant.GeneralAgent(
        GeneralContext(uuid4(), uuid4(), channel="voice"),
        "",
        chat_ctx,
        {},
        AsyncMock(),
        AsyncMock(),
    )


async def spoken(agent, chat_ctx):
    return [text async for text in agent.llm_node(chat_ctx, [], None)]


@pytest.mark.asyncio
async def test_call_speaks_the_answer_and_shows_each_tool(assistant, monkeypatch):
    seen = {}

    async def answer(messages, summary, context, asked, plan):
        seen["messages"], seen["asked"], seen["plan"] = messages, asked, plan
        yield {"type": "tool_start", "name": "manage_agents"}
        yield {"type": "tool_end", "name": "manage_agents", "ok": True}
        yield {"type": "text", "text": "Daniel is ready."}
        yield {"type": "steps", "steps": ["step"]}

    monkeypatch.setattr(assistant, "stream_answer", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Make me an interviewer")
    agent = make_agent(assistant, chat_ctx)

    assert await spoken(agent, chat_ctx) == ["Daniel is ready."]
    assert [call.args for call in agent.show_tool.await_args_list] == [("manage_agents",), ("",)]
    agent.refresh.assert_awaited_once()
    assert agent.last_steps == ["step"]
    assert seen["asked"] is None
    assert seen["plan"] is None
    assert seen["messages"][-1].text == "Make me an interviewer"


@pytest.mark.asyncio
async def test_call_passes_on_the_question_of_the_reply_just_before(assistant, monkeypatch):
    partner = str(uuid4())
    seen = {}

    async def answer(messages, summary, context, asked, plan):
        seen["asked"] = asked
        yield {"type": "text", "text": "Deleted."}

    monkeypatch.setattr(assistant, "stream_answer", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Delete Daniel")
    question = chat_ctx.add_message(role="assistant", content="Delete Daniel? Say yes.")
    chat_ctx.add_message(role="user", content="yes")
    agent = make_agent(assistant, chat_ctx)
    agent.steps[question.id] = messages_to_dict(
        [
            AIMessage("", tool_calls=[{"id": "1", "name": "manage_agents", "args": {}}]),
            ToolMessage(
                json.dumps({"confirmation_required": partner, "name": "Daniel"}),
                tool_call_id="1",
                name="manage_agents",
            ),
        ]
    )

    await spoken(agent, chat_ctx)

    assert seen["asked"] == partner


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


def tool_steps(answer: dict) -> list[dict]:
    return messages_to_dict(
        [
            AIMessage("", tool_calls=[{"id": "1", "name": "manage_agents", "args": {}}]),
            ToolMessage(json.dumps(answer), tool_call_id="1", name="manage_agents"),
        ]
    )


@pytest.mark.asyncio
async def test_call_passes_on_the_plan_just_before_and_shows_the_new_card(assistant, monkeypatch):
    agent_id = str(uuid4())
    seen = {}

    async def answer(messages, summary, context, asked, plan):
        seen["plan"] = plan
        yield {"type": "text", "text": "Tarek is ready."}
        yield {"type": "steps", "steps": tool_steps({"created": agent_id, **PLAN})}

    monkeypatch.setattr(assistant, "stream_answer", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Set up my manager")
    proposal = chat_ctx.add_message(role="assistant", content="Here's Tarek.")
    chat_ctx.add_message(role="user", content="Create it")
    agent = make_agent(assistant, chat_ctx)
    agent.show_card = AsyncMock()
    agent.steps[proposal.id] = tool_steps({"plan": PLAN})

    await spoken(agent, chat_ctx)

    assert seen["plan"] == PLAN
    shown = agent.show_card.await_args.args[0]
    assert (shown["status"], shown["agent_id"], shown["name"]) == ("created", agent_id, "Tarek")


@pytest.mark.asyncio
async def test_call_says_sorry_in_the_users_language_when_no_model_answers(assistant, monkeypatch):
    async def answer(messages, summary, context, asked, plan):
        raise RuntimeError("429 Too Many Requests")
        yield

    monkeypatch.setattr(assistant, "stream_answer", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="عايزة أتدرب")
    agent = make_agent(assistant, chat_ctx)

    assert await spoken(agent, chat_ctx) == [assistant.SORRY[assistant.Failure.RATE_LIMITED][1]]
