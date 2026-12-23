import re
from enum import StrEnum

TOO_MANY = re.compile(r"\b429\b|rate.?limit|resource.?exhausted|too many requests", re.IGNORECASE)


class ErrorCode(StrEnum):
    """Why a request failed. The browser reads it from {"error": {"code", "message"}}."""

    UNAUTHORIZED = "UNAUTHORIZED"
    NOT_FOUND = "NOT_FOUND"
    BAD_REQUEST = "BAD_REQUEST"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    SESSION_LIMIT_REACHED = "SESSION_LIMIT_REACHED"
    AGENT_NOT_READY = "AGENT_NOT_READY"
    CONVERSATION_EMPTY = "CONVERSATION_EMPTY"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    """A failure the API answers with its own status, code and message."""

    def __init__(self, status_code: int, code: ErrorCode, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class Failure(StrEnum):
    """Why an answer failed, as the browser and the voice worker tell the user."""

    RATE_LIMITED = "rate_limited"
    FAILED = "failed"


def is_rate_limited(error: object) -> bool:
    """True when a provider refused for too many requests. Each SDK raises its own error type
    (OpenAI's, Groq's, Google's, httpx's), so this reads the status code, then the name and text."""
    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    return status == 429 or bool(TOO_MANY.search(f"{type(error).__name__} {error}"))


def failure_of(error: object) -> Failure:
    return Failure.RATE_LIMITED if is_rate_limited(error) else Failure.FAILED
