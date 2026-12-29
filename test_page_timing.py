"""The page's reconnect schedule (frontend/src/timing.js) must keep trying about as long as the server keeps the person's seat."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import conversation

JS = Path(__file__).resolve().parent.parent / "frontend" / "src" / "timing.js"


def schedule():
    code = f'import("{JS.as_posix()}").then(m=>{{const a=[];for(let i=1;i<=m.MAX_RETRIES;i++)a.push(m.retryDelayMs(i)/1000);console.log(JSON.stringify(a))}})'
    return json.loads(subprocess.check_output(["node", "-e", code], text=True))


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_page_keeps_trying_as_long_as_the_server_keeps_the_seat():
    waits = schedule()
    assert waits[0] <= 1.0  # a short blip is usually over within a second: try again quickly
    assert all(b >= a for a, b in zip(waits, waits[1:]))  # never faster after a failure
    assert max(waits) <= 30.0  # the usual ceiling
    assert abs(sum(waits) - conversation.REJOIN_SECS) <= 5.0  # 181 s against the server's 180 s
