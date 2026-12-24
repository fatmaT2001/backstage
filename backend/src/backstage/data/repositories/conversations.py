from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import Conversation, ConversationType


class ConversationRepository:
    async def list_general(self, session: AsyncSession, user_id: UUID) -> list[Conversation]:
        result = await session.scalars(
            select(Conversation)
            .where(
                Conversation.user_id == user_id,
                Conversation.type == ConversationType.GENERAL,
            )
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        )
        return list(result)

    async def create_general(
        self, session: AsyncSession, user_id: UUID, title: str
    ) -> Conversation:
        conversation = Conversation(user_id=user_id, type=ConversationType.GENERAL, title=title)
        session.add(conversation)
        await session.commit()
        await session.refresh(conversation)
        return conversation

    async def get_by_id(self, session: AsyncSession, conversation_id: UUID) -> Conversation | None:
        return await session.get(Conversation, conversation_id)

    async def get_general(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> Conversation | None:
        """The user's general conversation. A training transcript is not one."""
        return await session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
                Conversation.type == ConversationType.GENERAL,
            )
        )

    async def delete_general(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> bool:
        conversation = await self.get_general(session, conversation_id, user_id)
        if conversation is None:
            return False
        await session.delete(conversation)
        await session.commit()
        return True

    async def update_title(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID, title: str
    ) -> Conversation | None:
        conversation = await self.get_general(session, conversation_id, user_id)
        if conversation is None:
            return None
        conversation.title = title
        await session.commit()
        await session.refresh(conversation)
        return conversation

    async def update_summary(
        self, session: AsyncSession, conversation_id: UUID, summary: str, summarized_until: datetime
    ) -> None:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None:
            return
        conversation.summary = summary
        conversation.summarized_until = summarized_until
        await session.commit()
