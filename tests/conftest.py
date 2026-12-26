import os

# The app offers three languages for now; the tests still exercise the whole table.


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _closed_microphone_unless_parallel(request, monkeypatch):
    """Update GL: one device keeps listening while a translation plays (PARALLEL_LISTEN). The older tests describe the closed microphone, so it is
    switched off for them; tests with "parallel" in their name run with the real default."""
    if "parallel" not in request.node.name:
        import conversation

        monkeypatch.setattr(conversation, "PARALLEL_LISTEN", False)
