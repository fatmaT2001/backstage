"""The conversation's running summary: old messages fold into it, so the agent gets the summary
plus the recent messages instead of the whole conversation."""

import logging
from uuid import UUID

from backstage.data.repositories.conversations import ConversationRepository
from backstage.data.repositories.messages import MessageRepository
from backstage.data.session import SessionFactory
from backstage.llms import TITLES_AND_SUMMARIES, with_backup

logger = logging.getLogger(__name__)

conversation_repository = ConversationRepository()
message_repository = MessageRepository()

SUMMARIZE_AFTER = 20
KEEP_RECENT = 10


async def summarize_old_messages(conversation_id: UUID) -> tuple[str, int] | None:
    """Folds the old messages into the summary. Returns the new summary and how many of the
    oldest messages it now covers, or None when nothing was folded."""
    async with SessionFactory() as db:
        conversation = await conversation_repository.get_by_id(db, conversation_id)
        if conversation is None:
            return None
        rows = await message_repository.list_after(
            db, conversation_id, conversation.summarized_until
        )
    if len(rows) <= SUMMARIZE_AFTER:
        return None
    old = rows[:-KEEP_RECENT]
    transcript = "\n".join(f"{row.role}: {row.content}" for row in old)
    try:
        response = await with_backup(TITLES_AND_SUMMARIES).ainvoke(
            "Update the running summary of a conversation between a user and Backstage, the "
            "assistant that creates practice partners for their real conversations. Keep what "
            "matters for continuing it: what they want to practice, partners created or "
            "deleted, decisions and open questions. Write a few short sentences in English.\n\n"
            f"Summary so far:\n{conversation.summary or 'None yet.'}\n\n"
            f"Newer messages:\n{transcript}",
            {"run_name": "summary"},
        )
    except Exception:
        logger.exception("[summary] failed")
        return None
    summary = response.text.strip()
    async with SessionFactory() as db:
        await conversation_repository.update_summary(
            db, conversation_id, summary, old[-1].created_at
        )
    logger.info("[summary] folded %d messages into the summary", len(old))
    return summary, len(old)
