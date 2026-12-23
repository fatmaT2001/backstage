"""Sarjy pattern: one LangChain graph and one event stream for both transports."""

from collections.abc import AsyncIterator
from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware
from langchain_core.messages import BaseMessage

from backstage.llms import configured_models

from .context import GeneralContext
from .middleware import general_prompt, load_user, monitor_tool
from .tools import TOOLS


def build_graph(model, fallbacks=()):
    return create_agent(
        model=model,
        tools=TOOLS,
        context_schema=GeneralContext,
        middleware=[
            load_user,
            general_prompt,
            monitor_tool,
            *([ModelFallbackMiddleware(*fallbacks)] if fallbacks else []),
        ],
    )


@lru_cache(maxsize=1)
def get_graph():
    # Keep the web API importable on machines without provider keys.
    models = configured_models()
    if not models:
        raise RuntimeError("No assistant model configured")
    return build_graph(models[0], models[1:])


async def stream_events(
    messages: list[BaseMessage], summary: str, context: GeneralContext
) -> AsyncIterator[dict]:
    state = {"messages": messages, "summary": summary}
    async for update in get_graph().astream(
        state, config=context.config, context=context, stream_mode="updates"
    ):
        for node, changes in update.items():
            for message in (changes or {}).get("messages", []):
                if node == "model" and message.tool_calls:
                    for call in message.tool_calls:
                        yield {"type": "tool_start", "name": call["name"]}
                elif node == "model" and message.text:
                    yield {"type": "text", "text": message.text.strip()}
                elif node == "tools":
                    yield {"type": "tool_end", "name": message.name}
