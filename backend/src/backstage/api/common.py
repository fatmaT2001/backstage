"""What every route file shares: the signed-in user, the database session and the error shapes."""

import asyncio
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.config import settings
from backstage.data.session import get_db_session
from backstage.errors import ApiError, ErrorCode


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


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
