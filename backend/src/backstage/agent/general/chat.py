"""Adapt graph events to the HTTP stream and LiveKit. No model orchestration here."""

import json
import logging
import re
from uuid import UUID

from .context import GeneralContext
from .graph import stream_events
from .history import load_turn, save_reply
from .tools import manage_agents

logger = logging.getLogger(__name__)
CONFIRM = re.compile(
    r"(?:yes|confirm|yes[, ]+delete(?: it)?|delete it|نعم|أيوه|ايوه|أيوة|ايوة|اه|آه|امسح(?:ه|ها)?|تأكيد|موافق)[.!، ]*",
    re.IGNORECASE,
)


async def conversation_events(ctx: GeneralContext, text: str):
    text = text.strip()
    if not text or len(text) > 20000:
        raise ValueError("Invalid message length")
    messages, summary, pending = await load_turn(
        ctx.user_id, ctx.conversation_id, text, ctx.channel
    )
    arabic = bool(re.search(r"[\u0600-\u06ff]", text))
    reply = ""
    # Never delegate the user's consent to the model.
    if pending and CONFIRM.fullmatch(text):
        yield {"type": "tool_start", "name": "manage_agents"}
        if ctx.before_tool:
            await ctx.before_tool("manage_agents")
        config = ctx.config
        config["configurable"]["confirmed_delete_id"] = pending
        result = await manage_agents.ainvoke(
            {"action": "delete", "agent_id": pending}, config=config
        )
        yield {"type": "tool_end", "name": "manage_agents"}
        ctx.steps.append({"name": "manage_agents", "action": "delete"})
        if result.get("deleted"):
            reply = (
                "مسحت الشخصية وكل تدريباتها."
                if arabic
                else "Deleted the partner and their training history."
            )
        else:
            reply = "مقدرتش أمسح الشخصية." if arabic else "I couldn't delete that partner."
    else:
        async for event in stream_events(messages, summary, ctx):
            if event["type"] == "text":
                reply = event["text"]
            else:
                yield event
        if ctx.pending:
            partner = ctx.pending["name"]
            reply = (
                f"أمسح {partner} وكل الجلسات والتقارير والمحادثات المرتبطة؟ الحذف نهائي. قولي أيوه للتأكيد."
                if arabic
                else f"Delete {partner} and all associated sessions, reports and transcripts? This is permanent. Say yes to confirm."
            )
    if not reply:
        raise RuntimeError("Empty model response")
    # A generated voice reply is only a draft. LiveKit commits what played.
    if ctx.channel != "voice":
        await save_reply(ctx.user_id, ctx.conversation_id, ctx.channel, reply, ctx.steps)
    yield {"type": "text", "text": reply}


async def run_turn(user_id, conversation_id, text, *, channel, before_tool):
    ctx = GeneralContext(user_id, conversation_id, channel, before_tool)
    async for event in conversation_events(ctx, text):
        if event["type"] == "text":
            return event["text"], ctx.steps
    raise RuntimeError("Missing reply")


async def stream_reply(user_id: UUID, conversation_id: UUID, text: str):
    try:
        async for event in conversation_events(GeneralContext(user_id, conversation_id), text):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        yield 'data: {"type":"done"}\n\n'
    except Exception as exc:  # noqa: BLE001 - sanitize provider errors at the HTTP boundary
        logger.error("Chat generation failed (%s)", type(exc).__name__)
        yield 'data: {"type":"error","message":"Could not finish this turn. Check your conversation before retrying."}\n\n'
