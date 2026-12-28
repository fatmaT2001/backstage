from datetime import timedelta
from uuid import UUID

from sqlalchemy import Case, Row, Select, case, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backstage.data.models import (
    Conversation,
    ConversationType,
    Message,
    MessageRole,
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


def closed_status() -> Case:
    """Completed when the user said something in the session, else abandoned: no report, and
    the slot stays used."""
    user_spoke = exists().where(
        Message.conversation_id == TrainingSession.conversation_id,
        Message.role == MessageRole.USER,
    )
    return case((user_spoke, SessionStatus.COMPLETED.value), else_=SessionStatus.ABANDONED.value)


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
                status=closed_status(),
                ended_at=TrainingSession.started_at + SESSION_TIME_LIMIT,
            )
            .execution_options(synchronize_session=False)
        )
        await session.commit()

    async def list_summaries(self, session: AsyncSession, agent: TrainingAgent) -> list[Row]:
        """The agent's sessions as its page lists them, newest first: the score, not the report."""
        await self.close_expired(session, agent.user_id)
        rows = await session.execute(
            select(
                TrainingSession.id,
                Conversation.title,
                TrainingSession.status,
                TrainingSession.started_at,
                TrainingSession.ended_at,
                TrainingSession.duration_seconds,
                TrainingSession.report.is_not(None).label("has_report"),
                TrainingSession.report["overall_score"].as_integer().label("overall_score"),
            )
            .join(Conversation, Conversation.id == TrainingSession.conversation_id)
            .where(TrainingSession.agent_id == agent.id)
            .order_by(TrainingSession.started_at.desc(), TrainingSession.id.desc())
        )
        return list(rows)

    async def list_for_user(
        self,
        session: AsyncSession,
        user_id: UUID,
        agent_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[tuple[TrainingSession, str]]:
        """The user's newest sessions, each with its agent's name, for one agent or all of them."""
        query = (
            select(TrainingSession, TrainingAgent.name)
            .join(TrainingAgent, TrainingAgent.id == TrainingSession.agent_id)
            .where(TrainingAgent.user_id == user_id)
        )
        if agent_id is not None:
            query = query.where(TrainingAgent.id == agent_id)
        rows = await session.execute(
            query.order_by(TrainingSession.started_at.desc(), TrainingSession.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def get_with_agent(
        self, session: AsyncSession, training_session_id: UUID, user_id: UUID
    ) -> tuple[TrainingSession, TrainingAgent] | None:
        await self.close_expired(session, user_id)
        rows = await session.execute(
            owned_session_query(training_session_id, user_id).add_columns(TrainingAgent)
        )
        row = rows.one_or_none()
        return (row[0], row[1]) if row else None

    async def get_for_conversation(
        self, session: AsyncSession, conversation_id: UUID, user_id: UUID
    ) -> TrainingSession | None:
        """The user's session that a role-playing conversation belongs to."""
        await self.close_expired(session, user_id)
        return await session.scalar(
            select(TrainingSession)
            .join(TrainingAgent, TrainingAgent.id == TrainingSession.agent_id)
            .where(
                TrainingSession.conversation_id == conversation_id,
                TrainingAgent.user_id == user_id,
            )
        )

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
        comes back unchanged, so ending it twice does nothing more. The voice worker and the
        page both end it, whichever comes first."""
        training_session = await session.scalar(
            owned_session_query(training_session_id, user_id).with_for_update(of=TrainingSession)
        )
        if training_session is None:
            return None
        if training_session.status == SessionStatus.ACTIVE:
            training_session.status = closed_status()
            # The database clock, the same one that set started_at.
            training_session.ended_at = func.least(
                func.now(), TrainingSession.started_at + SESSION_TIME_LIMIT
            )
            await session.commit()
            await session.refresh(training_session)
        return training_session

    async def list_completed_without_report(
        self, session: AsyncSession
    ) -> list[tuple[TrainingSession, TrainingAgent]]:
        """Every user's completed sessions that have no report, each with its agent, oldest
        first."""
        result = await session.execute(
            select(TrainingSession, TrainingAgent)
            .join(TrainingAgent, TrainingAgent.id == TrainingSession.agent_id)
            .where(
                TrainingSession.status == SessionStatus.COMPLETED,
                TrainingSession.report.is_(None),
            )
            .order_by(TrainingSession.started_at)
        )
        return [(training_session, agent) for training_session, agent in result]

    async def save_report(
        self, session: AsyncSession, training_session_id: UUID, report: dict
    ) -> None:
        """Saves the Evaluation Agent's report. Only a session where the user spoke gets one, so
        it is completed, even when the page ended it before the last line was saved."""
        training_session = await session.get(TrainingSession, training_session_id)
        if training_session is None:
            return
        training_session.status = SessionStatus.COMPLETED
        training_session.report = report
        await session.commit()
