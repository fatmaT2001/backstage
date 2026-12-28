"""The user's training agents. Only the General Assistant creates or changes one."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, status

from backstage.api.common import (
    CurrentUser,
    DatabaseSession,
    ResponseModel,
    error_responses,
    not_found,
)
from backstage.data.models import Avatar, Difficulty, SessionStatus
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository

router = APIRouter(tags=["agents"])
training_agent_repository = TrainingAgentRepository()
training_session_repository = TrainingSessionRepository()


class TrainingObjective(ResponseModel):
    title: str


class AgentResponse(ResponseModel):
    id: UUID
    name: str
    role: str
    persona: str
    scenario: str
    difficulty: Difficulty
    avatar: Avatar | None
    training_objectives: list[TrainingObjective]
    language: str
    created_at: datetime
    updated_at: datetime


class AgentSummary(ResponseModel):
    id: UUID
    name: str
    role: str
    scenario: str
    difficulty: Difficulty
    avatar: Avatar | None
    session_count: int
    # None until a session gets a score.
    best_score: int | None


class AgentList(ResponseModel):
    items: list[AgentSummary]


class SessionSummary(ResponseModel):
    id: UUID
    title: str
    status: SessionStatus
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    has_report: bool
    # None without a report, or when it scored no objective.
    overall_score: int | None


class AgentDetails(AgentResponse):
    # Newest first.
    sessions: list[SessionSummary]


@router.get("/api/agents", responses=error_responses(401))
async def list_agents(user_id: CurrentUser, session: DatabaseSession) -> AgentList:
    """The user's training agents, oldest first, each with its session count and best score."""
    agents = await training_agent_repository.list_with_progress(session, user_id)
    return AgentList.model_validate({"items": agents})


@router.get("/api/agents/{agent_id}", responses=error_responses(401, 404, 422))
async def get_agent(agent_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> AgentDetails:
    """The agent with its sessions. Each session's report comes with the session itself."""
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    sessions = await training_session_repository.list_summaries(session, agent)
    return AgentDetails(
        **AgentResponse.model_validate(agent).model_dump(),
        sessions=[SessionSummary.model_validate(row) for row in sessions],
    )


@router.delete(
    "/api/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404, 422),
)
async def delete_agent(agent_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> None:
    """Deletes the agent with its sessions, reports and transcripts. The page confirms first."""
    deleted = await training_agent_repository.delete(session, agent_id, user_id)
    if not deleted:
        raise not_found("Agent")
