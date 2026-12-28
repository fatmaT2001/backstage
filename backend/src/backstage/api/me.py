"""The signed-in user's profile, long-term memory and conversations."""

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
from backstage.api.conversations import ConversationResponse
from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.repositories.users import UserRepository

router = APIRouter(tags=["me"])
user_repository = UserRepository()
conversation_repository = ConversationRepository()


class UserResponse(ResponseModel):
    id: UUID
    name: str | None
    email: str | None
    long_term_memory: str
    created_at: datetime
    updated_at: datetime


class MeResponse(UserResponse):
    # General ones, newest first. Training transcripts are not listed.
    conversations: list[ConversationResponse]


@router.get("/api/me", responses=error_responses(401, 404))
async def get_me(user_id: CurrentUser, session: DatabaseSession) -> MeResponse:
    """The profile and conversations, which every page shows."""
    user = await user_repository.get_by_id(session, user_id)
    if user is None:
        raise not_found("Profile")
    conversations = await conversation_repository.list_general(session, user_id)
    return MeResponse(
        **UserResponse.model_validate(user).model_dump(),
        conversations=[ConversationResponse.model_validate(row) for row in conversations],
    )


@router.delete(
    "/api/me/memory",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404),
)
async def clear_memory(user_id: CurrentUser, session: DatabaseSession) -> None:
    user = await user_repository.clear_memory(session, user_id)
    if user is None:
        raise not_found("Profile")
