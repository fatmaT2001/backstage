from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import (
    Conversation,
    ConversationType,
    Message,
    MessageModality,
    MessageRole,
)


class MessageRepository:
    async def list_for_conversation(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> list[Message] | None:
        """Every message, oldest first, in a general conversation or a training transcript. None
        when the conversation is not the user's."""
        owner = await session.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
        if owner is None:
            return None
        result = await session.scalars(
            select(Message)
            # Cards come from each reply's steps, so tool rows are left out.
            .where(Message.conversation_id == conversation_id, Message.role != MessageRole.TOOL)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        return list(result)

    async def list_after(
        self, session: AsyncSession, conversation_id: UUID, after: datetime | None
    ) -> list[Message]:
        """The messages newer than `after`, or all of them when it is None, oldest first."""
        query = select(Message).where(
            Message.conversation_id == conversation_id, Message.role != MessageRole.TOOL
        )
        if after is not None:
            query = query.where(Message.created_at > after)
        result = await session.scalars(query.order_by(Message.created_at.asc(), Message.id.asc()))
        return list(result)

    async def create(
        self,
        session: AsyncSession,
        conversation_id: UUID,
        user_id: UUID,
        role: MessageRole,
        modality: MessageModality,
        content: str,
        steps: list[dict] | None = None,
        *,
        conversation_type: ConversationType = ConversationType.GENERAL,
    ) -> Message | None:
        """Saves a message in the user's conversation of that type. None when it is not theirs."""
        conversation = await session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
                Conversation.type == conversation_type,
            )
        )
        if conversation is None:
            return None
        message = Message(
            conversation_id=conversation_id,
            role=role,
            modality=modality,
            content=content,
            tool_calls=steps or [],
        )
        session.add(message)
        conversation.updated_at = func.now()
        await session.commit()
        await session.refresh(message)
        return message
