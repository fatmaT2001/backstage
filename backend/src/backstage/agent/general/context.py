import asyncio
from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class GeneralContext:
    """Passed with every run, so the middleware and tools know whose memory and partners to use."""

    user_id: UUID
    conversation_id: UUID
    channel: str = "text"
    pending: dict | None = None
    proposed: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def config(self) -> dict:
        """The tools read the user and the conversation from here."""
        return {
            "configurable": {
                "user_id": str(self.user_id),
                "conversation_id": str(self.conversation_id),
            },
            "recursion_limit": 16,
        }
