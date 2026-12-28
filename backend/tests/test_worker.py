"""Verify shared dispatch without opening a network connection."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider

from backstage.voice import VoiceJob


@pytest.mark.asyncio
async def test_session_starts_only_after_room_connection(monkeypatch):
    pytest.importorskip("livekit.agents")
    from backstage import worker

    job = VoiceJob(agent_type="general", user_id=uuid4(), conversation_id=uuid4())
    room = SimpleNamespace()
    participant = object()

    async def connect():
        room.local_participant = participant

    async def start(**kwargs):
        assert kwargs["room"].local_participant is participant

    ctx = SimpleNamespace(
        job=SimpleNamespace(metadata=job.model_dump_json()), room=room, connect=connect
    )
    session = SimpleNamespace(start=AsyncMock(side_effect=start))
    monkeypatch.setitem(
        worker.SESSION_BUILDERS, "general", AsyncMock(return_value=(session, object()))
    )
    monkeypatch.setattr(worker.krisp, "voice_isolation", lambda: None)
    await worker.dispatch(ctx)
    session.start.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["general", "role_playing"])
async def test_dispatch_routes_one_session_and_refreshes_browser(kind, monkeypatch):
    pytest.importorskip("livekit.agents")
    from backstage import worker

    job = VoiceJob(agent_type=kind, user_id=uuid4(), conversation_id=uuid4())
    ctx = SimpleNamespace(
        job=SimpleNamespace(metadata=job.model_dump_json()),
        room=SimpleNamespace(local_participant=AsyncMock()),
        connect=AsyncMock(),
    )
    session, agent = AsyncMock(), AsyncMock()
    builder = AsyncMock(return_value=(session, agent))
    monkeypatch.setitem(worker.SESSION_BUILDERS, kind, builder)
    monkeypatch.setattr(worker.krisp, "voice_isolation", lambda: None)
    tracer = TracerProvider().get_tracer("test")
    with tracer.start_as_current_span("job_entrypoint") as span:
        await worker.dispatch(ctx)
    assert span.name == {"general": "general call", "role_playing": "role playing"}[kind]
    builder.assert_called_once()
    assert builder.call_args.args[:2] == (ctx, job)
    await builder.call_args.args[2]()
    ctx.room.local_participant.publish_data.assert_awaited_once_with(
        b"changed", topic="backstage.refresh"
    )
    assert session.start.await_args.kwargs["agent"] is agent
    assert (
        session.start.await_args.kwargs["room_options"].participant_identity
        == f"user-{job.user_id}"
    )
    ctx.connect.assert_awaited_once()
    text_input = session.start.await_args.kwargs["room_options"].text_input
    if kind == "role_playing":
        assert text_input is False
    else:
        event = SimpleNamespace(text="hello", participant=SimpleNamespace(identity="someone-else"))
        await text_input.text_input_cb(session, event)
        agent.handle_text.assert_not_awaited()
        event.participant.identity = f"user-{job.user_id}"
        await text_input.text_input_cb(session, event)
        agent.handle_text.assert_awaited_once_with("hello")


@pytest.mark.asyncio
async def test_missing_pipeline_cannot_fall_back_to_general(monkeypatch):
    pytest.importorskip("livekit.agents")
    from backstage import worker

    job = VoiceJob(agent_type="role_playing", user_id=uuid4(), conversation_id=uuid4())
    monkeypatch.delitem(worker.SESSION_BUILDERS, "role_playing", raising=False)
    ctx = SimpleNamespace(job=SimpleNamespace(metadata=job.model_dump_json()))
    with pytest.raises(ValueError, match="Voice flow unavailable"):
        await worker.dispatch(ctx)
