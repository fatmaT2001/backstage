from enum import StrEnum


class ErrorCode(StrEnum):
    """Why a request failed. The browser reads it from {"error": {"code", "message"}}."""

    UNAUTHORIZED = "UNAUTHORIZED"
    NOT_FOUND = "NOT_FOUND"
    BAD_REQUEST = "BAD_REQUEST"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    SESSION_LIMIT_REACHED = "SESSION_LIMIT_REACHED"
    AGENT_NOT_READY = "AGENT_NOT_READY"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApiError(Exception):
    """A failure the API answers with its own status, code and message."""

    def __init__(self, status_code: int, code: ErrorCode, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
