from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import User


class UserRepository:
    async def get_by_id(self, session: AsyncSession, user_id: UUID) -> User | None:
        return await session.get(User, user_id)

    async def update_memory(self, session: AsyncSession, user_id: UUID, memory: str) -> User | None:
        user = await session.get(User, user_id)
        if user is None:
            return None
        user.long_term_memory = memory
        await session.commit()
        return user

    async def clear_memory(self, session: AsyncSession, user_id: UUID) -> User | None:
        return await self.update_memory(session, user_id, "")
