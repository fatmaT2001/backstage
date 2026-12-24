import asyncio
import time
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from backstage import main
from backstage.api import common
from backstage.errors import ApiError

SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def supabase_public_key(monkeypatch):
    monkeypatch.setattr(
        common.supabase_keys,
        "get_signing_key_from_jwt",
        lambda token: SimpleNamespace(key=SIGNING_KEY.public_key()),
    )


def token(**changes) -> str:
    claims = {
        "sub": str(uuid4()),
        "aud": "authenticated",
        "iss": "https://example.supabase.co/auth/v1",
        "exp": int(time.time()) + 3600,
    }
    claims.update(changes)
    return jwt.encode(claims, SIGNING_KEY, algorithm="ES256")


def test_a_valid_token_gives_its_user():
    user_id = uuid4()
    result = asyncio.run(common.get_current_user(f"Bearer {token(sub=str(user_id))}"))
    assert result == user_id


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": int(time.time()) - 60},
        {"aud": "anon"},
        {"iss": "https://other.supabase.co/auth/v1"},
        {"sub": "not-a-uuid"},
    ],
)
def test_expired_or_foreign_tokens_are_refused(changes):
    with pytest.raises(ApiError) as refused:
        asyncio.run(common.get_current_user(f"Bearer {token(**changes)}"))
    assert refused.value.status_code == 401


def test_a_request_without_a_token_gets_the_error_shape():
    response = TestClient(main.app).get("/api/me")
    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "UNAUTHORIZED",
            "message": "Sign in to continue.",
        }
    }
