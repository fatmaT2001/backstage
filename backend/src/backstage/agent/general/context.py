from dataclasses import dataclass
from uuid import UUID


@dataclass
class GeneralContext:
    """Passed with every run, so the middleware and tools know whose memory and partners to use."""

    user_id: UUID
    channel: str = "text"

    @property
    def config(self) -> dict:
        """The tools read the user from here."""
        return {
            "run_name": "general chat",
            "configurable": {"user_id": str(self.user_id)},
            "recursion_limit": 16,
        }
