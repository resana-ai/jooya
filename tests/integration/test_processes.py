"""Each process starts on its own: nothing it needs is only imported by another one."""

import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "jooya_api.main",
        "jooya_api.events.relay",
        "jooya_api.events.consumer",
        "jooya_chat.main",
        "jooya_agent.main",
        "jooya_agent.hunt.daily_hunt",
        "jooya_agent.reporting.weekly_digest",
        "jooya_apply.main",
        "jooya_apply.queue.veto_release_job",
        "jooya_browser.main",
    ],
)
def test_process_loads_alone(module):
    code = f"import sys; sys.path[:0] = {sys.path!r}; import {module}; "
    code += "from sqlalchemy.orm import configure_mappers; configure_mappers()"
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr[-500:]
