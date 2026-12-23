import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class GeneralContext:
    user_id: UUID
    conversation_id: UUID
    channel: str = "text"
    before_tool: Callable[[str], Awaitable[None]] | None = None
    steps: list[dict] = field(default_factory=list)
    pending: dict | None = None
    created: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def __post_init__(self):
        if self.channel == "voice" and self.before_tool is None:
            raise ValueError("Voice requires a pre-tool speech hook")

    @property
    def config(self):
        return {
            "configurable": {
                "user_id": str(self.user_id),
                "conversation_id": str(self.conversation_id),
            },
            "recursion_limit": 16,
        }
