from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import TrainingAgent


class TrainingAgentRepository:
    async def list_for_user(self, session: AsyncSession, user_id: UUID) -> list[TrainingAgent]:
        result = await session.scalars(
            select(TrainingAgent)
            .where(TrainingAgent.user_id == user_id)
            .order_by(TrainingAgent.created_at.asc(), TrainingAgent.id.asc())
        )
        return list(result)

    async def get_owned(
        self, session: AsyncSession, agent_id: UUID, user_id: UUID
    ) -> TrainingAgent | None:
        return await session.scalar(
            select(TrainingAgent).where(
                TrainingAgent.id == agent_id, TrainingAgent.user_id == user_id
            )
        )

    async def delete(self, session: AsyncSession, agent_id: UUID, user_id: UUID) -> bool:
        """Deletes the agent. The database deletes its sessions, reports and transcripts."""
        agent = await self.get_owned(session, agent_id, user_id)
        if agent is None:
            return False
        await session.delete(agent)
        await session.commit()
        return True
