"""Offline tests for token grants and the voice-only turn hook."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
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
def call(monkeypatch):
    pytest.importorskip("livekit.agents", reason="requires the agent extra")
    from backstage.agent.general import assistant

    user, thread = uuid4(), uuid4()
    refresh = AsyncMock()
    session = Mock(user_state="listening")
    session.say.return_value = Mock(interrupted=False, wait_for_playout=AsyncMock())
    session.say.return_value.exception.return_value = None
    session.say.return_value.chat_items = []
    monkeypatch.setattr(assistant, "save_reply", AsyncMock())
    agent = assistant.GeneralAssistant(user, thread, refresh)
    monkeypatch.setattr(type(agent), "session", property(lambda self: session))

    async def send(text):
        message = assistant.llm.ChatMessage(role="user", content=[text])
        with pytest.raises(assistant.llm.StopResponse):
            await asyncio.wait_for(
                agent.on_user_turn_completed(assistant.llm.ChatContext.empty(), message), 2
            )

    return SimpleNamespace(
        user=user, thread=thread, session=session, send=send, refresh=refresh, assistant=assistant
    )


@pytest.mark.asyncio
async def test_speaks_before_each_effect(call, monkeypatch):
    events = []

    async def play():
        events.append("played")

    async def run(user_id, conversation_id, text, *, channel, before_tool):
        assert (user_id, conversation_id, text, channel) == (
            call.user,
            call.thread,
            "عايزة أتدرب",
            "voice",
        )
        for name in ("list_agents", "manage_agents"):
            await before_tool(name)
            events.append(name)
        return "تمام", []

    call.session.say.return_value.wait_for_playout.side_effect = play
    monkeypatch.setattr(call.assistant, "run_turn", run)
    await call.send("عايزة أتدرب")
    assert events[:4] == ["played", "list_agents", "played", "manage_agents"]
    assert call.session.say.call_count == 3
    first, second, final = call.session.say.call_args_list
    assert call.assistant.ARABIC.search(first.args[0])
    assert first.args[0] != second.args[0]
    assert final.args[0] == "تمام"
    call.refresh.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["interrupted", "failed"])
async def test_incomplete_playout_blocks_tool(call, monkeypatch, reason):
    handle = call.session.say.return_value
    handle.interrupted = reason == "interrupted"
    if reason == "failed":
        handle.exception.return_value = RuntimeError("TTS failed")
    effect = Mock()

    async def run(*args, before_tool, **kwargs):
        await before_tool("manage_agents")
        effect()
        return "Done", []

    monkeypatch.setattr(call.assistant, "run_turn", run)
    await call.send("Please make a training agent.")
    effect.assert_not_called()
    assert all(args.args[0] != "Done" for args in call.session.say.call_args_list)
    call.refresh.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("spoken", "interrupted", "allow_confirmation"),
    [
        ("Delete Omar? Say yes.", False, True),
        ("Delete Omar?", True, False),
        ("Delete Omar? Say yes.", True, False),
        ("Delete Omar?", False, False),
        ("", True, False),
    ],
)
async def test_voice_persists_only_played_words(
    call, monkeypatch, spoken, interrupted, allow_confirmation
):
    from backstage.agent.general import chat

    step = {"name": "manage_agents", "confirmation_required": str(uuid4())}

    async def events(messages, summary, ctx):
        ctx.steps.append(step)
        yield {"type": "text", "text": "Delete Omar? Say yes."}

    save = call.assistant.save_reply
    monkeypatch.setattr(chat, "save_reply", save)
    monkeypatch.setattr(chat, "load_turn", AsyncMock(return_value=([], "", None)))
    monkeypatch.setattr(chat, "stream_events", events)
    handle = call.session.say.return_value

    async def playout():
        save.assert_not_awaited()
        handle.interrupted = interrupted
        if spoken:
            handle.chat_items.append(
                call.assistant.llm.ChatMessage(
                    role="assistant", content=[spoken], interrupted=interrupted
                )
            )

    handle.wait_for_playout.side_effect = playout
    await call.send("Delete Omar")
    handle.wait_for_playout.assert_awaited_once()
    if spoken:
        save.assert_awaited_once_with(
            call.user, call.thread, "voice", spoken, [step] if allow_confirmation else []
        )
    else:
        save.assert_not_awaited()
