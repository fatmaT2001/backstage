"""Backstage assistant tools. The user comes only from the runner."""

from typing import Annotated
from uuid import UUID

import httpx
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError

from backstage.config import settings
from backstage.data.models import TrainingAgent
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository
from backstage.data.repositories.users import UserRepository
from backstage.data.session import SessionFactory
from backstage.schemas import AgentCard, Partner, PartnerChanges

agents = TrainingAgentRepository()
training_sessions = TrainingSessionRepository()
users = UserRepository()

LIMIT_REACHED = "Agent limit reached. The user can choose a partner to delete first."
NOT_FOUND = "Agent not found. Use an ID from list_agents."
# Said instead of a bare failure, so the model never reports a write that did not happen.
STORAGE_UNAVAILABLE = "Storage unavailable. Do not assume the operation succeeded."


def _owner(config: RunnableConfig) -> UUID:
    return UUID(str(config["configurable"]["user_id"]))


def _card(agent: TrainingAgent, status: str) -> dict:
    """The saved partner as the tool's answer: the model reads its ID, the app shows it."""
    return AgentCard.of(agent, status).model_dump(mode="json")


@tool(
    "list_agents",
    description=(
        "List the user's partners with their IDs. Use it to find a partner the user names.\n"
        "Returns each partner with its ID and details."
    ),
)
async def list_agents(config: RunnableConfig) -> dict:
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


@tool(
    "create_agent",
    description=(
        "Create a new partner once you know enough, with one to five training objectives. The app "
        "shows it in the partner panel, so write one short line inviting changes. A user can have "
        "five partners, each with five sessions of up to ten minutes. At the limit, ask which one "
        "to delete.\n"
        "Returns the saved partner with its ID, or why not."
    ),
)
async def create_agent(
    config: RunnableConfig,
    partner: Annotated[Partner, Field(description="The whole partner.")],
) -> dict:
    try:
        async with SessionFactory() as db:
            agent = await agents.create(db, _owner(config), partner.model_dump(mode="json"))
    except SQLAlchemyError:
        return {"error": STORAGE_UNAVAILABLE}
    if agent is None:
        return {"error": LIMIT_REACHED}
    return _card(agent, "created")


@tool(
    "update_agent",
    description=(
        "Change a saved partner when the user asks for any change: send only the fields that "
        "change. For objectives, send the whole new list. Write one short line after it.\n"
        "Returns the updated partner, or why not."
    ),
)
async def update_agent(
    config: RunnableConfig,
    agent_id: Annotated[UUID, Field(description="The partner's ID.")],
    changes: Annotated[PartnerChanges, Field(description="Only the fields that change.")],
) -> dict:
    values = changes.model_dump(mode="json", exclude_none=True)
    if not values:
        return {"error": "Send at least one field to change."}
    try:
        async with SessionFactory() as db:
            agent = await agents.update(db, agent_id, _owner(config), values)
    except SQLAlchemyError:
        return {"error": STORAGE_UNAVAILABLE}
    return _card(agent, "updated") if agent else {"error": NOT_FOUND}


@tool(
    "delete_agent",
    description=(
        "Delete a partner with all their sessions, reports and transcripts, for good. If two "
        "names match, ask which one first. Ask the user to confirm first, and call it only after "
        "they say yes.\n"
        "Returns the deleted partner, or why not."
    ),
)
async def delete_agent(
    config: RunnableConfig,
    agent_id: Annotated[UUID, Field(description="The partner's ID.")],
) -> dict:
    try:
        async with SessionFactory() as db:
            agent = await agents.delete(db, agent_id, _owner(config))
    except SQLAlchemyError:
        return {"error": STORAGE_UNAVAILABLE}
    return _card(agent, "deleted") if agent else {"error": NOT_FOUND}


@tool(
    "get_training_sessions",
    description=(
        "Get the user's recent sessions and reports, optionally for one agent_id. Use it for "
        "results and comparisons. A missing report or a null score means not assessed, not zero. "
        "Claim progress only on objectives scored in both sessions.\n"
        "Returns the sessions, newest first, each with its partner's name and report."
    ),
)
async def get_training_sessions(
    config: RunnableConfig,
    agent_id: Annotated[
        UUID | None, Field(description="Only this partner's sessions: an ID from list_agents.")
    ] = None,
    limit: Annotated[int, Field(ge=1, le=5, description="How many sessions to get.")] = 5,
    offset: Annotated[
        int, Field(ge=0, le=25, description="How many of the newest sessions to skip.")
    ] = 0,
) -> dict:
    async with SessionFactory() as db:
        rows = await training_sessions.list_for_user(db, _owner(config), agent_id, limit, offset)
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


@tool(
    "update_memory",
    description=(
        "Replace the long-term memory with the whole updated text. Save only lasting facts and "
        "preferences the user wants kept, and keep the unrelated ones. Never store a one-off "
        "situation, a transcript, a score or a guess. Send an empty string to clear it when "
        "asked.\n"
        "Returns whether it was saved."
    ),
)
async def update_memory(
    config: RunnableConfig,
    memory: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=2000),
        Field(description="The whole updated memory, up to 2000 characters."),
    ],
) -> dict:
    try:
        async with SessionFactory() as db:
            user = await users.update_memory(db, _owner(config), memory)
    except SQLAlchemyError:
        return {"error": STORAGE_UNAVAILABLE}
    return {"updated": True} if user else {"error": "User not found."}


@tool(
    "search_web",
    description=(
        "Search the web only for public facts that change the partner or the objectives: the "
        "specific organization (how it interviews, its values, news), numbers (market pay for the "
        "role, level and city), and local rules and norms (notice periods, how HR reports go). "
        "Never for general skills. Use generic terms, with no names of people or private details. "
        "Put results into the partner and the objectives, and tell the user one line at most. If "
        "search fails, say so briefly and carry on.\n"
        "Returns up to three results, each with its title, link and a snippet."
    ),
)
async def search_web(
    config: RunnableConfig,
    query: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=3, max_length=300),
        Field(description="A focused public query, 3 to 300 characters."),
    ],
) -> dict:
    if not settings.tavily_api_key:
        return {"error": "Web search unavailable. Continue without external sources."}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
                json={"query": query, "search_depth": "basic", "max_results": 3},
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


TOOLS = [
    list_agents,
    create_agent,
    update_agent,
    delete_agent,
    get_training_sessions,
    update_memory,
    search_web,
]
