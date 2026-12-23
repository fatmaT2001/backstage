from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from backstage.data.base import Base, text_choice


class ConversationType(StrEnum):
    GENERAL = "general"
    ROLE_PLAYING = "role_playing"


class Conversation(Base):
    """A chat with the General Assistant, or the transcript of one training session."""

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[ConversationType] = mapped_column(text_choice(ConversationType), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="New conversation")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    summarized_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
