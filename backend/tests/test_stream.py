import asyncio

from backstage import main


async def collect(events):
    return [event async for event in events]


def test_quiet_run_gets_heartbeats(monkeypatch):
    monkeypatch.setattr(main, "HEARTBEAT_EVERY", 0.01)

    async def slow():
        await asyncio.sleep(0.05)
        yield {"type": "text", "text": "hi"}

    events = asyncio.run(collect(main.with_heartbeats(slow())))

    assert events[0] == {"type": "heartbeat"}
    assert events[-1] == {"type": "text", "text": "hi"}


def test_run_failure_reaches_the_caller():
    async def failing():
        yield {"type": "text", "text": "half"}
        raise RuntimeError("model down")

    async def run():
        received = []
        try:
            async for event in main.with_heartbeats(failing()):
                received.append(event)
        except RuntimeError as error:
            return received, str(error)

    assert asyncio.run(run()) == ([{"type": "text", "text": "half"}], "model down")
