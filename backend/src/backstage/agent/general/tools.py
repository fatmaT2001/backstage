"""Backstage assistant tools. Identity and deletion consent come only from the runner."""

from functools import wraps
from typing import Annotated, Literal
from uuid import UUID

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from backstage.config import settings
from backstage.data.models import (
    Conversation,
    ConversationType,
    TrainingAgent,
    TrainingSession,
    User,
)
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.session import SessionFactory

agents = TrainingAgentRepository()

PLAN_FIELDS = (
    "name",
    "role",
    "persona",
    "scenario",
    "difficulty",
    "language",
    "training_objectives",
)
LIMIT_REACHED = "Agent limit reached. The user can choose a partner to delete first."
AVATAR = (
    "The partner's look. Pick the one that fits their name, gender and age: mona (woman, bun and "
    "glasses), layla (woman in a headscarf), nour (young woman, long hair), huda (older woman, "
    "grey hair), tarek (man, beard, blazer), yousef (young man, curly hair), omar (older man, grey "
    "hair), adam (man in his 30s, stubble)."
)


class Objective(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


def _scoped(fn):
    """Reject missing/foreign/role-play threads even for calls outside the normal agent loop."""

    @wraps(fn)
    async def check(*args, config: RunnableConfig, **kwargs):
        context = config.get("configurable", {})
        try:
            uid = UUID(str(context.get("user_id")))
            cid = UUID(str(context.get("conversation_id")))
        except ValueError:
            return {"error": "Invalid conversation context."}
        try:
            async with SessionFactory() as db:
                owned = await db.scalar(
                    select(Conversation.id).where(
                        Conversation.id == cid,
                        Conversation.user_id == uid,
                        Conversation.type == ConversationType.GENERAL,
                    )
                )
                if not owned:
                    return {"error": "Conversation not found."}
            return await fn(*args, config=config, **kwargs)
        except SQLAlchemyError:
            return {"error": "Storage unavailable. Do not assume the operation succeeded."}

    return check


def _owner(config: RunnableConfig) -> UUID:
    return UUID(str(config["configurable"]["user_id"]))


@tool
@_scoped
async def list_agents(config: RunnableConfig) -> dict:
    """List the user's partners with their IDs. Use it to find a partner the user names."""
    async with SessionFactory() as db:
        rows = await agents.list_for_user(db, _owner(config))
    return {
        "agents": [
            {
                "id": str(a.id),
                "name": a.name,
                "role": a.role,
                "scenario": a.scenario,
                "persona": a.persona,
                "language": a.language,
                "difficulty": a.difficulty,
                "training_objectives": a.training_objectives,
            }
            for a in rows
        ]
    }


@tool
@_scoped
async def manage_agents(
    config: RunnableConfig,
    action: Literal["create", "delete"],
    agent_id: str | None = None,
    name: str = "",
    role: str = "",
    persona: str = "",
    scenario: str = "",
    difficulty: Literal["easy", "medium", "hard"] | None = None,
    language: str = "",
    training_objectives: list[Objective] | None = None,
    avatar: Annotated[
        Literal["mona", "layla", "nour", "huda", "tarek", "yousef", "omar", "adam"] | None, AVATAR
    ] = None,
) -> dict:
    """Propose a new partner, or ask to delete one.

    create: once you know enough, send all eight fields and one to five training objectives. It
    saves nothing: the app shows the partner as a card with a Create button and saves it when the
    user agrees. Write one short line inviting changes. For a change, call it again with the whole
    new version. Saved partners cannot be edited, so offer a new one. A user can have five
    partners, each with five sessions of up to ten minutes. At the limit, ask which one to delete.

    delete: send only the action and an agent_id from list_agents. If two names match, ask which
    one first. It only asks the user to confirm, so write nothing else.
    """
    uid = _owner(config)
    if action == "delete":
        try:
            target = UUID(agent_id or "")
        except ValueError:
            return {"error": "Use a valid agent ID from list_agents."}
        async with SessionFactory.begin() as db:
            if config["configurable"].get("confirmed_delete_id") != str(target):
                agent = await agents.get_owned(db, target, uid)
                if not agent:
                    return {"error": "Agent not found."}
                return {"confirmation_required": str(target), "name": agent.name}
            deleted = await db.scalar(
                delete(TrainingAgent)
                .where(TrainingAgent.user_id == uid, TrainingAgent.id == target)
                .returning(TrainingAgent.name)
            )
            return (
                {"deleted": str(target), "name": deleted}
                if deleted
                else {"error": "Agent not found."}
            )

    details = {
        "name": name.strip(),
        "role": role.strip(),
        "persona": persona.strip(),
        "scenario": scenario.strip(),
        "language": language.strip(),
    }
    if (
        agent_id
        or not difficulty
        or not avatar
        or not all(details.values())
        or any(len(v) > 2000 for v in details.values())
    ):
        return {
            "error": "Supply name, role, persona, scenario, language, difficulty and avatar "
            "without an ID."
        }
    objectives = [item.model_dump() for item in training_objectives or []]
    if not 1 <= len(objectives) <= 5 or len({o["title"].casefold() for o in objectives}) != len(
        objectives
    ):
        return {"error": "Supply 1–5 distinct training objectives."}
    async with SessionFactory() as db:
        saved = await db.scalar(
            select(func.count()).select_from(TrainingAgent).where(TrainingAgent.user_id == uid)
        )
    if saved >= 5:
        return {"error": LIMIT_REACHED}
    return {
        "plan": {
            **details,
            "difficulty": difficulty,
            "avatar": avatar,
            "training_objectives": objectives,
        }
    }


async def save_agent(user_id: UUID, plan: dict) -> dict:
    """Saves a partner the user agreed to, in their first free slot. Called by the app, never by
    the model."""
    values = {field: plan[field] for field in PLAN_FIELDS}
    values["avatar"] = plan.get("avatar")
    try:
        async with SessionFactory.begin() as db:
            # Each successful insert reserves the slot atomically, even across simultaneous turns.
            statement = (
                insert(TrainingAgent)
                .values(user_id=user_id, **values)
                .on_conflict_do_nothing(index_elements=["user_id", "slot"])
                .returning(TrainingAgent.id)
            )
            for slot in range(1, 6):
                created = await db.scalar(statement.values(slot=slot))
                if created:
                    return {"created": str(created), **values}
    except SQLAlchemyError:
        return {"error": "Storage unavailable. The partner was not saved."}
    return {"error": LIMIT_REACHED}


@tool
@_scoped
async def get_training_sessions(
    config: RunnableConfig, agent_id: str | None = None, limit: int = 5, offset: int = 0
) -> dict:
    """Get the user's recent sessions and reports, optionally for one agent_id. Use it for results
    and comparisons. A missing report or a null score means not assessed, not zero. Claim progress
    only on objectives scored in both sessions.
    """
    if not 1 <= limit <= 5 or not 0 <= offset <= 25:
        return {"error": "Use a limit of 1–5 and an offset of 0–25."}
    query = (
        select(TrainingSession, TrainingAgent.name)
        .join(TrainingAgent, TrainingAgent.id == TrainingSession.agent_id)
        .where(TrainingAgent.user_id == _owner(config))
    )
    if agent_id is not None:
        try:
            query = query.where(TrainingAgent.id == UUID(agent_id))
        except ValueError:
            return {"error": "Use a valid agent ID from list_agents."}
    async with SessionFactory() as db:
        rows = await db.execute(
            query.order_by(TrainingSession.started_at.desc(), TrainingSession.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return {
            "sessions": [
                {
                    "id": str(s.id),
                    "title": s.title,
                    "agent_id": str(s.agent_id),
                    "agent_name": name,
                    "started_at": s.started_at.isoformat(),
                    "duration_seconds": s.duration_seconds,
                    "status": s.status,
                    "report": s.report,
                }
                for s, name in rows
            ]
        }


@tool
@_scoped
async def update_memory(config: RunnableConfig, memory: str) -> dict:
    """Replace the long-term memory with the whole updated text. Save only lasting facts and
    preferences the user wants kept, and keep the unrelated ones. Never store a one-off situation,
    a transcript, a score or a guess. Send an empty string to clear it when asked.
    """
    if len(memory) > 2000:
        return {"error": "Keep memory within 2000 characters."}
    async with SessionFactory.begin() as db:
        updated = await db.scalar(
            update(User)
            .where(User.id == _owner(config))
            .values(long_term_memory=memory.strip())
            .returning(User.id)
        )
    return {"updated": True} if updated else {"error": "User not found."}


@tool
@_scoped
async def search_web(config: RunnableConfig, query: str) -> dict:
    """Search the web only for public facts that change the partner or the objectives: the
    specific organization (how it interviews, its values, news), numbers (market pay for the role,
    level and city), and local rules and norms (notice periods, how HR reports go). Never for
    general skills. Use generic terms, with no names of people or private details. Put results
    into the partner and the objectives, and tell the user one line at most. If search fails, say
    so briefly and carry on.
    """
    if not 3 <= len(query.strip()) <= 300:
        return {"error": "Use a focused public query of 3–300 characters."}
    if not settings.tavily_api_key:
        return {"error": "Web search unavailable. Continue without external sources."}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
                json={"query": query.strip(), "search_depth": "basic", "max_results": 3},
            )
            response.raise_for_status()
            results = response.json()["results"]
            return {
                "results": [
                    {
                        "title": str(r["title"])[:150],
                        "url": str(r["url"])[:500],
                        "snippet": str(r["content"])[:600],
                    }
                    for r in results[:3]
                ]
            }
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"error": "Web search failed. Continue without external sources."}


TOOLS = [list_agents, manage_agents, get_training_sessions, update_memory, search_web]
