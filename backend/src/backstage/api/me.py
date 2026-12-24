"""The signed-in user's profile and long-term memory."""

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
from backstage.data.repositories.users import UserRepository

router = APIRouter(tags=["me"])
user_repository = UserRepository()


class UserResponse(ResponseModel):
    id: UUID
    name: str | None
    email: str | None
    long_term_memory: str
    created_at: datetime
    updated_at: datetime


@router.get("/api/me", responses=error_responses(401, 404))
async def get_me(user_id: CurrentUser, session: DatabaseSession) -> UserResponse:
    user = await user_repository.get_by_id(session, user_id)
    if user is None:
        raise not_found("Profile")
    return UserResponse.model_validate(user)


@router.delete(
    "/api/me/memory",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses(401, 404),
)
async def clear_memory(user_id: CurrentUser, session: DatabaseSession) -> None:
    user = await user_repository.clear_memory(session, user_id)
    if user is None:
        raise not_found("Profile")
