"""Middleware for the General Assistant: load the user's name and memory before the run, build the
prompt for each model call, guard and log tool calls, and log model failures."""

import json
import logging
from collections.abc import Awaitable, Callable

from langchain.agents.middleware import (
    ModelRequest,
    ModelResponse,
    before_agent,
    dynamic_prompt,
    wrap_model_call,
    wrap_tool_call,
)
from langchain.tools.tool_node import ToolCallRequest
from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from backstage.data.models import User
from backstage.data.session import SessionFactory
from backstage.errors import is_rate_limited

from .context import GeneralContext
from .prompt import build_prompt
from .state import GeneralState

logger = logging.getLogger(__name__)


@before_agent(state_schema=GeneralState)
async def load_user(state: GeneralState, runtime: Runtime[GeneralContext]) -> dict:
    """Reads the user's name and memory at the start of each run, so a call sees the memory
    its own earlier turns saved."""
    async with SessionFactory() as db:
        user = await db.get(User, runtime.context.user_id)
    if user is None:
        raise LookupError("Unknown profile")
    return {"name": user.name or "", "memory": user.long_term_memory or ""}


@dynamic_prompt
def general_prompt(request: ModelRequest) -> str:
    return build_prompt(
        request.state.get("name", ""),
        request.state.get("memory", ""),
        request.state.get("summary", ""),
        request.runtime.context.channel,
    )


@wrap_tool_call
async def monitor_tool(
    request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]
) -> ToolMessage | Command:
    context = request.runtime.context
    call = request.tool_call
    name = call["name"]
    async with context.lock:
        if context.pending or (
            context.created and name == "manage_agents" and call["args"].get("action") == "create"
        ):
            return ToolMessage(
                "Action already requested. Report the previous result.",
                tool_call_id=call["id"],
                name=name,
            )
        logger.info("[tool] %s started", name)
        try:
            result = await handler(request)
        except Exception:
            logger.exception("[tool] %s failed", name)
            raise
        logger.info("[tool] %s done", name)
        if (
            name == "manage_agents"
            and isinstance(result, ToolMessage)
            and result.status == "success"
        ):
            data = json.loads(result.text)
            if data.get("confirmation_required"):
                context.pending = data
            if data.get("created"):
                context.created = True
        return result


@wrap_model_call
async def log_model_errors(
    request: ModelRequest, handler: Callable[[ModelRequest], Awaitable[ModelResponse]]
) -> ModelResponse:
    try:
        return await handler(request)
    except Exception as error:
        model = getattr(request.model, "model_name", None) or getattr(request.model, "model", "")
        if is_rate_limited(error):
            logger.warning("[model] %s is rate limited: %s", model, error)
        else:
            logger.exception("[model] %s failed", model)
        raise
