"""Training sessions: starting one with its call, ending it, and its report and transcript."""

from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel

from backstage.api.agents import SessionSummary
from backstage.api.common import (
    CurrentUser,
    DatabaseSession,
    ResponseModel,
    error_responses,
    not_found,
)
from backstage.api.conversations import MessageResponse
from backstage.config import settings
from backstage.data.models import Avatar
from backstage.data.repositories.messages import MessageRepository
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository
from backstage.errors import ApiError, ErrorCode
from backstage.voice import create_voice_token

router = APIRouter(tags=["sessions"])
training_agent_repository = TrainingAgentRepository()
training_session_repository = TrainingSessionRepository()
message_repository = MessageRepository()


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


class SessionResponse(SessionSummary):
    agent_id: UUID
    conversation_id: UUID
    # None until the Evaluation Agent writes it.
    report: Report | None


class SessionAgent(ResponseModel):
    id: UUID
    name: str
    avatar: Avatar | None


class SessionDetails(SessionResponse):
    agent: SessionAgent
    # The transcript, oldest first.
    messages: list[MessageResponse]


class VoiceConnection(BaseModel):
    url: str
    token: str


class StartedSession(SessionResponse):
    """A new session, with what the browser needs to join its call."""

    voice: VoiceConnection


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
) -> SessionDetails:
    """The session with its report, agent and transcript."""
    found = await training_session_repository.get_with_agent(session, session_id, user_id)
    if found is None:
        raise not_found("Session")
    training_session, agent = found
    messages = await message_repository.list_after(session, training_session.conversation_id, None)
    return SessionDetails(
        **SessionResponse.model_validate(training_session).model_dump(),
        agent=SessionAgent.model_validate(agent),
        messages=[MessageResponse.model_validate(message) for message in messages],
    )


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
