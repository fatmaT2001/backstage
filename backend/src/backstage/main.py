import asyncio
import json
import logging
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, Header, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, computed_field
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from backstage.agent.general.card import agent_card, proposed_agent
from backstage.config import settings
from backstage.data.models import (
    Avatar,
    ConversationType,
    Difficulty,
    MessageModality,
    MessageRole,
    SessionStatus,
)
from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.repositories.messages import MessageRepository
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository
from backstage.data.repositories.users import UserRepository
from backstage.data.session import SessionFactory, get_db_session
from backstage.errors import ApiError, ErrorCode, Failure, failure_of
from backstage.voice import create_voice_token

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("backstage")

# Vercel sends only /api/* to this service, so the docs live there too.
app = FastAPI(
    title="Backstage API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


def error_response(status_code: int, code: ErrorCode, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


@app.exception_handler(ApiError)
async def api_error(request: Request, error: ApiError) -> JSONResponse:
    return error_response(error.status_code, error.code, error.message)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    message = first["msg"]
    field = ".".join(str(part) for part in first["loc"][1:])
    if field:
        message = f"{field}: {message}"
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT, ErrorCode.VALIDATION_ERROR, message
    )


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
    """Unknown paths and methods, in the same shape as every other error."""
    code = ErrorCode.NOT_FOUND if error.status_code == 404 else ErrorCode.BAD_REQUEST
    return error_response(error.status_code, code, str(error.detail))


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.exception("%s %s failed", request.method, request.url.path)
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        ErrorCode.INTERNAL_ERROR,
        "Something went wrong on our side. Please try again.",
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

user_repository = UserRepository()
conversation_repository = ConversationRepository()
message_repository = MessageRepository()
training_agent_repository = TrainingAgentRepository()
training_session_repository = TrainingSessionRepository()


HEARTBEAT_EVERY = 5


async def with_heartbeats(events: AsyncIterator[dict]) -> AsyncIterator[dict]:
    """The events, plus a heartbeat whenever the run is quiet, so the browser can tell a long
    tool call from a dead connection."""
    queue: asyncio.Queue = asyncio.Queue()

    async def pump():
        try:
            async for event in events:
                await queue.put(event)
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(pump())
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), HEARTBEAT_EVERY)
            except TimeoutError:
                yield {"type": "heartbeat"}
                continue
            if item is None:
                await task
                return
            yield item
    finally:
        task.cancel()


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=160)


class MessageCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    content: str = Field(min_length=1, max_length=20000)


class ErrorDetail(BaseModel):
    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserResponse(ResponseModel):
    id: UUID
    name: str | None
    email: str | None
    long_term_memory: str
    created_at: datetime
    updated_at: datetime


class ConversationResponse(ResponseModel):
    id: UUID
    type: ConversationType
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationList(ResponseModel):
    items: list[ConversationResponse]


class TrainingObjective(ResponseModel):
    title: str


class AgentCard(ResponseModel):
    status: Literal["plan", "created"]
    agent_id: UUID | None
    name: str
    role: str
    persona: str
    scenario: str
    difficulty: Difficulty
    avatar: Avatar | None = None
    language: str
    training_objectives: list[TrainingObjective]


class MessageResponse(ResponseModel):
    id: UUID
    conversation_id: UUID
    role: MessageRole
    content: str
    modality: MessageModality
    created_at: datetime
    tool_calls: list[dict] = Field(default=[], exclude=True)

    @computed_field
    @property
    def card(self) -> AgentCard | None:
        """The partner this reply proposed or created."""
        found = agent_card(self.tool_calls)
        return AgentCard.model_validate(found) if found else None


class MessageList(ResponseModel):
    items: list[MessageResponse]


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


class ObjectiveAssessment(ResponseModel):
    title: str
    # Out of 100, or None when the session gave no chance to show this objective.
    score: int | None
    feedback: str


class Report(ResponseModel):
    summary: str
    training_objectives: list[ObjectiveAssessment]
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


def error_responses(*status_codes: int) -> dict:
    """The errors a route can answer with, for the API docs."""
    return {status_code: {"model": ErrorResponse} for status_code in status_codes}


def not_found(thing: str) -> ApiError:
    return ApiError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, f"{thing} not found.")


# Supabase signs each session token. Checking the signature here, with Supabase's public keys
# (fetched once and cached), saves a call to Supabase on every request. A token signed with a new
# key makes the client fetch the keys again.
supabase_keys = jwt.PyJWKClient(
    f"{settings.supabase_url}/auth/v1/.well-known/jwks.json", lifespan=24 * 60 * 60
)


async def get_current_user(authorization: Annotated[str | None, Header()] = None) -> UUID:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(status.HTTP_401_UNAUTHORIZED, ErrorCode.UNAUTHORIZED, "Sign in to continue.")
    access_token = authorization[7:].strip()
    try:
        key = await asyncio.to_thread(supabase_keys.get_signing_key_from_jwt, access_token)
        claims = jwt.decode(
            access_token,
            key.key,
            algorithms=["ES256"],
            audience="authenticated",
            issuer=f"{settings.supabase_url}/auth/v1",
            options={"require": ["exp", "sub"]},
        )
        return UUID(claims["sub"])
    except Exception as exc:
        raise ApiError(
            status.HTTP_401_UNAUTHORIZED,
            ErrorCode.UNAUTHORIZED,
            "Your session has ended. Please sign in again.",
        ) from exc


CurrentUser = Annotated[UUID, Depends(get_current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/me", responses=error_responses(401, 404))
async def get_me(user_id: CurrentUser, session: DatabaseSession) -> UserResponse:
    user = await user_repository.get_by_id(session, user_id)
    if user is None:
        raise not_found("Profile")
    return UserResponse.model_validate(user)


@app.delete(
    "/api/me/memory",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404),
)
async def clear_memory(user_id: CurrentUser, session: DatabaseSession) -> None:
    user = await user_repository.clear_memory(session, user_id)
    if user is None:
        raise not_found("Profile")


@app.get("/api/conversations", responses=error_responses(401))
async def list_conversations(user_id: CurrentUser, session: DatabaseSession) -> ConversationList:
    """The user's general conversations, newest first. Training transcripts are not listed."""
    conversations = await conversation_repository.list_general(session, user_id)
    return ConversationList.model_validate({"items": conversations})


@app.post(
    "/api/conversations",
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 422),
)
async def create_conversation(
    payload: ConversationCreate, user_id: CurrentUser, session: DatabaseSession
) -> ConversationResponse:
    conversation = await conversation_repository.create_general(session, user_id, payload.title)
    return ConversationResponse.model_validate(conversation)


@app.delete(
    "/api/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404, 422),
)
async def delete_conversation(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> None:
    """Deletes a general conversation. A training transcript goes only with its agent."""
    deleted = await conversation_repository.delete_general(session, conversation_id, user_id)
    if not deleted:
        raise not_found("Conversation")


@app.get(
    "/api/conversations/{conversation_id}/messages",
    responses=error_responses(401, 404, 422),
)
async def list_messages(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> MessageList:
    """A general conversation's messages or a training transcript, oldest first."""
    messages = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if messages is None:
        raise not_found("Conversation")
    return MessageList.model_validate({"items": messages})


@app.post(
    "/api/conversations/{conversation_id}/messages",
    responses={
        200: {"content": {"application/x-ndjson": {}}},
        **error_responses(401, 404, 422, 503),
    },
    response_class=StreamingResponse,
)
async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    user_id: CurrentUser,
    session: DatabaseSession,
) -> StreamingResponse:
    """Typed message outside a voice call: save it, stream the agent's answer, save the answer."""
    conversation = await conversation_repository.get_general(session, conversation_id, user_id)
    if conversation is None:
        raise not_found("Conversation")
    if not any((settings.openrouter_api_key, settings.groq_api_key, settings.gemini_api_key)):
        raise ApiError(503, ErrorCode.AGENT_NOT_READY, "No chat model configured.")
    from backstage.agent.general import graph as agent
    from backstage.agent.general.consent import asked_to_delete, stream_answer
    from backstage.agent.general.context import GeneralContext
    from backstage.agent.general.summary import SUMMARIZE_AFTER, summarize_old_messages

    rows = await message_repository.list_after(
        session, conversation_id, conversation.summarized_until
    )
    summary = conversation.summary
    await message_repository.create(
        session, conversation_id, user_id, MessageRole.USER, MessageModality.TEXT, payload.content
    )
    messages = [
        message
        for row in rows
        for message in agent.to_messages(row.role, row.content, row.tool_calls)
    ]
    messages.append(agent.to_message("user", payload.content))
    asked = plan = None
    if rows and rows[-1].role == MessageRole.ASSISTANT:
        asked = asked_to_delete(rows[-1].tool_calls)
        plan = proposed_agent(rows[-1].tool_calls)

    async def run():
        parts, steps = [], []
        async for event in stream_answer(
            messages, summary, GeneralContext(user_id, conversation_id), asked, plan
        ):
            if event["type"] == "steps":
                steps = event["steps"]
                continue
            if event["type"] == "text":
                parts.append(event["text"])
            yield event
        async with SessionFactory() as db:
            await message_repository.create(
                db,
                conversation_id,
                user_id,
                MessageRole.ASSISTANT,
                MessageModality.TEXT,
                "".join(parts),
                steps,
            )
        if len(rows) + 2 > SUMMARIZE_AFTER:
            await summarize_old_messages(conversation_id)

    async def answer():
        try:
            async for event in with_heartbeats(run()):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as error:
            failure = failure_of(error)
            if failure is Failure.RATE_LIMITED:
                logger.warning("typed reply: every model is rate limited: %s", error)
            else:
                logger.exception("typed reply failed")
            yield json.dumps({"type": "error", "reason": failure}) + "\n"
            return
        yield json.dumps({"type": "done"}) + "\n"

    return StreamingResponse(
        answer(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"}
    )


@app.post(
    "/api/conversations/{conversation_id}/title",
    responses=error_responses(401, 404, 409, 422, 503),
)
async def generate_title(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> ConversationResponse:
    """Names the conversation from its messages."""
    if not any((settings.openrouter_api_key, settings.groq_api_key, settings.gemini_api_key)):
        raise ApiError(503, ErrorCode.AGENT_NOT_READY, "No chat model configured.")
    conversation = await conversation_repository.get_general(session, conversation_id, user_id)
    if conversation is None:
        raise not_found("Conversation")
    history = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if not history:
        raise ApiError(
            status.HTTP_409_CONFLICT,
            ErrorCode.CONVERSATION_EMPTY,
            "The conversation has no messages yet.",
        )
    from backstage.agent.general.graph import generate_title as write_title

    title = await write_title([(message.role, message.content) for message in history])
    conversation = await conversation_repository.update_title(
        session, conversation_id, user_id, title
    )
    return ConversationResponse.model_validate(conversation)


@app.post(
    "/api/conversations/{conversation_id}/voice",
    responses=error_responses(401, 404, 422, 503),
)
async def start_voice(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> dict[str, str]:
    """Dispatch the general worker only into an owned chat."""
    conversation = await conversation_repository.get_general(session, conversation_id, user_id)
    if conversation is None:
        raise not_found("Conversation")
    if not all((settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)):
        raise ApiError(503, ErrorCode.AGENT_NOT_READY, "Voice is not configured.")
    return create_voice_token(user_id, conversation_id, agent_type="general")


@app.get("/api/agents", responses=error_responses(401))
async def list_agents(user_id: CurrentUser, session: DatabaseSession) -> AgentList:
    """The user's training agents, oldest first."""
    agents = await training_agent_repository.list_for_user(session, user_id)
    return AgentList.model_validate({"items": agents})


@app.get("/api/agents/{agent_id}", responses=error_responses(401, 404, 422))
async def get_agent(
    agent_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> AgentResponse:
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    return AgentResponse.model_validate(agent)


@app.delete(
    "/api/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404, 422),
)
async def delete_agent(agent_id: UUID, user_id: CurrentUser, session: DatabaseSession) -> None:
    """Deletes the agent with its sessions, reports and transcripts. The page confirms first."""
    deleted = await training_agent_repository.delete(session, agent_id, user_id)
    if not deleted:
        raise not_found("Agent")


@app.get("/api/agents/{agent_id}/sessions", responses=error_responses(401, 404, 422))
async def list_sessions(
    agent_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionList:
    """The agent's sessions, newest first."""
    agent = await training_agent_repository.get_owned(session, agent_id, user_id)
    if agent is None:
        raise not_found("Agent")
    training_sessions = await training_session_repository.list_for_agent(session, agent)
    return SessionList.model_validate({"items": training_sessions})


@app.post(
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


@app.get("/api/sessions/{session_id}", responses=error_responses(401, 404, 422))
async def get_session(
    session_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionResponse:
    """The session with its report. Its transcript is the messages of `conversation_id`."""
    training_session = await training_session_repository.get_owned(session, session_id, user_id)
    if training_session is None:
        raise not_found("Session")
    return SessionResponse.model_validate(training_session)


@app.post("/api/sessions/{session_id}/end", responses=error_responses(401, 404, 422))
async def end_session(
    session_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> SessionResponse:
    """Ends the session. When the call closes, the voice worker writes the report if the
    user spoke; until then it is null."""
    training_session = await training_session_repository.end(session, session_id, user_id)
    if training_session is None:
        raise not_found("Session")
    return SessionResponse.model_validate(training_session)
