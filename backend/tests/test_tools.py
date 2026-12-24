from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest

from backstage.agent.general import tools


UID, CID, AID = uuid4(), uuid4(), uuid4()
CONFIG = {"configurable": {"user_id": str(UID), "conversation_id": str(CID)}}
CREATE = dict(
    action="create",
    name="Omar",
    role="Interviewer",
    scenario="Hiring",
    persona="Curious",
    difficulty="hard",
    avatar="omar",
    language="English",
    training_objectives=[{"title": "Explain a trade off"}],
)
DELETE = {"action": "delete", "agent_id": str(AID)}


@pytest.fixture
def db(monkeypatch):
    session = AsyncMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    factory.begin.return_value.__aenter__.return_value = session
    monkeypatch.setattr(tools, "SessionFactory", factory)
    return session


def test_private_arguments_hidden():
    assert len(tools.TOOLS) == 5
    for tool in tools.TOOLS:
        assert not {"user_id", "config", "confirmed_delete_id", "conversation_id"}.intersection(
            tool.args
        )


@pytest.mark.asyncio
async def test_checks_context_and_ownership(db):
    assert "error" in await tools.list_agents.ainvoke({}, config={})
    db.scalar.assert_not_awaited()
    db.scalar.return_value = None
    assert "error" in await tools.manage_agents.ainvoke(CREATE, config=CONFIG)
    query = db.scalar.call_args.args[0]
    assert {UID, CID, "general"} <= set(query.compile().params.values())
    db.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_only_proposes_and_checks_the_limit(db):
    db.scalar.side_effect = [CID, 4]
    result = await tools.manage_agents.ainvoke(CREATE, config=CONFIG)
    assert result == {"plan": {field: CREATE[field] for field in (*tools.PLAN_FIELDS, "avatar")}}
    assert UID in db.scalar.call_args.args[0].compile().params.values()
    assert db.scalar.await_count == 2
    db.scalar.reset_mock()
    db.scalar.side_effect = [CID, 5]
    result = await tools.manage_agents.ainvoke(CREATE, config=CONFIG)
    assert result["error"] == tools.LIMIT_REACHED


@pytest.mark.asyncio
async def test_saving_a_plan_recovers_from_conflict_and_never_exceeds_limit(db):
    plan = {field: CREATE[field] for field in (*tools.PLAN_FIELDS, "avatar")}
    db.scalar.side_effect = [None, AID]
    assert await tools.save_agent(UID, plan) == {"created": str(AID), **plan}
    statement = db.scalar.call_args.args[0]
    assert "ON CONFLICT (user_id, slot) DO NOTHING" in str(statement)
    assert statement.compile().params["slot"] == 2
    assert statement.compile().params["user_id"] == UID
    db.scalar.reset_mock()
    db.scalar.side_effect = [None] * 5
    assert (await tools.save_agent(UID, plan))["error"] == tools.LIMIT_REACHED
    assert db.scalar.await_count == 5


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [0, 6])
async def test_bad_objective_count(db, count):
    payload = {**CREATE, "training_objectives": [{"title": str(i)} for i in range(count)]}
    assert "error" in await tools.manage_agents.ainvoke(payload, config=CONFIG)
    db.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_deletion_requires_runner_confirmation_for_exact_id(db):
    db.scalar.side_effect = [
        CID,
        SimpleNamespace(name="Omar"),
        CID,
        SimpleNamespace(name="Omar"),
        CID,
        "Omar",
    ]
    for wrong_id in ["", str(uuid4())]:
        config = {"configurable": {**CONFIG["configurable"], "confirmed_delete_id": wrong_id}}
        # Model-supplied confirmation must never count.
        result = await tools.manage_agents.ainvoke(
            {**DELETE, "confirmed_delete_id": str(AID)}, config=config
        )
        assert result == {"confirmation_required": str(AID), "name": "Omar"}
    config = {"configurable": {**CONFIG["configurable"], "confirmed_delete_id": str(AID)}}
    result = await tools.manage_agents.ainvoke(DELETE, config=config)
    assert result["deleted"] == str(AID)
    statement = db.scalar.call_args.args[0]
    assert statement.is_delete
    assert {UID, AID} <= set(statement.compile().params.values())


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


@pytest.mark.asyncio
async def test_list_and_memory(db):
    db.scalars.return_value = []
    assert await tools.list_agents.ainvoke({}, config=CONFIG) == {"agents": []}
    assert UID in db.scalars.call_args.args[0].compile().params.values()
    assert await tools.update_memory.ainvoke({"memory": "Arabic"}, config=CONFIG) == {
        "updated": True
    }
    statement = db.scalar.call_args.args[0]
    assert statement.is_update and {UID, "Arabic"} <= set(statement.compile().params.values())


@pytest.mark.asyncio
async def test_search_uses_tavily_only_when_configured(db, monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(tools.httpx, "AsyncClient", client)
    monkeypatch.setattr(tools.settings, "tavily_api_key", "")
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
