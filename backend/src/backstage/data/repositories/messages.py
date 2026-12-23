from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import Conversation, Message, MessageRole


class MessageRepository:
    async def list_for_conversation(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> list[Message] | None:
        """What the user and the assistant said, oldest first, in a general conversation or a
        training transcript. Tool results stay out. None when the conversation is not the user's."""
        owner = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if owner is None:
            return None
        result = await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.role != MessageRole.TOOL)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        return list(result)
