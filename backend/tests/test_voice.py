"""Offline tests for token grants and the call's answers."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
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
        GeneralContext(uuid4(), channel="voice"),
        "",
        chat_ctx,
        {},
        AsyncMock(),
        AsyncMock(),
        AsyncMock(),
    )


async def spoken(agent, chat_ctx):
    return [text async for text in agent.llm_node(chat_ctx, [], None)]


@pytest.mark.asyncio
async def test_call_speaks_the_answer_and_shows_each_tool(assistant, monkeypatch):
    seen = {}

    async def answer(messages, summary, context):
        seen["messages"] = messages
        yield {"type": "tool_start", "name": "list_agents"}
        yield {"type": "tool_end", "name": "list_agents", "ok": True, "card": None}
        yield {"type": "text", "text": "You have no partners yet."}
        yield {"type": "steps", "steps": ["step"]}

    monkeypatch.setattr(assistant, "stream_events", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Who can I practice with?")
    agent = make_agent(assistant, chat_ctx)

    assert await spoken(agent, chat_ctx) == ["You have no partners yet."]
    assert [call.args for call in agent.show_tool.await_args_list] == [("list_agents",), ("",)]
    agent.refresh.assert_not_awaited()
    agent.show_card.assert_not_awaited()
    assert agent.last_steps == ["step"]
    assert seen["messages"][-1].text == "Who can I practice with?"


@pytest.mark.asyncio
async def test_call_shows_the_card_a_tool_answers_with(assistant, monkeypatch):
    card = {"agent_id": str(uuid4()), "status": "created", "name": "Tarek"}

    async def answer(messages, summary, context):
        yield {"type": "tool_start", "name": "create_agent"}
        yield {"type": "tool_end", "name": "create_agent", "ok": True, "card": card}
        yield {"type": "text", "text": "Here's Tarek."}

    monkeypatch.setattr(assistant, "stream_events", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Make me an interviewer")
    agent = make_agent(assistant, chat_ctx)

    assert await spoken(agent, chat_ctx) == ["Here's Tarek."]
    agent.show_card.assert_awaited_once_with(card)
    agent.refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_call_says_sorry_in_the_users_language_when_no_model_answers(assistant, monkeypatch):
    async def answer(messages, summary, context):
        raise RuntimeError("429 Too Many Requests")
        yield

    monkeypatch.setattr(assistant, "stream_events", answer)
    chat_ctx = assistant.ChatContext.empty()
    chat_ctx.add_message(role="user", content="عايزة أتدرب")
    agent = make_agent(assistant, chat_ctx)

    assert await spoken(agent, chat_ctx) == [assistant.SORRY[assistant.Failure.RATE_LIMITED][1]]
