"""Training sessions: an agent's sessions, starting one with its call, and each session's report."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel

from backstage.api.common import (
    CurrentUser,
    DatabaseSession,
    ResponseModel,
    error_responses,
    not_found,
)
from backstage.config import settings
from backstage.data.models import SessionStatus
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository
from backstage.errors import ApiError, ErrorCode
from backstage.voice import create_voice_token

router = APIRouter(tags=["sessions"])
training_agent_repository = TrainingAgentRepository()
training_session_repository = TrainingSessionRepository()


class ObjectiveAssessment(ResponseModel):
    title: str
    # Out of 100, or None when the session gave no chance to show this objective.
    score: int | None
    what_worked: str | None
    what_to_improve: str | None
    # A line the user said and a better version, both set or both None.
    you_said: str | None
    try_instead: str | None


class Report(ResponseModel):
    summary: str
    training_objectives: list[ObjectiveAssessment]
    # Up to three, the most important first.
    recommendations: list[str]
    # The rounded average of the scores given, or None when none were.
    overall_score: int | None


class SessionResponse(ResponseModel):
    id: UUID
    agent_id: UUID
    conversation_id: UUID
    title: str
    status: SessionStatus
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    # None until the Evaluation Agent writes it.
    report: Report | None


class SessionList(ResponseModel):
    items: list[SessionResponse]


class VoiceConnection(BaseModel):
    url: str
    token: str


class StartedSession(SessionResponse):
    """A new session, with what the browser needs to join its call."""

    voice: VoiceConnection


@router.get("/api/agents/{agent_id}/sessions", responses=error_responses(401, 404, 422))
async def list_sessions(
    agent_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionList:
    """The agent's sessions, newest first."""
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    training_sessions = await training_session_repository.list_for_agent(session, agent)
    return SessionList.model_validate({"items": training_sessions})


@router.post(
    "/api/agents/{agent_id}/sessions",
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 404, 409, 422, 503),
)
async def start_session(
    agent_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> StartedSession:
    """Starts a session with its role-playing conversation, and dispatches the Role-playing
    Agent into its call. Voice is checked first, so a session never takes a slot it cannot use."""
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    if not all((settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)):
        raise ApiError(503, ErrorCode.AGENT_NOT_READY, "Voice is not configured.")
    training_session = await training_session_repository.start(session, agent)
    if training_session is None:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            ErrorCode.SESSION_LIMIT_REACHED,
            "This agent has used all five sessions.",
        )
    voice = create_voice_token(user_id, training_session.conversation_id, agent_type="role_playing")
    return StartedSession(
        **SessionResponse.model_validate(training_session).model_dump(), voice=voice
    )


@router.get("/api/sessions/{session_id}", responses=error_responses(401, 404, 422))
async def get_session(
    session_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionResponse:
    """The session with its report. Its transcript is the messages of `conversation_id`."""
    training_session = await training_session_repository.get_owned(session, session_id, user_id)
    if training_session is None:
        raise not_found("Session")
    return SessionResponse.model_validate(training_session)


@router.post("/api/sessions/{session_id}/end", responses=error_responses(401, 404, 422))
async def end_session(
    session_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionResponse:
    """Ends the session. When the call closes, the voice worker writes the report if the
    user spoke; until then it is null."""
    training_session = await training_session_repository.end(session, session_id, user_id)
    if training_session is None:
        raise not_found("Session")
    return SessionResponse.model_validate(training_session)
