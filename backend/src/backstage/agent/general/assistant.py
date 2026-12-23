"""Voice transport for the same persisted assistant turns as chat."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from uuid import UUID

from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    TurnHandlingOptions,
    UserStateChangedEvent,
    inference,
    llm,
)

from backstage.agent.general.chat import run_turn
from backstage.agent.general.history import save_reply
from backstage.agent.general.speech import make_stt
from backstage.config import settings
from backstage.voice import VoiceJob

logger = logging.getLogger(__name__)
ARABIC = re.compile(r"[\u0600-\u06ff]")

ANNOUNCEMENTS = {
    "list_agents": ("Let me check your agents.", "هراجع شخصيات التدريب عندك."),
    "manage_agents": ("I'll check your request now.", "هراجع طلبك دلوقتي."),
    "get_training_sessions": ("Let me check your sessions.", "هراجع جلسات التدريب."),
    "update_memory": ("Let me update your preferences.", "هحدّث تفضيلاتك."),
    "search_web": ("I'll look that up.", "هدوّر على المعلومة دي."),
}


class GeneralAssistant(Agent):
    def __init__(
        self, user_id: UUID, conversation_id: UUID, refresh: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(instructions="")
        self.user_id = user_id
        self.conversation_id = conversation_id
        self.refresh = refresh

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        text = (new_message.text_content or "").strip()
        if not text:
            raise llm.StopResponse()
        arabic = bool(ARABIC.search(text))
        session = self.session
        session.tts.update_options(language=settings.tts_arabic_language if arabic else "en")
        interrupted = False

        def on_state(event: UserStateChangedEvent) -> None:
            nonlocal interrupted
            if event.new_state == "speaking":
                interrupted = True

        def check_turn() -> None:
            if interrupted or session.user_state == "speaking":
                raise llm.StopResponse()

        async def before_tool(name: str) -> None:
            check_turn()
            phrases = ANNOUNCEMENTS.get(name, ("One moment.", "لحظة واحدة."))
            # Await only this new utterance. No parent LLM speech owns the turn.
            handle = session.say(
                phrases[int(arabic)], add_to_chat_ctx=False, allow_interruptions=True
            )
            try:
                await asyncio.wait_for(handle.wait_for_playout(), timeout=15)
            except (TimeoutError, asyncio.CancelledError):
                handle.interrupt()
                raise
            if handle.interrupted or handle.exception() is not None:
                raise llm.StopResponse()
            check_turn()

        session.on("user_state_changed", on_state)
        try:
            reply, steps = await run_turn(
                self.user_id, self.conversation_id, text, channel="voice", before_tool=before_tool
            )
            check_turn()
            if reply:
                session.tts.update_options(
                    language=settings.tts_arabic_language if ARABIC.search(reply) else "en"
                )
                handle = session.say(reply, allow_interruptions=True)
                await handle.wait_for_playout()
                if handle.exception() is not None:
                    raise llm.StopResponse()
                # LiveKit attaches the synchronized, possibly truncated transcript to
                # this speech's handle. Never persist the unplayed model draft.
                for item in handle.chat_items:
                    if item.type != "message" or item.role != "assistant":
                        continue
                    spoken = (item.text_content or "").strip()
                    if not spoken:
                        continue
                    complete = (
                        not interrupted
                        and not handle.interrupted
                        and not item.interrupted
                        and spoken == reply.strip()
                    )
                    if not complete:
                        steps = [step for step in steps if "confirmation_required" not in step]
                    await save_reply(self.user_id, self.conversation_id, "voice", spoken, steps)
        except llm.StopResponse:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the call open without disclosing provider details
            logger.error("Voice turn failed (%s)", type(exc).__name__)
            check_turn()
            session.say("ممكن تقولي تاني؟" if arabic else "Sorry, could you say that again?")
        finally:
            session.off("user_state_changed", on_state)
            try:
                await asyncio.wait_for(self.refresh(), timeout=2)
            except Exception as exc:  # noqa: BLE001 - keep the call open without disclosing provider details
                logger.warning("Page refresh failed (%s)", type(exc).__name__)
        # Suppress the default reply. This hook already owns the response.
        raise llm.StopResponse()


def build_session(
    ctx: JobContext, job: VoiceJob, refresh: Callable[[], Awaitable[None]]
) -> tuple[AgentSession, Agent]:
    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=make_stt(),
        tts=inference.TTS(
            model=settings.tts_model,
            voice=settings.tts_voice,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
        ),
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(
                api_key=settings.livekit_api_key, api_secret=settings.livekit_api_secret
            ),
            preemptive_generation={"enabled": False},
        ),
    )
    return session, GeneralAssistant(job.user_id, job.conversation_id, refresh)
