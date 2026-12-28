"""Each request's trace leaves before the request ends, because Vercel can freeze the process.
Conversation text goes to LangSmith and never to Grafana."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def run_script(name: str) -> str:
    run = subprocess.run(
        [sys.executable, Path(__file__).with_name(name)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_every_request_is_exported_as_it_ends():
    assert json.loads(run_script("traced_app.py").splitlines()[-1]) == {
        "me": ["GET /api/me"],
        "broken": ["GET /api/broken"],
        "streamed": ["GET /api/streamed"],
        # Nothing listens on the database's port, so only the attempt to connect shows.
        "queried": ["connect", "GET /api/queried"],
        "asked": ["chat fake", "invoke_agent", "GET /api/asked"],
        "health": [],
    }


def test_a_call_sends_its_text_to_langsmith_only():
    pytest.importorskip("livekit.agents", reason="requires the agent extra")
    run_script("traced_call.py")
