"""The General Assistant: one LangChain agent that typed chat and the voice worker both run.

The graph keeps no history of its own. Each run gets the conversation's summary and the messages
after it, each reply with the tool calls and answers behind it: from the database for typed chat,
from LiveKit's chat context during a call.
"""

from collections.abc import AsyncIterator, Sequence
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
    messages_from_dict,
    messages_to_dict,
)

from backstage.llms import configured_models, single_call_model
from backstage.schemas import AgentCard

from .context import GeneralContext
from .middleware import general_prompt, load_user, log_model_errors, monitor_tool
from .tools import TOOLS


def build_graph(model: BaseChatModel, fallbacks: Sequence[BaseChatModel] = ()):
    return create_agent(
        model=model,
        tools=TOOLS,
        context_schema=GeneralContext,
        middleware=[
            load_user,
            general_prompt,
            monitor_tool,
            *([ModelFallbackMiddleware(*fallbacks)] if fallbacks else []),
            log_model_errors,
        ],
    )


@lru_cache(maxsize=1)
def get_graph():
    models = configured_models()
    if not models:
        raise RuntimeError("No assistant model configured")
    return build_graph(models[0], models[1:])


def to_message(role: str, text: str) -> HumanMessage | AIMessage:
    return HumanMessage(text) if role == "user" else AIMessage(text)


def to_step(message: AIMessage | ToolMessage) -> AIMessage | ToolMessage:
    """What a run keeps of a tool call or a tool's answer. The words are saved as the answer, so
    a call keeps only its tool calls."""
    if isinstance(message, ToolMessage):
        return ToolMessage(
            message.text,
            tool_call_id=message.tool_call_id,
            name=message.name,
            status=message.status,
        )
    return AIMessage("", tool_calls=message.tool_calls)


def from_steps(steps: list[dict] | None) -> list[BaseMessage]:
    """The saved steps as LangChain messages. Entries in any other shape are skipped."""
    return messages_from_dict([step for step in steps or [] if "type" in step and "data" in step])


def to_messages(role: str, text: str, steps: list[dict] | None) -> list[BaseMessage]:
    """A saved message as the agent sees it: a reply's tool calls and their answers, then its
    words."""
    return [*from_steps(steps), to_message(role, text)]


async def stream_events(
    messages: list[BaseMessage], summary: str, context: GeneralContext
) -> AsyncIterator[dict]:
    """The run as events: each tool's start and end, with the partner card when its answer is
    one, then the answer, then the run's steps to save with it. Only the last model call's words
    are the answer: what the model writes before a tool call is never shown or spoken, the status
    says what is happening instead."""
    state = {"messages": messages, "summary": summary}
    steps = []
    async for chunk in get_graph().astream(
        state, config=context.config, context=context, stream_mode="updates"
    ):
        for node, changes in chunk.items():
            for message in (changes or {}).get("messages", []):
                if node == "model" and message.tool_calls:
                    steps.append(to_step(message))
                    for call in message.tool_calls:
                        yield {"type": "tool_start", "name": call["name"]}
                elif node == "model" and message.text:
                    yield {"type": "text", "text": message.text}
                elif node == "tools":
                    steps.append(to_step(message))
                    card = AgentCard.from_answer(message.text)
                    yield {
                        "type": "tool_end",
                        "name": message.name,
                        "ok": message.status != "error",
                        "card": card.model_dump(mode="json") if card else None,
                    }
    yield {"type": "steps", "steps": messages_to_dict(steps)}


async def generate_title(turns: Sequence[tuple[str, str]]) -> str:
    transcript = "\n".join(f"{role}: {text}" for role, text in turns[:30])
    response = await single_call_model().ainvoke(
        "Write a short title, at most six words, for this conversation. "
        f"Reply with the title only, without quotes.\n\n{transcript}"
    )
    return response.text.strip().strip('"')[:160] or "New conversation"
