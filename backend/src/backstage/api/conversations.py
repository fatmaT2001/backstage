"""General conversations: their messages, the streamed typed reply, the title and the voice call."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, computed_field

from backstage.api.agents import AgentResponse
from backstage.api.common import (
    CurrentUser,
    DatabaseSession,
    ResponseModel,
    error_responses,
    not_found,
)
from backstage.config import settings
from backstage.data.models import ConversationType, MessageModality, MessageRole
from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.repositories.messages import MessageRepository
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.session import SessionFactory
from backstage.errors import ApiError, ErrorCode, Failure, failure_of
from backstage.schemas import AgentCard
from backstage.voice import create_voice_token

logger = logging.getLogger("backstage")
router = APIRouter(tags=["conversations"])
conversation_repository = ConversationRepository()
message_repository = MessageRepository()
training_agent_repository = TrainingAgentRepository()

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


class ConversationResponse(ResponseModel):
    id: UUID
    type: ConversationType
    title: str
    created_at: datetime
    updated_at: datetime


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
    def cards(self) -> list[AgentCard]:
        """The partner cards the reply's tools answered with, in order."""
        cards = []
        for step in self.tool_calls:
            if step.get("type") == "tool" and "data" in step:
                card = AgentCard.from_answer(step["data"]["content"])
                if card:
                    cards.append(card)
        return cards


class MessageList(ResponseModel):
    items: list[MessageResponse]
    # The agent the newest card is about, as it is now. None when there is none, or it is deleted.
    partner: AgentResponse | None


@router.post(
    "/api/conversations",
    status_code=status.HTTP_201_CREATED,
    responses=error_responses(401, 422),
)
async def create_conversation(
    payload: ConversationCreate, user_id: CurrentUser, session: DatabaseSession
) -> ConversationResponse:
    conversation = await conversation_repository.create_general(session, user_id, payload.title)
    return ConversationResponse.model_validate(conversation)


@router.delete(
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


@router.get(
    "/api/conversations/{conversation_id}/messages",
    responses=error_responses(401, 404, 422),
)
async def list_messages(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> MessageList:
    """The conversation's messages, oldest first, with the agent its page shows beside them."""
    messages = await message_repository.list_for_conversation(session, conversation_id, user_id)
    if messages is None:
        raise not_found("Conversation")
    items = [MessageResponse.model_validate(message) for message in messages]
    newest = next((item.cards[-1] for item in reversed(items) if item.cards), None)
    partner = None
    if newest and newest.status != "deleted":
        partner = await training_agent_repository.get_owned(session, newest.agent_id, user_id)
    return MessageList(items=items, partner=partner)


@router.post(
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
    if not all((settings.openrouter_api_key, settings.groq_api_key)):
        raise ApiError(503, ErrorCode.AGENT_NOT_READY, "No chat model configured.")
    from backstage.agent.general import graph as agent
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

    async def run():
        parts, steps = [], []
        async for event in agent.stream_events(messages, summary, GeneralContext(user_id)):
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


@router.post(
    "/api/conversations/{conversation_id}/title",
    responses=error_responses(401, 404, 409, 422, 503),
)
async def generate_title(
    conversation_id: UUID, user_id: CurrentUser, session: DatabaseSession
) -> ConversationResponse:
    """Names the conversation from its messages."""
    if not all((settings.openrouter_api_key, settings.groq_api_key)):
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

    title = await write_title([(row.role, row.content) for row in history])
    conversation = await conversation_repository.update_title(
        session, conversation_id, user_id, title
    )
    return ConversationResponse.model_validate(conversation)


@router.post(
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
