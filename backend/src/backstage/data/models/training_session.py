from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Computed, DateTime, ForeignKey, Integer, SmallInteger, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backstage.data.base import Base, text_choice

if TYPE_CHECKING:
    from backstage.data.models.conversation import Conversation


class SessionStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class TrainingSession(Base):
    """One call with a training agent. Its role-playing conversation holds the title and the
    transcript."""

    __tablename__ = "training_sessions"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    agent_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("training_agents.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    # 1 to 5: the database allows five sessions per agent, one per slot.
    slot: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[SessionStatus] = mapped_column(
        text_choice(SessionStatus), nullable=False, default=SessionStatus.ACTIVE
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(
        Integer, Computed("floor(extract(epoch from ended_at - started_at))::integer")
    )
    # {"summary", "training_objectives": [{"title", "score", "what_worked", "what_to_improve",
    # "you_said", "try_instead"}], "recommendations", "overall_score"}. A null score means the
    # objective was not assessed.
    report: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    conversation: Mapped["Conversation"] = relationship(lazy="joined", innerjoin=True)

    @property
    def title(self) -> str:
        return self.conversation.title
