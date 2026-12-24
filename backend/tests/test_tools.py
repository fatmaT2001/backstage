from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from backstage.agent.general import tools

UID, AID = uuid4(), uuid4()
CONFIG = {"configurable": {"user_id": str(UID)}}
PARTNER = {
    "name": "Omar",
    "role": "Interviewer",
    "scenario": "Hiring",
    "persona": "Curious",
    "difficulty": "hard",
    "avatar": "omar",
    "language": "English",
    "training_objectives": [{"title": "Explain a trade off"}],
}


def saved(**changes) -> SimpleNamespace:
    """The partner as the database returns it."""
    return SimpleNamespace(id=AID, **{**PARTNER, **changes})


def card(status: str, **changes) -> dict:
    return {"agent_id": str(AID), "status": status, **PARTNER, **changes}


@pytest.fixture
def db(monkeypatch):
    session = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    factory.begin.return_value.__aenter__.return_value = session
    monkeypatch.setattr(tools, "SessionFactory", factory)
    return session


def test_private_arguments_hidden():
    assert len(tools.TOOLS) == 7
    for tool in tools.TOOLS:
        assert not {"user_id", "config"}.intersection(tool.args)


@pytest.mark.asyncio
async def test_create_saves_in_the_first_free_slot_and_answers_with_the_card(db):
    db.scalar.side_effect = [None, saved()]
    assert await tools.create_agent.ainvoke({"partner": PARTNER}, config=CONFIG) == card("created")
    statement = db.scalar.call_args.args[0]
    assert "ON CONFLICT (user_id, slot) DO NOTHING" in str(statement)
    assert statement.compile().params["slot"] == 2
    assert statement.compile().params["user_id"] == UID
    db.commit.assert_awaited_once()
    db.scalar.reset_mock()
    db.scalar.side_effect = [None] * 5
    result = await tools.create_agent.ainvoke({"partner": PARTNER}, config=CONFIG)
    assert result == {"error": tools.LIMIT_REACHED}
    assert db.scalar.await_count == 5


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [0, 6])
async def test_bad_objective_count(db, count):
    objectives = [{"title": str(i)} for i in range(count)]
    with pytest.raises(ValidationError):
        partner = {**PARTNER, "training_objectives": objectives}
        await tools.create_agent.ainvoke({"partner": partner}, config=CONFIG)
    with pytest.raises(ValidationError):
        changes = {"training_objectives": objectives}
        await tools.update_agent.ainvoke({"agent_id": str(AID), "changes": changes}, config=CONFIG)
    db.scalar.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_changes_only_the_given_fields_of_the_users_partner(db):
    db.scalar.return_value = saved(difficulty="medium")
    payload = {"agent_id": str(AID), "changes": {"difficulty": "medium"}}
    assert await tools.update_agent.ainvoke(payload, config=CONFIG) == card(
        "updated", difficulty="medium"
    )
    params = db.scalar.call_args.args[0].compile().params
    assert params["difficulty"] == "medium"
    assert "name" not in params
    assert {UID, AID} <= set(params.values())
    db.commit.assert_awaited_once()
    db.scalar.return_value = None
    assert await tools.update_agent.ainvoke(payload, config=CONFIG) == {"error": tools.NOT_FOUND}
    nothing = {"agent_id": str(AID), "changes": {}}
    assert "error" in await tools.update_agent.ainvoke(nothing, config=CONFIG)


@pytest.mark.asyncio
async def test_delete_removes_only_the_users_partner(db):
    omar = saved()
    db.scalar.return_value = omar
    payload = {"agent_id": str(AID)}
    assert await tools.delete_agent.ainvoke(payload, config=CONFIG) == card("deleted")
    db.delete.assert_awaited_once_with(omar)
    db.commit.assert_awaited_once()
    assert {UID, AID} <= set(db.scalar.call_args.args[0].compile().params.values())
    db.scalar.return_value = None
    assert await tools.delete_agent.ainvoke(payload, config=CONFIG) == {"error": tools.NOT_FOUND}


@pytest.mark.asyncio
async def test_sessions_are_scoped_and_reports_preserved(db):
    report = {"overall_score": 75}
    attempt = SimpleNamespace(
        id=uuid4(),
        agent_id=AID,
        status="completed",
        started_at=datetime.now(UTC),
        duration_seconds=150,
        report=report,
        title="Interview",
    )
    db.execute.return_value = [(attempt, "Omar")]
    result = await tools.get_training_sessions.ainvoke({"agent_id": str(AID)}, config=CONFIG)
    assert result["sessions"][0]["report"] == report
    assert {UID, AID} <= set(db.execute.call_args.args[0].compile().params.values())
    for wrong in ({"limit": 6}, {"offset": 26}):
        with pytest.raises(ValidationError):
            await tools.get_training_sessions.ainvoke(wrong, config=CONFIG)


@pytest.mark.asyncio
async def test_list_and_memory(db):
    db.scalars.return_value = []
    assert await tools.list_agents.ainvoke({}, config=CONFIG) == {"agents": []}
    assert UID in db.scalars.call_args.args[0].compile().params.values()
    user = SimpleNamespace(long_term_memory="")
    db.get.return_value = user
    assert await tools.update_memory.ainvoke({"memory": " Arabic "}, config=CONFIG) == {
        "updated": True
    }
    assert db.get.call_args.args[1] == UID
    assert user.long_term_memory == "Arabic"
    db.commit.assert_awaited_once()
    with pytest.raises(ValidationError):
        await tools.update_memory.ainvoke({"memory": "x" * 2001}, config=CONFIG)


@pytest.mark.asyncio
async def test_search_uses_tavily_only_when_configured(db, monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(tools.httpx, "AsyncClient", client)
    monkeypatch.setattr(tools.settings, "tavily_api_key", "")
    with pytest.raises(ValidationError):
        await tools.search_web.ainvoke({"query": " ab "}, config=CONFIG)
    payload = {"query": "technical interview"}
    assert "error" in await tools.search_web.ainvoke(payload, config=CONFIG)
    client.assert_not_called()
    monkeypatch.setattr(tools.settings, "tavily_api_key", "mock")
    post = client.return_value.__aenter__.return_value.post
    post.return_value = httpx.Response(
        200,
        request=httpx.Request("POST", "https://example.org"),
        json={
            "results": [{"title": "Interview", "url": "https://example.org", "content": "x" * 1000}]
        },
    )
    result = await tools.search_web.ainvoke(payload, config=CONFIG)
    assert result["results"][0]["snippet"] == "x" * 600
    assert post.call_args.kwargs["json"]["query"] == payload["query"]
