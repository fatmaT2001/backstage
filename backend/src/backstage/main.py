"""The API app: error shapes, CORS and the route files in api/."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backstage.api import agents, conversations, me, sessions
from backstage.config import settings
from backstage.errors import ApiError, ErrorCode
from backstage.telemetry import flush_telemetry, start_tracing

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("backstage")


class BackstageAPI(FastAPI):
    async def __call__(self, scope, receive, send) -> None:
        """Vercel can freeze the process once this returns, so the traces and logs go out first. The
        user already has the whole response by then."""
        try:
            await super().__call__(scope, receive, send)
        finally:
            if scope["type"] == "http":
                await flush_telemetry()


# Vercel sends only /api/* to this service, so the docs live there too.
app = BackstageAPI(
    title="Backstage API",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
start_tracing("backstage-api", app)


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


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


for route_file in (me, conversations, agents, sessions):
    app.include_router(route_file.router)
