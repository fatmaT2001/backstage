"""One LiveKit entry point for Backstage voice sessions."""

from functools import cache
from multiprocessing.util import Finalize

from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli, room_io
from livekit.plugins import krisp, silero
from opentelemetry import trace

from backstage.agent.general.assistant import build_session as general_session
from backstage.agent.role_playing.assistant import build_session as role_playing_session
from backstage.config import settings
from backstage.llms import CHAT, load_model
from backstage.telemetry import flush_langsmith
from backstage.voice import AGENT_NAME, VoiceJob

# Register each voice pipeline here when ready. Never substitute a different agent.
SESSION_BUILDERS = {"general": general_session, "role_playing": role_playing_session}
TRACE_NAMES = {"general": "general call", "role_playing": "role playing"}


@cache
def trace_calls() -> None:
    """Sends calls to LangSmith, with their text and without audio. Cached because on Windows
    every job runs in the same process."""
    if settings.langsmith_api_key:
        from langsmith.integrations.livekit import configure_livekit

        tracer = configure_livekit(
            api_key=settings.langsmith_api_key,
            project=settings.langsmith_project,
            recording_mode="none",
        )
        Finalize(None, tracer.shutdown, exitpriority=0)
        Finalize(None, flush_langsmith, exitpriority=0)


def prewarm(proc: JobProcess) -> None:
    trace_calls()
    for name in CHAT:
        load_model(name)
    proc.userdata["vad"] = silero.VAD.load()


server = AgentServer(
    ws_url=settings.livekit_url,
    api_key=settings.livekit_api_key,
    api_secret=settings.livekit_api_secret,
    shutdown_process_timeout=90,
)
server.setup_fnc = prewarm


@server.rtc_session(agent_name=AGENT_NAME)
async def dispatch(ctx: JobContext) -> None:
    job = VoiceJob.model_validate_json(ctx.job.metadata)
    build_session = SESSION_BUILDERS.get(job.agent_type)
    if build_session is None:
        raise ValueError(f"Voice flow unavailable: {job.agent_type}")
    # The current span is the call's top one, which LiveKit names job_entrypoint.
    trace.get_current_span().update_name(TRACE_NAMES[job.agent_type])

    async def refresh() -> None:
        await ctx.room.local_participant.publish_data(b"changed", topic="backstage.refresh")

    session, agent = await build_session(ctx, job, refresh)

    async def typed_turn(session: AgentSession, event: room_io.TextInputEvent) -> None:
        if event.participant and event.participant.identity == f"user-{job.user_id}":
            await agent.handle_text(event.text)

    await ctx.connect()
    await session.start(
        agent=agent,
        room=ctx.room,
        room_options=room_io.RoomOptions(
            participant_identity=f"user-{job.user_id}",
            text_input=(
                room_io.TextInputOptions(text_input_cb=typed_turn)
                if job.agent_type == "general"
                else False
            ),
            delete_room_on_close=True,
            audio_input=room_io.AudioInputOptions(noise_cancellation=krisp.voice_isolation()),
        ),
    )


if __name__ == "__main__":
    cli.run_app(server)
