import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import ToolMessage, messages_to_dict
from livekit import api

from backstage import main
from backstage.api import common, conversations, sessions
from backstage.config import settings
from backstage.data.session import get_db_session

USER_ID = uuid4()


async def no_database():
    yield None


@pytest.fixture
def client():
    main.app.dependency_overrides[common.get_current_user] = lambda: USER_ID
    main.app.dependency_overrides[get_db_session] = no_database
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_health_needs_no_sign_in():
    response = TestClient(main.app).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_paths_get_the_error_shape(client):
    response = client.get("/api/nothing-here")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_invalid_input_gets_the_error_shape(client):
    response = client.post(f"/api/conversations/{uuid4()}/messages", json={"content": ""})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["message"].startswith("content:")


@pytest.mark.parametrize("path", ["messages", "voice"])
def test_chat_and_voice_check_the_conversation_then_say_not_ready(client, monkeypatch, path):
    for key in ("openrouter_api_key", "groq_api_key", "livekit_url"):
        monkeypatch.setattr(settings, key, "")
    monkeypatch.setattr(
        conversations.conversation_repository,
        "get_general",
        AsyncMock(return_value=SimpleNamespace()),
    )
    response = client.post(f"/api/conversations/{uuid4()}/{path}", json={"content": "Hello"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AGENT_NOT_READY"


@pytest.mark.parametrize("path", ["messages", "voice"])
def test_chat_and_voice_refuse_conversations_that_are_not_the_users(client, monkeypatch, path):
    monkeypatch.setattr(
        conversations.conversation_repository, "get_general", AsyncMock(return_value=None)
    )
    response = client.post(f"/api/conversations/{uuid4()}/{path}", json={"content": "Hello"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def voice_ready(monkeypatch):
    monkeypatch.setattr(settings, "livekit_url", "wss://example.test")
    monkeypatch.setattr(settings, "livekit_api_key", "test-key")
    monkeypatch.setattr(settings, "livekit_api_secret", "local-only-test-secret-for-livekit-1234")


def test_a_sixth_session_is_refused(client, monkeypatch):
    voice_ready(monkeypatch)
    monkeypatch.setattr(
        sessions.training_agent_repository, "get_owned", AsyncMock(return_value=SimpleNamespace())
    )
    monkeypatch.setattr(sessions.training_session_repository, "start", AsyncMock(return_value=None))
    response = client.post(f"/api/agents/{uuid4()}/sessions")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SESSION_LIMIT_REACHED"


def test_a_session_does_not_start_without_voice(client, monkeypatch):
    monkeypatch.setattr(settings, "livekit_url", "")
    monkeypatch.setattr(
        sessions.training_agent_repository, "get_owned", AsyncMock(return_value=SimpleNamespace())
    )
    start = AsyncMock()
    monkeypatch.setattr(sessions.training_session_repository, "start", start)
    response = client.post(f"/api/agents/{uuid4()}/sessions")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "AGENT_NOT_READY"
    start.assert_not_awaited()


def test_a_new_session_comes_with_its_role_playing_call(client, monkeypatch):
    voice_ready(monkeypatch)
    conversation_id = uuid4()
    started = SimpleNamespace(
        id=uuid4(),
        agent_id=uuid4(),
        conversation_id=conversation_id,
        title="Session 01",
        status="active",
        started_at=datetime.now(UTC),
        ended_at=None,
        duration_seconds=None,
        has_report=False,
        overall_score=None,
        report=None,
    )
    monkeypatch.setattr(
        sessions.training_agent_repository, "get_owned", AsyncMock(return_value=SimpleNamespace())
    )
    monkeypatch.setattr(
        sessions.training_session_repository, "start", AsyncMock(return_value=started)
    )
    response = client.post(f"/api/agents/{uuid4()}/sessions")
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Session 01"
    assert body["voice"]["url"] == "wss://example.test"
    claims = api.TokenVerifier("test-key", "local-only-test-secret-for-livekit-1234").verify(
        body["voice"]["token"]
    )
    assert not claims.video.can_publish_data
    (dispatch,) = claims.room_config.agents
    assert json.loads(dispatch.metadata) == {
        "agent_type": "role_playing",
        "user_id": str(USER_ID),
        "conversation_id": str(conversation_id),
    }


def test_a_reply_shows_the_cards_its_tools_answered_with():
    card = {
        "agent_id": str(uuid4()),
        "status": "created",
        "name": "Tarek",
        "role": "Your manager",
        "persona": "Calm and brief.",
        "scenario": "You ask Tarek for a raise.",
        "difficulty": "medium",
        "avatar": "tarek",
        "language": "English",
        "training_objectives": [{"title": "Say your number early"}],
    }
    steps = messages_to_dict(
        [
            ToolMessage(json.dumps({"agents": []}), tool_call_id="1", name="list_agents"),
            ToolMessage(json.dumps(card), tool_call_id="2", name="create_agent"),
        ]
    )
    reply = SimpleNamespace(
        id=uuid4(),
        conversation_id=uuid4(),
        role="assistant",
        content="Here's Tarek.",
        modality="text",
        created_at=datetime.now(UTC),
        tool_calls=[{"name": "list_agents"}, *steps],
    )
    question = SimpleNamespace(**{**vars(reply), "role": "user", "tool_calls": []})

    shown = conversations.MessageResponse.model_validate(reply).model_dump(mode="json")

    assert "tool_calls" not in shown
    assert shown["cards"] == [card]
    assert conversations.MessageResponse.model_validate(question).cards == []
