"""The Role-playing Agent's call and the Evaluation Agent's report, without a network or database."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import update
from sqlalchemy.dialects import postgresql

from backstage.agent.evaluation import report
from backstage.agent.role_playing import prompt, voices
from backstage.data.models import ConversationType, MessageRole, SessionStatus, TrainingSession
from backstage.data.repositories.training_sessions import closed_status
from backstage.voice import VoiceJob

OBJECTIVES = [{"title": "State the request early"}, {"title": "Repeat it when brushed off"}]


def make_partner(avatar=None, **fields):
    return SimpleNamespace(
        id=uuid4(),
        name="Salma",
        role="Your manager",
        persona="busy, brief",
        scenario="you ask your manager to reduce your workload",
        difficulty="medium",
        training_objectives=OBJECTIVES,
        language="English",
        avatar=avatar,
        **fields,
    )


def test_report_keeps_the_objectives_and_averages_only_what_was_assessed():
    evaluation = report.Evaluation(
        training_objectives=[
            report.Assessment(
                title="anything",
                what_worked="Clear ask.",
                what_to_improve="Pause after it.",
                you_said="So, um, the workload.",
                try_instead=None,
                score=130,
            ),
        ],
        summary="You asked early.",
        recommendations=["One", "Two", "Three", "Four"],
    )

    result = report.to_report(OBJECTIVES, evaluation)

    assert result == {
        "summary": "You asked early.",
        "training_objectives": [
            {
                "title": "State the request early",
                "score": 100,
                "what_worked": "Clear ask.",
                "what_to_improve": "Pause after it.",
                "you_said": None,
                "try_instead": None,
            },
            {
                "title": "Repeat it when brushed off",
                "score": None,
                "what_worked": None,
                "what_to_improve": None,
                "you_said": None,
                "try_instead": None,
            },
        ],
        "recommendations": ["One", "Two", "Three"],
        "overall_score": 100,
    }


def test_overall_score_is_none_when_nothing_was_assessed():
    assert report.overall_score([None, None]) is None
    assert report.overall_score([80, None, 65]) == 72


def test_prompt_gives_the_partner_and_the_objectives():
    built = prompt.build_prompt(make_partner())
    assert built.startswith("## Identity\n\nYou are Salma,")
    assert "Your relationship to the user: Your manager." in built
    assert "State the request early; Repeat it when brushed off" in built
    assert "Speak naturally and consistently in ENGLISH" in built
    assert prompt.DIFFICULTY["medium"] in built


def test_a_partner_has_the_voice_of_its_look():
    assert voices.pick_voice(make_partner(avatar="nour")) == "Leda"
    assert voices.pick_voice(make_partner(avatar="omar")) == "Algenib"


def test_an_older_partner_gets_the_look_the_app_shows_for_its_name():
    # The app sums the character codes of "Salma" (494) and picks looks[494 % 8].
    assert voices.look_of(make_partner()) == voices.Avatar.OMAR


def test_closing_checks_the_sessions_own_transcript():
    sql = str(
        update(TrainingSession).values(status=closed_status()).compile(dialect=postgresql.dialect())
    )
    assert "messages.conversation_id = training_sessions.conversation_id" in sql
    assert "FROM messages, training_sessions" not in sql


class FakeSession:
    def __init__(self, **kwargs):
        self.handlers = {}
        self.generate_reply = MagicMock()
        self.shutdown = MagicMock()

    def on(self, name):
        def register(handler):
            self.handlers[name] = handler
            return handler

        return register


@pytest.fixture
def call(monkeypatch):
    pytest.importorskip("livekit.agents", reason="requires the agent extra")
    from backstage.agent.role_playing import assistant

    db = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = db
    monkeypatch.setattr(assistant, "SessionFactory", factory)
    monkeypatch.setattr(assistant, "AgentSession", FakeSession)
    monkeypatch.setattr(assistant, "inference", SimpleNamespace(RealtimeModel=dict))
    monkeypatch.setattr(assistant, "pick_voice", MagicMock(return_value="Kore"))
    monkeypatch.setattr(assistant, "write_report", AsyncMock(return_value={"summary": "Done"}))
    training_session = SimpleNamespace(
        id=uuid4(), agent_id=uuid4(), status=SessionStatus.ACTIVE, started_at=datetime.now(UTC)
    )
    sessions = assistant.training_session_repository
    monkeypatch.setattr(sessions, "get_for_conversation", AsyncMock(return_value=training_session))
    monkeypatch.setattr(sessions, "end", AsyncMock())
    monkeypatch.setattr(sessions, "save_report", AsyncMock())
    monkeypatch.setattr(
        assistant.training_agent_repository, "get_owned", AsyncMock(return_value=make_partner())
    )
    monkeypatch.setattr(assistant.message_repository, "create", AsyncMock())
    monkeypatch.setattr(assistant.message_repository, "list_after", AsyncMock(return_value=[]))
    return assistant, training_session


async def start(assistant):
    job = VoiceJob(agent_type="role_playing", user_id=uuid4(), conversation_id=uuid4())
    callbacks = []
    ctx = SimpleNamespace(add_shutdown_callback=callbacks.append)
    session, agent = await assistant.build_session(ctx, job, AsyncMock())
    return job, session, agent, callbacks[0]


def line(role, text):
    return SimpleNamespace(item=SimpleNamespace(type="message", role=role, text_content=text))


@pytest.mark.asyncio
async def test_each_line_is_saved_and_a_call_where_the_user_spoke_gets_a_report(call):
    assistant, training_session = call
    _, session, _, finish = await start(assistant)
    assistant.message_repository.list_after.return_value = [
        SimpleNamespace(role=MessageRole.ASSISTANT, content="Yes?"),
        SimpleNamespace(role=MessageRole.USER, content="I need less work."),
    ]

    session.handlers["conversation_item_added"](line("user", "I need less work."))
    await finish("user left")

    create = assistant.message_repository.create
    assert create.await_args.args[3:6] == (MessageRole.USER, "voice", "I need less work.")
    assert create.await_args.kwargs == {"conversation_type": ConversationType.ROLE_PLAYING}
    assistant.training_session_repository.end.assert_awaited_once()
    assistant.write_report.assert_awaited_once()
    saved = assistant.training_session_repository.save_report.await_args.args
    assert saved[1:] == (training_session.id, {"summary": "Done"})


@pytest.mark.asyncio
async def test_a_call_where_the_user_said_nothing_gets_no_report(call):
    assistant, _ = call
    _, _, _, finish = await start(assistant)
    assistant.message_repository.list_after.return_value = [
        SimpleNamespace(role=MessageRole.ASSISTANT, content="Hello?"),
    ]

    await finish("user left")

    assistant.training_session_repository.end.assert_awaited_once()
    assistant.write_report.assert_not_awaited()
    assistant.training_session_repository.save_report.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_closed_session_gets_no_call(call):
    assistant, training_session = call
    training_session.status = SessionStatus.COMPLETED
    with pytest.raises(LookupError):
        await start(assistant)


@pytest.mark.asyncio
async def test_the_partner_wraps_up_then_the_call_closes_at_the_limit(call, monkeypatch):
    assistant, training_session = call
    training_session.started_at = datetime.now(UTC) - timedelta(minutes=11)
    _, _, agent, _ = await start(assistant)
    fake = FakeSession()
    monkeypatch.setattr(assistant.RolePlayingAgent, "session", property(lambda self: fake))

    await agent.keep_time()

    fake.generate_reply.assert_called_once_with(instructions=assistant.WRAP_UP)
    fake.shutdown.assert_called_once()


@pytest.mark.asyncio
async def test_the_partner_is_told_the_time_left_without_being_asked_to_speak(call, monkeypatch):
    assistant, _ = call
    now = datetime.now(UTC)

    async def sleep(seconds):
        nonlocal now
        now += timedelta(seconds=seconds)

    monkeypatch.setattr(assistant, "asyncio", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr(assistant, "seconds_until", lambda moment: (moment - now).total_seconds())
    fake = FakeSession()
    fake.wait_for_idle = AsyncMock()
    monkeypatch.setattr(assistant.RolePlayingAgent, "session", property(lambda self: fake))
    agent = assistant.RolePlayingAgent("Be Salma.", now + timedelta(minutes=10))

    await agent.tell_time_left()

    notes = [item for item in agent.chat_ctx.items if item.type == "message"]
    assert [(note.role, note.text_content) for note in notes] == [
        ("system", assistant.TIME_NOTE.format(minutes=7)),
        ("system", assistant.TIME_NOTE.format(minutes=4)),
    ]
    assert fake.wait_for_idle.await_count == 2
    fake.generate_reply.assert_not_called()
