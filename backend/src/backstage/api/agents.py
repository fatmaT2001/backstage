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
from backstage.data.models import Avatar, Difficulty
from backstage.data.repositories.training_agents import TrainingAgentRepository

router = APIRouter(tags=["agents"])
training_agent_repository = TrainingAgentRepository()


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


class AgentList(ResponseModel):
    items: list[AgentResponse]


@router.get("/api/agents", responses=error_responses(401))
async def list_agents(user_id: CurrentUser, session: DatabaseSession) -> AgentList:
    """The user's training agents, oldest first."""
    agents = await training_agent_repository.list_for_user(session, user_id)
    return AgentList.model_validate({"items": agents})


@router.get("/api/agents/{agent_id}", responses=error_responses(401, 404, 422))
async def get_agent(
    agent_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> AgentResponse:
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    return AgentResponse.model_validate(agent)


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
