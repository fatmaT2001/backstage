"""Run by test_telemetry.py in its own process. One call's spans, as LiveKit names them: they go to
LangSmith with their text, and nothing goes to Grafana."""

from receiver import grafana, langsmith_calls

# isort: split
from livekit.agents.telemetry import tracer
from opentelemetry import trace

from backstage import worker

worker.trace_calls()
with (
    tracer.start_as_current_span("job_entrypoint"),
    tracer.start_as_current_span("agent_session"),
    tracer.start_as_current_span("agent_turn") as turn,
):
    turn.set_attribute("lk.pii.user_input", "a private question")
    turn.set_attribute("lk.pii.response.text", "a private answer")
trace.get_tracer_provider().shutdown()

assert not grafana, grafana
assert len(langsmith_calls) == 3, langsmith_calls
for text in ("a private question", "a private answer"):
    assert text in str(langsmith_calls), text
