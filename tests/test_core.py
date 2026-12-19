"""Offline unit tests (no network, no API keys): python -m pytest -q"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest

import bot
import edge_tts_service
import turn


def test_validate_accepts_supported_pairs():
    assert bot.validate_languages({"source": "hi", "target": "en"}) == ("hi", "en", "unspecified")
    assert bot.validate_languages({"source": "te", "target": "hi", "gender": "female"}) == ("te", "hi", "female")


@pytest.mark.parametrize(
    "data",
    [None, {}, {"source": "en", "target": "en"}, {"source": "xx", "target": "en"}, {"source": "en", "target": "fr"}],
)
def test_validate_rejects_bad_input(data):
    with pytest.raises(ValueError):
        bot.validate_languages(data)


def test_unknown_gender_is_ignored():
    assert bot.validate_languages({"source": "en", "target": "hi", "gender": "robot"})[2] == "unspecified"


def test_prompt_names_languages_and_gender():
    p = bot.build_prompt("en", "te", "female")
    assert "English" in p and "Telugu" in p and "female" in p
    assert "female" not in bot.build_prompt("en", "te")


def test_language_frames_cover_stt_llm_tts():
    kinds = [type(f).__name__ for f in bot.language_frames("hi", "te")]
    assert kinds == ["STTUpdateSettingsFrame", "LLMUpdateSettingsFrame", "TTSUpdateSettingsFrame"]


def test_voice_follows_language():
    svc = edge_tts_service.EdgeTTSService()
    for code, voice in [("te-IN", "te-IN-ShrutiNeural"), ("hi-IN", "hi-IN-SwaraNeural"), ("en-US", "en-US-AvaNeural")]:
        asyncio.run(svc._update_settings(edge_tts_service.EdgeTTSService.Settings(language=code)))
        assert svc._voice_for_current_language() == voice


def test_translation_is_stateless(monkeypatch):
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.frame_processor import FrameProcessor

    async def noop(self, frame, direction):
        return None

    monkeypatch.setattr(FrameProcessor, "process_frame", noop)

    ctx = LLMContext()
    ctx.set_messages(
        [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    )
    proc = bot.KeepOnlyLatestMessage()
    pushed = []

    async def fake_push(frame, direction=None):
        pushed.append(frame)

    monkeypatch.setattr(proc, "push_frame", fake_push)
    asyncio.run(proc.process_frame(LLMContextFrame(context=ctx), None))
    assert [m["content"] for m in ctx.messages] == ["c"]
    assert len(pushed) == 1


def test_turn_credentials_are_normalised():
    cf = {"iceServers": [
        {"urls": ["stun:stun.cloudflare.com:3478"]},
        {"urls": "turn:turn.cloudflare.com:3478", "username": "u", "credential": "c"},
    ]}
    out = turn.normalize(cf)
    assert out[0] == {"urls": ["stun:stun.cloudflare.com:3478"]}
    assert out[1] == {"urls": ["turn:turn.cloudflare.com:3478"], "username": "u", "credential": "c"}
    assert turn.normalize({"iceServers": {"urls": "turn:x", "username": "u", "credential": "c"}})[0]["urls"] == ["turn:x"]
