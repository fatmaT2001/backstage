from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import func, select

from backstage.data.models import Message
from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.session import SessionFactory


async def load_turn(user_id: UUID, conversation_id: UUID, text: str, channel: str):
    async with SessionFactory() as db:
        thread = await ConversationRepository().get_general(db, conversation_id, user_id)
        if thread is None:
            raise LookupError("Unknown conversation")

        previous = list(
            await db.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.role.in_(["user", "assistant"]),
                )
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(24)
            )
        )
        messages: list[BaseMessage] = []
        pending = None
        if previous and previous[0].role == "assistant":
            pending = next(
                (
                    item["confirmation_required"]
                    for item in previous[0].tool_calls
                    if item.get("confirmation_required")
                ),
                None,
            )
        for row in reversed(previous):
            messages.append((HumanMessage if row.role == "user" else AIMessage)(row.content[:3000]))
        if not previous and thread.title == "New conversation":
            thread.title = " ".join(text.split())[:80]
        thread.updated_at = func.now()
        db.add(
            Message(conversation_id=conversation_id, role="user", modality=channel, content=text)
        )
        await db.commit()
        messages.append(HumanMessage(text))
        return messages, thread.summary, pending


async def save_reply(user_id, conversation_id, channel, reply, steps):
    async with SessionFactory() as db:
        thread = await ConversationRepository().get_general(db, conversation_id, user_id)
        if thread is None:
            return
        thread.updated_at = func.now()
        db.add(
            Message(
                conversation_id=conversation_id,
                role="assistant",
                modality=channel,
                content=reply,
                tool_calls=steps,
            )
        )
        await db.commit()
