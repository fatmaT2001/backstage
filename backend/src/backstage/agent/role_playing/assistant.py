"""The Role-playing Agent on a call: Gemini Live plays the partner, speech to speech, through
LiveKit Inference.

Every line is saved into the session's conversation as it is said. The partner gets a private note
with the time left every three minutes, is told to wrap up with one minute left, and at the limit
the call closes. However the call ends, the session is closed, and if the user spoke, the
Evaluation Agent writes its report.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from livekit.agents import (
    Agent,
    AgentSession,
    ConversationItemAddedEvent,
    ErrorEvent,
    JobContext,
    inference,
)
from livekit.agents.beta.tools import EndCallTool

from backstage.agent.evaluation.report import write_report
from backstage.agent.role_playing.prompt import build_prompt
from backstage.agent.role_playing.voices import pick_voice
from backstage.config import settings
from backstage.data.models import ConversationType, MessageModality, MessageRole, SessionStatus
from backstage.data.repositories.messages import MessageRepository
from backstage.data.repositories.training_agents import TrainingAgentRepository
from backstage.data.repositories.training_sessions import (
    SESSION_TIME_LIMIT,
    TrainingSessionRepository,
)
from backstage.data.session import SessionFactory
from backstage.errors import is_rate_limited
from backstage.voice import VoiceJob

logger = logging.getLogger("backstage.role_playing")

message_repository = MessageRepository()
training_agent_repository = TrainingAgentRepository()
training_session_repository = TrainingSessionRepository()

TIME_NOTE_EVERY = 3 * 60
WRAP_UP_BEFORE = timedelta(minutes=1)
OPENING = "Begin the opening: greet the user in character, in one short line."
TIME_NOTE = (
    "Private note from the system: about {minutes} minutes of the call are left. Do not answer or "
    "mention this note. Carry on with the conversation."
)
WRAP_UP = "One minute is left. Give the user a heads-up in character, then close."
END_WHEN = (
    "Only after the close: the topic is settled or time is nearly up, you told the user you are "
    "wrapping up, you have said what happens next, and the user has had room for a last word."
)
GOODBYE = "Thank the user and say goodbye in character, in one short line."


def seconds_until(moment: datetime) -> float:
    return max(0.0, (moment - datetime.now(UTC)).total_seconds())


class RolePlayingAgent(Agent):
    def __init__(self, instructions: str, ends_at: datetime) -> None:
        end_call = EndCallTool(
            extra_description=END_WHEN, end_instructions=GOODBYE, ignore_on_enter=True
        )
        super().__init__(instructions=instructions, tools=end_call.tools)
        self.ends_at = ends_at
        self.clock: asyncio.Task | None = None
        self.time_notes: asyncio.Task | None = None

    async def on_enter(self) -> None:
        self.clock = asyncio.create_task(self.keep_time())
        self.time_notes = asyncio.create_task(self.tell_time_left())
        self.session.generate_reply(instructions=OPENING)

    async def keep_time(self) -> None:
        """Tells the partner to wrap up with one minute left, and closes the call at the limit."""
        await asyncio.sleep(seconds_until(self.ends_at - WRAP_UP_BEFORE))
        self.session.generate_reply(instructions=WRAP_UP)
        await asyncio.sleep(seconds_until(self.ends_at))
        self.session.shutdown()

    async def tell_time_left(self) -> None:
        """Tells the partner the time left, twice, without asking it to speak."""
        for _ in range(2):
            await asyncio.sleep(TIME_NOTE_EVERY)
            # Updating the context mid-turn can delete the line being said.
            await self.session.wait_for_idle()
            minutes = round(seconds_until(self.ends_at) / 60)
            chat_ctx = self.chat_ctx.copy()
            chat_ctx.add_message(role="system", content=TIME_NOTE.format(minutes=minutes))
            await self.update_chat_ctx(chat_ctx)
            logger.info("[role play] time note sent: %s minutes left", minutes)


async def build_session(
    ctx: JobContext, job: VoiceJob, refresh: Callable[[], Awaitable[None]]
) -> tuple[AgentSession, RolePlayingAgent]:
    async with SessionFactory() as db:
        training_session = await training_session_repository.get_for_conversation(
            db, job.conversation_id, job.user_id
        )
        if training_session is None or training_session.status != SessionStatus.ACTIVE:
            raise LookupError("No active session for this conversation")
        partner = await training_agent_repository.get_owned(
            db, training_session.agent_id, job.user_id
        )
        if partner is None:
            raise LookupError("Unknown agent")

    agent = RolePlayingAgent(
        build_prompt(partner), training_session.started_at + SESSION_TIME_LIMIT
    )
    session = AgentSession(
        llm=inference.RealtimeModel(
            model=settings.role_play_model,
            voice=pick_voice(partner),
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
        ),
    )

    @session.on("error")
    def _on_error(event: ErrorEvent) -> None:
        kind = "rate limited" if is_rate_limited(event.error) else "failed"
        logger.error("[role play] %s %s: %s", type(event.source).__name__, kind, event.error)

    save_lock = asyncio.Lock()
    saves: set[asyncio.Task] = set()

    async def save(role: MessageRole, content: str) -> None:
        async with save_lock, SessionFactory() as db:
            await message_repository.create(
                db,
                job.conversation_id,
                job.user_id,
                role,
                MessageModality.VOICE,
                content,
                conversation_type=ConversationType.ROLE_PLAYING,
            )

    @session.on("conversation_item_added")
    def _on_item(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if item.type == "message" and item.role in ("user", "assistant") and item.text_content:
            task = asyncio.create_task(save(MessageRole(item.role), item.text_content))
            saves.add(task)
            task.add_done_callback(saves.discard)

    async def finish(_reason: str) -> None:
        for task in (agent.clock, agent.time_notes):
            if task:
                task.cancel()
        await asyncio.gather(*saves, return_exceptions=True)
        async with SessionFactory() as db:
            await training_session_repository.end(db, training_session.id, job.user_id)
            lines = await message_repository.list_after(db, job.conversation_id, None)
        if not any(line.role == MessageRole.USER for line in lines):
            logger.info("[role play] the user said nothing, so the session gets no report")
            return
        try:
            report = await write_report(partner, [(line.role, line.content) for line in lines])
        except Exception:
            logger.exception("[evaluation] failed")
            return
        async with SessionFactory() as db:
            await training_session_repository.save_report(db, training_session.id, report)
        logger.info("[evaluation] report saved")

    ctx.add_shutdown_callback(finish)
    return session, agent
