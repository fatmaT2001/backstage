"""The General Assistant on a call, in LiveKit's pattern for LangChain agents: LiveKit's chat context
holds the call's conversation, and the agent (graph.py) answers each turn from it.

The call starts from the conversation's summary and saved messages, and every message is saved as
it is committed, so typed chat and later calls pick up where the call ended.
"""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from livekit.agents import (
    Agent,
    AgentSession,
    ChatContext,
    ConversationItemAddedEvent,
    ErrorEvent,
    JobContext,
    TurnHandlingOptions,
    UserInputTranscribedEvent,
    inference,
    llm,
)
from livekit.plugins import langchain

from backstage.agent.general.card import agent_card, proposed_agent
from backstage.agent.general.consent import asked_to_delete, stream_answer, without_question
from backstage.agent.general.context import GeneralContext
from backstage.agent.general.graph import get_graph, to_messages
from backstage.agent.general.speech import make_stt
from backstage.agent.general.summary import SUMMARIZE_AFTER, summarize_old_messages
from backstage.config import settings
from backstage.data.models import MessageModality, MessageRole
from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.repositories.messages import MessageRepository
from backstage.data.session import SessionFactory
from backstage.errors import Failure, failure_of, is_rate_limited
from backstage.voice import VoiceJob

logger = logging.getLogger("backstage.voice")

conversation_repository = ConversationRepository()
message_repository = MessageRepository()

ARABIC = re.compile(r"[\u0600-\u06ff]")

SORRY = {
    Failure.RATE_LIMITED: (
        "I'm getting a lot of requests right now. Give me a minute, then ask me again.",
        "عندي طلبات كتير دلوقتي. استنى دقيقة وقولي تاني.",
    ),
    Failure.FAILED: (
        "Sorry, something went wrong on my side. Could you say that again?",
        "معلش، حصلت مشكلة عندي. ممكن تقولي تاني؟",
    ),
}

CHANGES = {"manage_agents", "update_memory"}


def speech_language(text: str) -> str:
    return settings.tts_arabic_language if ARABIC.search(text) else "en"


class GeneralAgent(Agent):
    def __init__(
        self,
        context: GeneralContext,
        summary: str,
        chat_ctx: ChatContext,
        steps: dict[str, list[dict]],
        show_tool: Callable[[str], Awaitable[None]],
        refresh: Callable[[], Awaitable[None]],
        show_card: Callable[[dict], Awaitable[None]] | None = None,
    ) -> None:
        super().__init__(
            instructions="",
            chat_ctx=chat_ctx,
            llm=langchain.LLMAdapter(graph=get_graph(), context=context),
        )
        self.context = context
        self.summary = summary
        self.summarized = 0
        self.steps = steps
        self.last_steps: list[dict] = []
        self.show_tool = show_tool
        self.refresh = refresh
        self.show_card = show_card
        self.typed: list[str] = []

    async def handle_text(self, text: str) -> None:
        """A message typed during the call, answered like a spoken one."""
        self.typed.append(text)
        self.session.tts.update_options(language=speech_language(text))
        await self.session.interrupt()
        self.session.generate_reply(user_input=text)

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list, model_settings: Any
    ) -> AsyncIterator[str]:
        items = [
            item
            for item in chat_ctx.messages()
            if item.role in ("user", "assistant") and item.text_content
        ][self.summarized :]
        if not items:
            return
        messages = [
            message
            for item in items
            for message in to_messages(item.role, item.text_content, self.steps.get(item.id, []))
        ]
        asked = plan = None
        if len(items) > 1 and items[-2].role == "assistant":
            previous = self.steps.get(items[-2].id, [])
            asked, plan = asked_to_delete(previous), proposed_agent(previous)
        self.last_steps = []
        spoke = False
        try:
            async for event in stream_answer(messages, self.summary, self.context, asked, plan):
                if event["type"] == "text":
                    spoke = True
                    yield event["text"]
                elif event["type"] == "tool_start":
                    await self.show_tool(event["name"])
                elif event["type"] == "tool_end":
                    await self.show_tool("")
                    if event["ok"] and event["name"] in CHANGES:
                        await self.refresh()
                elif event["type"] == "steps":
                    self.last_steps = event["steps"]
                    card = agent_card(event["steps"])
                    if card and self.show_card:
                        await self.show_card(card)
        except Exception as error:
            failure = failure_of(error)
            if failure is Failure.RATE_LIMITED:
                logger.warning("[voice] every model is rate limited: %s", error)
            else:
                logger.exception("[voice] answer failed")
            if not spoke:
                yield SORRY[failure][int(bool(ARABIC.search(items[-1].text_content)))]


async def build_session(
    ctx: JobContext, job: VoiceJob, refresh: Callable[[], Awaitable[None]]
) -> tuple[AgentSession, GeneralAgent]:
    async with SessionFactory() as db:
        conversation = await conversation_repository.get_general(
            db, job.conversation_id, job.user_id
        )
        if conversation is None:
            raise LookupError("Unknown conversation")
        rows = await message_repository.list_after(
            db, job.conversation_id, conversation.summarized_until
        )
        summary = conversation.summary
    chat_ctx = ChatContext.empty()
    steps = {}
    for row in rows:
        steps[chat_ctx.add_message(role=str(row.role), content=row.content).id] = row.tool_calls

    async def show_tool(name: str) -> None:
        try:
            await ctx.room.local_participant.publish_data(
                name.encode(), topic="tool", reliable=True
            )
        except Exception:
            logger.exception("[voice] tool status message failed")

    async def show_card(card: dict) -> None:
        try:
            await ctx.room.local_participant.publish_data(
                json.dumps(card, ensure_ascii=False).encode(), topic="backstage.card", reliable=True
            )
        except Exception:
            logger.exception("[voice] card message failed")

    async def changed() -> None:
        try:
            await refresh()
        except Exception:
            logger.exception("[voice] refresh message failed")

    agent = GeneralAgent(
        GeneralContext(job.user_id, job.conversation_id, channel="voice"),
        summary,
        chat_ctx,
        steps,
        show_tool,
        changed,
        show_card,
    )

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

    @session.on("error")
    def _on_error(event: ErrorEvent) -> None:
        kind = "rate limited" if is_rate_limited(event.error) else "failed"
        logger.error("[voice] %s %s: %s", type(event.source).__name__, kind, event.error)

    @session.on("user_input_transcribed")
    def _on_transcript(event: UserInputTranscribedEvent) -> None:
        if event.is_final:
            session.tts.update_options(language=speech_language(event.transcript))

    save_lock = asyncio.Lock()
    saves: set[asyncio.Task] = set()

    async def save(
        role: MessageRole, modality: MessageModality, content: str, steps: list[dict]
    ) -> None:
        async with save_lock, SessionFactory() as db:
            await message_repository.create(
                db, job.conversation_id, job.user_id, role, modality, content, steps
            )

    unsummarized = len(rows)
    folding: asyncio.Task | None = None

    async def fold() -> None:
        nonlocal unsummarized
        await asyncio.gather(*saves, return_exceptions=True)
        folded = await summarize_old_messages(job.conversation_id)
        if folded:
            agent.summary, count = folded
            agent.summarized += count
            unsummarized -= count

    @session.on("conversation_item_added")
    def _on_item(event: ConversationItemAddedEvent) -> None:
        nonlocal unsummarized, folding
        item = event.item
        if item.type == "message" and item.role in ("user", "assistant") and item.text_content:
            steps = []
            modality = MessageModality.VOICE
            if item.role == "assistant":
                steps, agent.last_steps = agent.last_steps, []
                if item.interrupted:
                    steps = without_question(steps)
                agent.steps[item.id] = steps
            elif item.text_content in agent.typed:
                agent.typed.remove(item.text_content)
                modality = MessageModality.TEXT
            task = asyncio.create_task(
                save(MessageRole(item.role), modality, item.text_content, steps)
            )
            saves.add(task)
            task.add_done_callback(saves.discard)
            unsummarized += 1
            running = folding is not None and not folding.done()
            if item.role == "assistant" and unsummarized > SUMMARIZE_AFTER and not running:
                folding = asyncio.create_task(fold())

    async def finish(_reason: str) -> None:
        if folding:
            await asyncio.gather(folding, return_exceptions=True)
        await asyncio.gather(*saves, return_exceptions=True)
        await summarize_old_messages(job.conversation_id)

    ctx.add_shutdown_callback(finish)
    return session, agent
