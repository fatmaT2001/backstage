from datetime import timedelta
from uuid import UUID

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import (
    Conversation,
    ConversationType,
    SessionStatus,
    TrainingAgent,
    TrainingSession,
)

# The database checks both limits too.
SESSION_TIME_LIMIT = timedelta(minutes=10)
SESSIONS_PER_AGENT = 5


def owned_session_query(training_session_id: UUID, user_id: UUID) -> Select:
    return (
        select(TrainingSession)
        .join(TrainingAgent, TrainingAgent.id == TrainingSession.agent_id)
        .where(TrainingSession.id == training_session_id, TrainingAgent.user_id == user_id)
    )


class TrainingSessionRepository:
    async def close_expired(self, session: AsyncSession, user_id: UUID) -> None:
        """Closes the user's sessions still active past the time limit, at the limit. Nothing
        watches the clock between requests on Vercel, so every read does this first."""
        await session.execute(
            update(TrainingSession)
            .where(
                TrainingSession.status == SessionStatus.ACTIVE,
                TrainingSession.started_at <= func.now() - SESSION_TIME_LIMIT,
                TrainingSession.agent_id.in_(
                    select(TrainingAgent.id).where(TrainingAgent.user_id == user_id)
                ),
            )
            .values(
                status=SessionStatus.COMPLETED,
                ended_at=TrainingSession.started_at + SESSION_TIME_LIMIT,
            )
            .execution_options(synchronize_session=False)
        )
        await session.commit()

    async def list_for_agent(
        self, session: AsyncSession, agent: TrainingAgent
    ) -> list[TrainingSession]:
        await self.close_expired(session, agent.user_id)
        result = await session.scalars(
            select(TrainingSession)
            .where(TrainingSession.agent_id == agent.id)
            .order_by(TrainingSession.started_at.desc(), TrainingSession.id.desc())
        )
        return list(result)

    async def get_owned(
        self, session: AsyncSession, training_session_id: UUID, user_id: UUID
    ) -> TrainingSession | None:
        await self.close_expired(session, user_id)
        return await session.scalar(owned_session_query(training_session_id, user_id))

    async def start(self, session: AsyncSession, agent: TrainingAgent) -> TrainingSession | None:
        """Starts a session in the agent's first free slot, together with its role-playing
        conversation, in one transaction. None when all five slots are taken."""
        # Two starts at once take turns on this lock, so they never pick the same slot.
        await session.execute(
            select(TrainingAgent.id).where(TrainingAgent.id == agent.id).with_for_update()
        )
        used_slots = set(
            await session.scalars(
                select(TrainingSession.slot).where(TrainingSession.agent_id == agent.id)
            )
        )
        free_slots = [slot for slot in range(1, SESSIONS_PER_AGENT + 1) if slot not in used_slots]
        if not free_slots:
            await session.rollback()
            return None
        slot = free_slots[0]
        conversation = Conversation(
            user_id=agent.user_id,
            type=ConversationType.ROLE_PLAYING,
            title=f"Session {slot:02d}",
        )
        training_session = TrainingSession(agent_id=agent.id, slot=slot, conversation=conversation)
        session.add(training_session)
        await session.commit()
        await session.refresh(training_session)
        return training_session

    async def end(
        self, session: AsyncSession, training_session_id: UUID, user_id: UUID
    ) -> TrainingSession | None:
        """Ends an active session now, or at the time limit if that has passed. A closed session
        comes back unchanged, so ending it twice does nothing more."""
        training_session = await session.scalar(
            owned_session_query(training_session_id, user_id).with_for_update(of=TrainingSession)
        )
        if training_session is None:
            return None
        if training_session.status == SessionStatus.ACTIVE:
            training_session.status = SessionStatus.COMPLETED
            # The database clock, the same one that set started_at.
            training_session.ended_at = func.least(
                func.now(), TrainingSession.started_at + SESSION_TIME_LIMIT
            )
            await session.commit()
            await session.refresh(training_session)
        return training_session
