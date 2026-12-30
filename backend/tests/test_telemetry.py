"""Each request's trace and logs leave before the request ends, because Vercel can freeze the process."""

import json
import subprocess
import sys
from pathlib import Path


def test_every_request_is_exported_as_it_ends():
    run = subprocess.run(
        [sys.executable, Path(__file__).with_name("traced_app.py")],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout.splitlines()[-1]) == {
        "me": ["GET /api/me"],
        "broken": ["GET /api/broken"],
        "streamed": ["GET /api/streamed"],
        # Nothing listens on the database's port, so only the attempt to connect shows.
        "queried": ["connect", "GET /api/queried"],
        "asked": ["chat fake", "invoke_agent", "GET /api/asked"],
        "health": [],
        "logs": ["GET /api/broken failed", "GET /api/queried failed"],
    }
