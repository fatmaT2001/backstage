"""Writes the report of every completed session that has none, for example after migration 008
cleared the old ones. It prints only session IDs and scores, never what was said.

Run once from backend/, against the database in .env:
    .venv/Scripts/python scripts/rewrite_reports.py
"""

import asyncio

from backstage.agent.evaluation.report import write_report
from backstage.data.repositories.messages import MessageRepository
from backstage.data.repositories.training_sessions import TrainingSessionRepository
from backstage.data.session import SessionFactory

message_repository = MessageRepository()
training_session_repository = TrainingSessionRepository()


async def main() -> None:
    async with SessionFactory() as db:
        waiting = await training_session_repository.list_completed_without_report(db)
    print(f"{len(waiting)} sessions need a report")

    written = 0
    for training_session, agent in waiting:
        async with SessionFactory() as db:
            lines = await message_repository.list_after(db, training_session.conversation_id, None)
        try:
            report = await write_report(agent, [(line.role, line.content) for line in lines])
        except Exception as error:  # noqa: BLE001 - one failed report shouldn't stop the rest
            print(f"{training_session.id}: failed, {type(error).__name__}")
            continue
        async with SessionFactory() as db:
            await training_session_repository.save_report(db, training_session.id, report)
        written += 1
        print(f"{training_session.id}: written, overall score {report['overall_score']}")

    print(f"Done: {written} of {len(waiting)} written")


if __name__ == "__main__":
    asyncio.run(main())
