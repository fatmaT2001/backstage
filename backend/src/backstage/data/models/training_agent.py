from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, SmallInteger, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from backstage.data.base import Base, text_choice


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Avatar(StrEnum):
    """The partner's look, one of the avatar kit's ready-made people."""

    MONA = "mona"
    LAYLA = "layla"
    NOUR = "nour"
    HUDA = "huda"
    TAREK = "tarek"
    YOUSEF = "yousef"
    OMAR = "omar"
    ADAM = "adam"


class TrainingAgent(Base):
    """A role-play partner. Only the General Assistant creates one; deleting it frees its slot."""

    __tablename__ = "training_agents"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    # 1 to 5: the database allows five agents per user, one per slot.
    slot: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    persona: Mapped[str] = mapped_column(Text, nullable=False)
    scenario: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[Difficulty] = mapped_column(text_choice(Difficulty), nullable=False)
    # Up to five, each {"title": "..."}.
    training_objectives: Mapped[list[dict]] = mapped_column(JSONB, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    # Null for partners made before looks existed; the app picks one from the name.
    avatar: Mapped[Avatar | None] = mapped_column(text_choice(Avatar))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
