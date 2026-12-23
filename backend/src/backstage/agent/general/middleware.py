"""General Assistant memory, prompt and tool execution hooks."""

import json

from langchain.agents.middleware import before_agent, dynamic_prompt, wrap_tool_call
from langchain_core.messages import ToolMessage

from backstage.data.models import User
from backstage.data.session import SessionFactory

from .prompt import build_prompt
from .state import GeneralState


@before_agent(state_schema=GeneralState)
async def load_user(state, runtime):
    async with SessionFactory() as db:
        user = await db.get(User, runtime.context.user_id)
        if user is None:
            raise LookupError("Unknown profile")
        return {"name": user.name or "", "memory": user.long_term_memory or ""}


@dynamic_prompt
def general_prompt(request):
    state = request.state
    return build_prompt(
        state["name"], state["memory"], state.get("summary", ""), request.runtime.context.channel
    )


@wrap_tool_call
async def monitor_tool(request, handler):
    ctx = request.runtime.context
    call = request.tool_call
    name = call["name"]
    # Serialize parallel requests so each spoken acknowledgment finishes before its tool.
    async with ctx.lock:
        if ctx.pending or (
            ctx.created and name == "manage_agents" and call["args"].get("action") == "create"
        ):
            return ToolMessage(
                "Action already requested. Report the previous result.", tool_call_id=call["id"]
            )
        if ctx.before_tool:
            await ctx.before_tool(name)
        result = await handler(request)
        ctx.steps.append({"name": name})
        if name == "manage_agents" and result.status == "success":
            data = json.loads(result.content)
            if data.get("confirmation_required"):
                ctx.pending = data
                ctx.steps[-1]["confirmation_required"] = data["confirmation_required"]
            if data.get("created"):
                ctx.created = True
        return result
