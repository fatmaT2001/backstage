"""Creating or deleting a partner needs the user's own yes. The model can only propose or ask: a
plan shows as a card, and a delete request ends the turn with a fixed question. A plain yes to
either is carried out here, without the model."""

import json
import re
from collections.abc import AsyncIterator
from uuid import uuid4

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    ToolMessage,
    messages_to_dict,
)

from .context import GeneralContext
from .graph import from_steps, stream_events
from .tools import LIMIT_REACHED, manage_agents, save_agent

YES = re.compile(
    r"(?:yes|confirm|yes[, ]+delete(?: it)?|delete it|نعم|أيوه|ايوه|أيوة|ايوة|اه|آه|امسح(?:ه|ها)?|تأكيد|موافق)[.!، ]*",
    re.IGNORECASE,
)
AGREE = re.compile(
    r"(?:yes|yeah|ok(?:ay)?|sure|(?:yes[, ]+)?create(?: it| him| her)?|نعم|أيوه|ايوه|أيوة|ايوة|اه|آه|تمام|موافق|اعمله|اعملها|يلا)[.!، ]*",
    re.IGNORECASE,
)
ARABIC = re.compile(r"[\u0600-\u06ff]")


def _answer(message: ToolMessage) -> dict:
    try:
        data = json.loads(message.text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _is_question(message: BaseMessage) -> bool:
    return (
        isinstance(message, ToolMessage)
        and message.name == "manage_agents"
        and bool(_answer(message).get("confirmation_required"))
    )


def asked_to_delete(steps: list[dict] | None) -> str | None:
    """The partner a reply asked to delete, from the steps saved with it."""
    for message in from_steps(steps):
        if _is_question(message):
            return _answer(message)["confirmation_required"]
    return None


def without_question(steps: list[dict]) -> list[dict]:
    """The steps without a delete question, for a reply the user did not hear to the end: a later
    yes must not answer a question they never heard."""
    messages = from_steps(steps)
    asked = {message.tool_call_id for message in messages if _is_question(message)}
    kept = []
    for message in messages:
        if isinstance(message, ToolMessage) and message.tool_call_id in asked:
            continue
        if isinstance(message, AIMessage) and message.tool_calls:
            calls = [call for call in message.tool_calls if call["id"] not in asked]
            if not calls:
                continue
            message = AIMessage("", tool_calls=calls)
        kept.append(message)
    return messages_to_dict(kept)


def question(name: str, arabic: bool) -> str:
    if arabic:
        return f"أمسح {name} وكل الجلسات والتقارير والمحادثات المرتبطة؟ الحذف نهائي. قولي أيوه للتأكيد."
    return (
        f"Delete {name} and all associated sessions, reports and transcripts? "
        "This is permanent. Say yes to confirm."
    )


async def _delete(agent_id: str, context: GeneralContext, arabic: bool) -> AsyncIterator[dict]:
    """Deletes the partner the user just said yes to, as a run of its own."""
    call_id = f"call_{uuid4().hex}"
    arguments = {"action": "delete", "agent_id": agent_id}
    yield {"type": "tool_start", "name": "manage_agents"}
    config = context.config
    config["configurable"]["confirmed_delete_id"] = agent_id
    result = await manage_agents.ainvoke(arguments, config=config)
    deleted = bool(result.get("deleted"))
    yield {"type": "tool_end", "name": "manage_agents", "ok": deleted}
    if deleted:
        reply = (
            "مسحت الشخصية وكل تدريباتها."
            if arabic
            else "Deleted the partner and their training history."
        )
    else:
        reply = "مقدرتش أمسح الشخصية." if arabic else "I couldn't delete that partner."
    yield {"type": "text", "text": reply}
    steps = [
        AIMessage("", tool_calls=[{"name": "manage_agents", "args": arguments, "id": call_id}]),
        ToolMessage(
            json.dumps(result, ensure_ascii=False), tool_call_id=call_id, name="manage_agents"
        ),
    ]
    yield {"type": "steps", "steps": messages_to_dict(steps)}


def ready(name: str, arabic: bool) -> str:
    if arabic:
        return f"جهزت {name}. تقدر تبدأ تتدرب دلوقتي."
    return f"{name} is ready. Start a session whenever you like."


async def _create(plan: dict, context: GeneralContext, arabic: bool) -> AsyncIterator[dict]:
    """Saves the partner the user just agreed to, as a run of its own."""
    call_id = f"call_{uuid4().hex}"
    arguments = {"action": "create", **plan}
    yield {"type": "tool_start", "name": "manage_agents"}
    result = await save_agent(context.user_id, plan)
    created = bool(result.get("created"))
    yield {"type": "tool_end", "name": "manage_agents", "ok": created}
    name = plan["name"]
    if created:
        reply = ready(name, arabic)
    elif result.get("error") == LIMIT_REACHED:
        reply = (
            "عندك خمس شخصيات بالفعل. امسح واحدة الأول."
            if arabic
            else "You already have five partners. Delete one first."
        )
    else:
        reply = (
            f"معرفتش أعمل {name}. جرب تاني." if arabic else f"I couldn't create {name}. Try again."
        )
    yield {"type": "text", "text": reply}
    steps = [
        AIMessage("", tool_calls=[{"name": "manage_agents", "args": arguments, "id": call_id}]),
        ToolMessage(
            json.dumps(result, ensure_ascii=False), tool_call_id=call_id, name="manage_agents"
        ),
    ]
    yield {"type": "steps", "steps": messages_to_dict(steps)}


async def stream_answer(
    messages: list[BaseMessage],
    summary: str,
    context: GeneralContext,
    asked: str | None,
    plan: dict | None = None,
) -> AsyncIterator[dict]:
    """The events of stream_events, with the user's consent checked here: a plain yes to the
    previous reply's question (`asked`) deletes that partner, a plain yes to its plan (`plan`)
    saves the partner, and a run that asks to delete one answers with the fixed question instead
    of the model's words."""
    latest = messages[-1].text.strip()
    arabic = bool(ARABIC.search(latest))
    context.pending, context.proposed = None, False
    if asked and YES.fullmatch(latest):
        async for event in _delete(asked, context, arabic):
            yield event
        return
    if plan and not asked and AGREE.fullmatch(latest):
        async for event in _create(plan, context, arabic):
            yield event
        return
    async for event in stream_events(messages, summary, context):
        if event["type"] == "text" and context.pending:
            continue
        if event["type"] == "steps" and context.pending:
            yield {"type": "text", "text": question(context.pending["name"], arabic)}
        yield event
