"""Builds the whole pipeline of a call for several engines, modes and languages (nothing connects): a wiring mistake shows up here, not in a live call."""
import asyncio
from types import SimpleNamespace as NS

import pytest
from pipecat.processors.frame_processor import FrameProcessor

import bot


class _P(FrameProcessor):
    pass


class _Transport:
    def __init__(self):
        self._i, self._o = _P(), _P()

    def input(self):
        return self._i

    def output(self):
        return self._o

    def event_handler(self, name):
        return lambda f: f


class _Runner:
    def __init__(self, *a, **k):
        pass

    async def run(self, task):
        return


CASES = [
    ("standard", None, "pair", "en", "hi"),
    ("standard", None, "room", "te", "en"),
    ("standard", None, "solo", "en", "hi"),
    ("standard", None, "solo", "te", "en"),
    ("standard", None, "solo", "ta", "fr"),
    ("standard", None, "pair", "ta", "fr"),
    ("standard", None, "room", "zu", "sw"),
    ("direct", "gemini", "pair", "en", "hi"),
    ("direct", "openai", "pair", "en", "te"),
    ("direct", "openai", "room", "hi", "ur"),
]


@pytest.mark.parametrize("engine,provider,mode,source,target", CASES)
def test_a_call_can_be_built(monkeypatch, engine, provider, mode, source, target):
    for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "DEEPGRAM_API_KEY", "SARVAM_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setenv(key, "FAKE-TEST-VALUE")
    monkeypatch.setattr(bot, "WorkerRunner", _Runner)
    body = {"engine": engine, "live_provider": provider, "mode": mode, "source": source, "target": target}
    asyncio.run(bot.run_bot(_Transport(), NS(body=body, handle_sigint=False, runner_type="webrtc")))


@pytest.mark.parametrize("mode", ["solo", "room", "pair"])
def test_a_call_with_more_languages_on_can_be_built(monkeypatch, mode):
    for key in ("GEMINI_API_KEY", "DEEPGRAM_API_KEY", "SARVAM_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setenv(key, "FAKE-TEST-VALUE")
    monkeypatch.setattr(bot, "WorkerRunner", _Runner)
    body = {"engine": "standard", "mode": mode, "source": "en", "target": "hi", "multi": True}
    asyncio.run(bot.run_bot(_Transport(), NS(body=body, handle_sigint=False, runner_type="webrtc")))
