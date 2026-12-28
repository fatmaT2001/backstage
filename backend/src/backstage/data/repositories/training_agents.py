from uuid import UUID

from sqlalchemy import Row, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import TrainingAgent, TrainingSession


class TrainingAgentRepository:
    async def list_for_user(self, session: AsyncSession, user_id: UUID) -> list[TrainingAgent]:
        result = await session.scalars(
            select(TrainingAgent)
            .where(TrainingAgent.user_id == user_id)
            .order_by(TrainingAgent.created_at.asc(), TrainingAgent.id.asc())
        )
        return list(result)

    async def list_with_progress(self, session: AsyncSession, user_id: UUID) -> list[Row]:
        """What the agents list shows: each agent with its number of sessions and best score."""
        rows = await session.execute(
            select(
                TrainingAgent.id,
                TrainingAgent.name,
                TrainingAgent.role,
                TrainingAgent.scenario,
                TrainingAgent.difficulty,
                TrainingAgent.avatar,
                func.count(TrainingSession.id).label("session_count"),
                func.max(TrainingSession.report["overall_score"].as_integer()).label("best_score"),
            )
            .outerjoin(TrainingSession, TrainingSession.agent_id == TrainingAgent.id)
            .where(TrainingAgent.user_id == user_id)
            .group_by(TrainingAgent.id)
            .order_by(TrainingAgent.created_at.asc(), TrainingAgent.id.asc())
        )
        return list(rows)

    async def create(
        self, session: AsyncSession, user_id: UUID, fields: dict
    ) -> TrainingAgent | None:
        """Saves the agent in the user's first free slot. None when all five are taken."""
        # Each successful insert reserves the slot atomically, even across simultaneous turns.
        statement = (
            insert(TrainingAgent)
            .values(user_id=user_id, **fields)
            .on_conflict_do_nothing(index_elements=["user_id", "slot"])
            .returning(TrainingAgent)
        )
        for slot in range(1, 6):
            created = await session.scalar(statement.values(slot=slot))
            if created is not None:
                await session.commit()
                return created
        return None

    async def update(
        self, session: AsyncSession, agent_id: UUID, user_id: UUID, changes: dict
    ) -> TrainingAgent | None:
        """Changes only the given fields of the user's agent. None when it is not theirs."""
        agent = await session.scalar(
            update(TrainingAgent)
            .where(TrainingAgent.id == agent_id, TrainingAgent.user_id == user_id)
            .values(**changes)
            .returning(TrainingAgent)
        )
        await session.commit()
        return agent

    async def get_owned(
        self, session: AsyncSession, agent_id: UUID, user_id: UUID
    ) -> TrainingAgent | None:
        return await session.scalar(
            select(TrainingAgent).where(
                TrainingAgent.id == agent_id, TrainingAgent.user_id == user_id
            )
        )

    async def delete(
        self, session: AsyncSession, agent_id: UUID, user_id: UUID
    ) -> TrainingAgent | None:
        """Deletes the agent and returns it. The database deletes its sessions, reports and
        transcripts. None when it is not the user's."""
        agent = await self.get_owned(session, agent_id, user_id)
        if agent is None:
            return None
        await session.delete(agent)
        await session.commit()
        return agent
