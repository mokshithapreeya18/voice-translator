"""Offline tests: no network, no API keys."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot  # noqa: E402


def test_valid_language():
    assert bot.validate_language("hi") == "hi"
    assert set(bot.LANGUAGES) == set(bot.SUPPORTED)


@pytest.mark.parametrize("code", [None, "", "xx", "sv", 5])
def test_invalid_language(code):
    with pytest.raises(ValueError):
        bot.validate_language(code)


def test_prompt_is_language_agnostic_and_blocks_answering():
    assert "Never answer questions" in bot.SYSTEM_PROMPT
    assert bot.directive("te") == "Translate into Telugu (Telugu in Telugu script):"
    assert bot.directive("en").startswith("Translate into English")


def test_language_frames_follow_the_target_voice():
    frames = bot.language_frames("en", "te")
    assert frames[-1].delta.language == bot.LANGUAGES["te"]["language"]
    assert frames[-1].reach_inactive_services  # the backup voice must be configured too


def _run_latest(frames_texts):
    """Feed one LLM request per text through LatestOnly and return what each request carried."""
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    out = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(lang="en", hears="hi"))

        async def capture(frame, direction=None):
            if isinstance(frame, LLMContextFrame):
                out.append(frame.context.messages[-1]["content"])

        latest.push_frame = capture
        for item in frames_texts:
            if item == "DELIVERED":
                latest.delivered()
                continue
            ctx = LLMContext()
            ctx.add_message({"role": "user", "content": item})
            await latest.process_frame(LLMContextFrame(ctx), None)

    return run, out


def test_words_never_heard_are_translated_with_the_next_ones():
    run, out = _run_latest(["first part,", "second part"])
    _run(run)
    assert out == [bot.directive("hi") + "\n<speech>first part,</speech>", bot.directive("hi") + "\n<speech>first part, second part</speech>"]


def test_after_a_translation_is_heard_the_next_request_is_fresh():
    run, out = _run_latest(["first part,", "DELIVERED", "second part"])
    _run(run)
    assert out == [bot.directive("hi") + "\n<speech>first part,</speech>", bot.directive("hi") + "\n<speech>second part</speech>"]


def _run(factory):
    asyncio.run(factory())


def test_edge_voice_only_without_cartesia_keys(monkeypatch):
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_VOICE_ID", raising=False)
    assert type(bot.build_tts()).__name__ == "EdgeTTSService"


def test_cartesia_with_edge_backup_when_keys_exist(monkeypatch):
    monkeypatch.setenv("CARTESIA_API_KEY", "x")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "y")
    assert type(bot.build_tts()).__name__ == "ServiceSwitcher"


def _voice_names(tts):
    return [type(x).__name__ for x in tts.services] if hasattr(tts, "services") else [type(tts).__name__]


def test_voice_order_cartesia_sarvam_edge(monkeypatch):
    for k, v in (("CARTESIA_API_KEY", "x"), ("CARTESIA_VOICE_ID", "y"), ("SARVAM_API_KEY", "z")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("TTS_ORDER", raising=False)
    assert _voice_names(bot.build_tts()) == ["CartesiaTTSService", "SarvamTTSService", "EdgeTTSService"]


def test_sarvam_without_cartesia_still_has_edge_backup(monkeypatch):
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_VOICE_ID", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "z")
    monkeypatch.delenv("TTS_ORDER", raising=False)
    assert _voice_names(bot.build_tts()) == ["SarvamTTSService", "EdgeTTSService"]


def test_tts_order_edge_saves_credits(monkeypatch):
    for k, v in (("CARTESIA_API_KEY", "x"), ("CARTESIA_VOICE_ID", "y"), ("SARVAM_API_KEY", "z")):
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("TTS_ORDER", "edge")
    assert _voice_names(bot.build_tts()) == ["EdgeTTSService"]


def test_backup_voice_takes_over_when_cartesia_cannot_connect():
    from pipecat.frames.frames import EndFrame, TTSAudioRawFrame, TTSSpeakFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.service_switcher import ServiceSwitcher, ServiceSwitcherStrategyFailover
    from pipecat.pipeline.task import PipelineTask
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.services.cartesia.tts import CartesiaTTSService
    from pipecat.transcriptions.language import Language

    spoken = []

    class FakeBackup(bot.EdgeTTSService):
        async def run_tts(self, text, context_id=None, **kw):
            spoken.append(str(self._settings.language))
            yield TTSAudioRawFrame(b"\0\0" * 2400, 24000, 1)

    async def run():
        cart = CartesiaTTSService(
            api_key="bad", url="wss://127.0.0.1:1/x", max_consecutive_zero_audio_contexts=1,
            settings=CartesiaTTSService.Settings(voice="v", language=Language.HI),
        )
        backup = FakeBackup(settings=FakeBackup.Settings(language=Language.HI))
        switcher = ServiceSwitcher(services=[cart, backup], strategy_type=ServiceSwitcherStrategyFailover)
        task = PipelineTask(Pipeline([switcher]))

        async def feed():
            await asyncio.sleep(0.5)
            await task.queue_frames(bot.language_frames("en", "te")[-1:])
            await task.queue_frame(TTSSpeakFrame("first sentence."))  # lost: Cartesia is unreachable
            await asyncio.sleep(6)
            await task.queue_frame(TTSSpeakFrame("second sentence."))  # spoken by the backup
            await asyncio.sleep(1.5)
            await task.queue_frame(EndFrame())

        asyncio.create_task(feed())
        await asyncio.wait_for(PipelineRunner(handle_sigint=False).run(task), 30)

    asyncio.run(run())
    assert spoken == ["te"]


def test_speech_recognition_defaults_to_the_free_option_that_detects_the_language():
    assert bot.STT_PROVIDER in ("groq", "soniox", "deepgram")
    assert bot.AUTO_DETECT == (bot.STT_PROVIDER != "deepgram")


def test_whisper_runs_without_a_fixed_language_and_returns_the_text():
    """Regression: Pipecat's stock Groq service asserts a language is set, which failed every sentence live."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    stt = bot.AutoLanguageGroqSTT(
        api_key="x", settings=bot.AutoLanguageGroqSTT.Settings(model="whisper-large-v3-turbo", language=None)
    )
    create = AsyncMock(return_value=SimpleNamespace(text=" नमस्ते "))
    stt._client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))

    async def run():
        return [f async for f in stt.run_stt(b"RIFF....")]

    frames = asyncio.run(run())
    errors = [f for f in frames if f.__class__.__name__ == "ErrorFrame"]
    texts = [f.text for f in frames if f.__class__.__name__ == "TranscriptionFrame"]
    assert not errors and texts == ["नमस्ते"]
    assert "language" not in create.call_args.kwargs


def test_reasoning_effort_only_for_reasoning_models():
    assert bot.llm_settings("openai/gpt-oss-120b").reasoning_effort == "low"
    plain = bot.llm_settings("llama-3.3-70b-versatile")
    assert plain.model == "llama-3.3-70b-versatile"
    assert getattr(plain, "reasoning_effort", None) in (None,) or "NOT_GIVEN" in repr(plain.reasoning_effort)


def test_prompt_forbids_replying_to_greetings():
    assert "never ask the speaker to repeat" in bot.SYSTEM_PROMPT.lower()
    assert "<speech>" in bot.SYSTEM_PROMPT


def test_framework_notes_are_never_sent_to_the_model():
    """Regression: Pipecat's "the user said something that was not recognized" note was translated into Hindi."""
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    out = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(lang="en", hears="hi"))

        async def capture(frame, direction=None):
            out.append(frame)

        latest.push_frame = capture
        ctx = LLMContext()
        ctx.add_message({"role": "developer", "content": "The user spoke but it was not recognized. Ask them to repeat."})
        await latest.process_frame(LLMContextFrame(ctx), None)

    asyncio.run(run())
    assert out == []


def test_empty_turn_recovery_is_switched_off():
    import inspect

    assert "empty_user_turn=None" in inspect.getsource(bot.run_bot)


def test_trace_reports_how_loud_the_voice_was(monkeypatch):
    import array
    import time as _time
    from pipecat.frames.frames import TTSAudioRawFrame, TTSStoppedFrame

    lines = []
    monkeypatch.setattr(bot.logger, "info", lambda msg, *a, **k: lines.append(msg))

    async def run():
        trace = bot.Trace("voice", _time.monotonic())

        async def sink(frame, direction=None):
            pass

        trace.push_frame = sink
        loud = array.array("h", [0, 16384, -16384, 0]).tobytes()
        await trace.process_frame(TTSAudioRawFrame(audio=loud, sample_rate=24000, num_channels=1), None)
        await trace.process_frame(TTSStoppedFrame(), None)
        await trace.process_frame(TTSAudioRawFrame(audio=b"\x00\x00" * 4, sample_rate=24000, num_channels=1), None)
        await trace.process_frame(TTSStoppedFrame(), None)

    asyncio.run(run())
    made = [m for m in lines if "voice made" in m]
    assert "loudest 0.50" in made[0] and "loudest 0.00" in made[1]
    assert sum("first sound" in m for m in lines) == 2  # the marker comes back for every sentence


def test_language_updates_that_change_nothing_are_left_out():
    # The other person joined, this person's languages did not change: no reconnect of speech recognition.
    assert bot.language_frames("hi", "en", listening="hi", speaking="en") == []
    only_voice = bot.language_frames("hi", "te", listening="hi", speaking="en")
    assert len(only_voice) == 1 and type(only_voice[0]).__name__ == "TTSUpdateSettingsFrame"
    both = bot.language_frames("te", "en", listening="hi", speaking="en")
    assert [type(f).__name__ for f in both] == (
        ["STTUpdateSettingsFrame"] if bot.STT_PROVIDER == "deepgram" else []
    )
    assert len(bot.language_frames("hi", "en")) == (2 if bot.STT_PROVIDER == "deepgram" else 1)  # unknown: send all


def test_the_languages_the_page_asks_for_at_start_are_used_when_they_make_sense():
    class Args:
        body = {"source": "te", "target": "en"}

    assert bot.requested_languages(Args()) == ("te", "en")
    Args.body = {"source": "hi"}  # no target: the default one would be the same language, so the other default is used
    assert bot.requested_languages(Args()) == ("hi", bot.DEFAULT_SOURCE)
    Args.body = {"source": "en"}
    assert bot.requested_languages(Args()) == ("en", bot.DEFAULT_TARGET)
    for bad in (None, "x", {}, {"source": "xx", "target": "yy"}, {"source": "en", "target": "en"}):
        Args.body = bad
        source, target = bot.requested_languages(Args())
        assert source in bot.LANGUAGES and target in bot.LANGUAGES and source != target


def test_a_missing_body_is_fine():
    assert bot.requested_languages(object()) == (bot.DEFAULT_SOURCE, bot.DEFAULT_TARGET)


def test_a_sentence_is_translated_again_on_the_backup_model_when_the_main_one_runs_out():
    import asyncio
    from pipecat.frames.frames import ErrorFrame, LLMContextFrame, LLMUpdateSettingsFrame
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.frame_processor import FrameDirection
    from pipecat.utils.errors import ErrorCategory

    import conversation as conv

    async def run(error):
        latest = bot.LatestOnly(conv.Seat(lang="en"), backup="backup-model")
        out = []

        async def keep(f, direction=FrameDirection.DOWNSTREAM):
            out.append(f)

        latest.push_frame = keep
        context = LLMContext()
        context.add_message({"role": "user", "content": "hello there"})
        await latest.process_frame(LLMContextFrame(context), FrameDirection.DOWNSTREAM)
        out.clear()
        await latest.process_frame(error, FrameDirection.UPSTREAM)
        first = list(out)
        out.clear()
        await latest.process_frame(error, FrameDirection.UPSTREAM)  # a second refusal is not handled again
        return first, list(out)

    first, second = asyncio.run(run(ErrorFrame(error="Error code: 429 rate limit reached", category=ErrorCategory.RATE_LIMIT)))
    assert isinstance(first[0], LLMUpdateSettingsFrame) and first[0].delta.model == "backup-model"
    assert isinstance(first[1], LLMContextFrame) and len(first) == 2  # the same sentence, sent again
    assert second == [] or all(isinstance(f, ErrorFrame) for f in second)

    unrelated, _ = asyncio.run(run(ErrorFrame(error="could not connect", category=ErrorCategory.CONNECTIVITY)))
    assert unrelated == [] or all(isinstance(f, ErrorFrame) for f in unrelated)  # other failures are left alone


def test_calls_start_on_the_backup_model_for_a_while_after_the_main_one_ran_out(monkeypatch):
    monkeypatch.setattr(bot, "LLM_SWITCH", {"at": None})
    assert bot.current_model()[0] == bot.GROQ_MODEL
    bot.LLM_SWITCH["at"] = bot.time.monotonic()
    assert bot.current_model()[0] == bot.GROQ_BACKUP_MODEL
    bot.LLM_SWITCH["at"] = bot.time.monotonic() - 7 * 3600
    assert bot.current_model()[0] == bot.GROQ_MODEL


def test_pair_mode_uses_a_recogniser_that_detects_the_language_and_two_devices_do_not(monkeypatch):
    class Args:
        body = {"mode": "pair"}

    class Room:
        body = {"mode": "room"}

    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    monkeypatch.setattr(bot, "PAIR_PROVIDER", "groq")
    assert bot.provider_for(Args()) == "groq"
    assert bot.provider_for(Room()) == "deepgram"
    assert bot.provider_for(object()) == "deepgram"
    # only Deepgram needs to be re-pointed at the speaker's language
    assert not any(type(f).__name__ == "STTUpdateSettingsFrame" for f in bot.language_frames("hi", "en", provider="groq"))
    assert any(type(f).__name__ == "STTUpdateSettingsFrame" for f in bot.language_frames("hi", "en", provider="deepgram"))


def test_whisper_answers_that_are_probably_not_speech_are_dropped_and_urdu_is_asked_again_as_hindi():
    import asyncio
    from types import SimpleNamespace as NS

    Stt = bot.AutoLanguageGroqSTT
    assert Stt.judge(NS(text="Thank you.", segments=[])) == ""
    assert Stt.judge(NS(text="hello there", segments=[NS(no_speech_prob=0.9)])) == ""
    assert Stt.judge(NS(text="hello there", segments=[NS(no_speech_prob=0.1)])) == "hello there"

    asked = []

    class Fake(Stt):
        def __init__(self):
            self.fixed, self.force, self.pair, self.detected = None, None, ("en", "hi"), None

        async def _call(self, audio, language):
            asked.append(language)
            if language is None:
                return NS(text="مجھے پانی چاہیے", language="urdu", segments=[])
            return NS(text="मुझे पानी चाहिए", language="hindi", segments=[])

    answer = asyncio.run(Fake()._transcribe(b"x"))
    assert asked == [None, "hi"]
    assert answer.text == "मुझे पानी चाहिए"
    asked.clear()
    both_urdu = Fake()
    both_urdu.pair = ("ur", "en")  # Urdu really is one of the two languages: believe Whisper
    asyncio.run(both_urdu._transcribe(b"x"))
    assert asked == [None] and both_urdu.detected == "ur"


def test_many_languages_each_with_a_voice_a_script_and_a_recogniser_choice(monkeypatch):
    import languages as L

    assert len(L.CODES) >= 25
    for code, info in L.LANGUAGES.items():
        assert info["edge"].startswith(code), code  # the backup voice speaks this language
        assert info["write"] and info["native"] and info["language"], code
    # two devices: Deepgram only where it is trusted, Whisper (language fixed) everywhere else
    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    assert bot.provider_for_language("hi", "room") == "deepgram"
    assert bot.provider_for_language("ta", "room") == "groq"
    assert bot.provider_for_language("ta", "pair") == bot.PAIR_PROVIDER
    # the prompt names the right language and script for any of them
    assert "Tamil in Tamil script" in bot.directive("ta")


def test_the_page_offers_exactly_the_languages_the_server_knows():
    import re
    from pathlib import Path

    import languages as L

    js = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "languages.js").read_text(encoding="utf-8")
    on_page = re.findall(r'code:\s*"([a-z]{2})"', js)
    assert on_page == list(L.CODES)  # the whole table (tests switch every language on)
    shown = re.search(r'ENABLED\s*=\s*\[(.*?)\]', js).group(1)
    assert re.findall(r'"([a-z]{2})"', shown) == ["en", "hi", "te"]  # what the page offers today
    live = re.findall(r'code:\s*"([a-z]{2})".*?live:\s*(true|false)', js)
    assert {c for c, v in live if v == "true"} == {c for c, i in L.LANGUAGES.items() if i["live"]}


def test_only_english_hindi_and_telugu_are_offered_by_default():
    import importlib
    import os
    import languages as L

    old = os.environ.pop("LANGUAGES_ENABLED")
    try:
        importlib.reload(L)
        assert tuple(L.LANGUAGES) == ("en", "hi", "te")
    finally:
        os.environ["LANGUAGES_ENABLED"] = old
        importlib.reload(L)


def test_one_device_uses_whisper_so_tapping_the_other_language_never_reconnects():
    import bot

    for code in ("en", "hi", "te"):
        assert bot.provider_for_language(code, "solo") == bot.PAIR_PROVIDER == "groq"
    assert bot.provider_for_language("en", "room") == bot.STT_PROVIDER  # two devices keep the streaming recogniser


def test_one_device_translations_are_never_cut_off_and_each_sentence_is_translated_once():
    # Two devices: speaking over a translation interrupts it (and the unheard words are translated again with the next).
    # One device: no interruption at all, so every sentence is translated alone, never twice.
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    out = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(lang="en", hears="hi"), merge=False)

        async def capture(frame, direction=None):
            if isinstance(frame, LLMContextFrame):
                out.append(frame.context.messages[-1]["content"])

        latest.push_frame = capture
        for text in ("first sentence.", "second sentence."):
            ctx = LLMContext()
            ctx.add_message({"role": "user", "content": text})
            await latest.process_frame(LLMContextFrame(ctx), None)

    asyncio.run(run())
    assert out == [bot.directive("hi") + "\n<speech>first sentence.</speech>", bot.directive("hi") + "\n<speech>second sentence.</speech>"]


def test_speaking_does_not_interrupt_on_one_device_but_does_with_two():
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.frames.frames import (
        BotStartedSpeakingFrame,
        EndFrame,
        InterimTranscriptionFrame,
        VADUserStartedSpeakingFrame,
    )
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.pipeline.task import PipelineTask
    from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.turns.user_start import TranscriptionUserTurnStartStrategy, VADUserTurnStartStrategy
    from pipecat.turns.user_stop import SpeechTimeoutUserTurnStopStrategy
    from pipecat.turns.user_turn_strategies import UserTurnStrategies, default_user_turn_start_strategies

    solo_strategies = [
        VADUserTurnStartStrategy(enable_interruptions=False),
        TranscriptionUserTurnStartStrategy(enable_interruptions=False),
    ]
    # The page code builds exactly these for one device
    import inspect

    source = inspect.getsource(bot.run_bot)
    assert "VADUserTurnStartStrategy(enable_interruptions=False)" in source
    assert "TranscriptionUserTurnStartStrategy(enable_interruptions=False)" in source

    async def interrupted(start):
        seen = []

        class Spy(FrameProcessor):
            async def process_frame(self, frame, direction):
                await super().process_frame(frame, direction)
                seen.append(type(frame).__name__)
                await self.push_frame(frame, direction)

        user, _ = LLMContextAggregatorPair(
            LLMContext(),
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(),
                user_turn_strategies=UserTurnStrategies(start=start, stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=0.7)]),
            ),
        )
        task = PipelineTask(Pipeline([user, Spy()]))
        runner = asyncio.create_task(PipelineRunner(handle_sigint=False).run(task))
        await asyncio.sleep(0.3)
        await task.queue_frames(
            [BotStartedSpeakingFrame(), VADUserStartedSpeakingFrame(start_secs=0.2), InterimTranscriptionFrame(text="hello", user_id="u", timestamp="t")]
        )
        await asyncio.sleep(0.5)
        await task.queue_frame(EndFrame())
        await runner
        return "InterruptionFrame" in seen

    assert asyncio.run(interrupted(default_user_turn_start_strategies())) is True
    assert asyncio.run(interrupted(solo_strategies)) is False


def test_a_sentence_sent_again_after_a_reconnect_is_translated_like_spoken_words():
    """After a dropped connection the page sends the unfinished sentence as text. It enters the pipeline as a transcription
    and must start a normal translation turn, with no voice detector events."""
    import asyncio
    from pipecat.frames.frames import EndFrame, TranscriptionFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.task import PipelineTask
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
    from pipecat.turns.user_start import TranscriptionUserTurnStartStrategy, VADUserTurnStartStrategy
    from pipecat.turns.user_stop import SpeechTimeoutUserTurnStopStrategy
    from pipecat.turns.user_turn_strategies import UserTurnStrategies
    from pipecat.audio.vad.silero import SileroVADAnalyzer

    async def run():
        seen = []

        class Spy(FrameProcessor):
            async def process_frame(self, frame, direction):
                await super().process_frame(frame, direction)
                seen.append(type(frame).__name__)
                await self.push_frame(frame, direction)

        user, _ = LLMContextAggregatorPair(
            LLMContext(),
            user_params=LLMUserAggregatorParams(
                vad_analyzer=SileroVADAnalyzer(),
                user_turn_strategies=UserTurnStrategies(
                    start=[VADUserTurnStartStrategy(enable_interruptions=False), TranscriptionUserTurnStartStrategy(enable_interruptions=False)],
                    stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=0.7)],
                ),
            ),
        )
        task = PipelineTask(Pipeline([user, Spy()]))
        runner = asyncio.create_task(PipelineRunner(handle_sigint=False).run(task))
        await asyncio.sleep(0.3)
        await task.queue_frame(TranscriptionFrame(text="where is the station", user_id="resume", timestamp="t"))
        await asyncio.sleep(2.5)
        await task.queue_frame(EndFrame())
        await runner
        return seen

    assert "LLMContextFrame" in asyncio.run(run())


def test_waiting_alone_in_a_room_is_not_cut_off_after_five_minutes():
    import bot as b

    assert b.idle_limit(in_room=True, has_partner=False) >= 1800   # the other person may take a while to arrive
    assert b.idle_limit(in_room=True, has_partner=True) == b.IDLE_END_SECS
    assert b.idle_limit(in_room=False, has_partner=False) == b.IDLE_END_SECS  # one device keeps the normal rule


def test_pipeline_info_lists_stages_in_order_without_secrets(monkeypatch):
    import json

    monkeypatch.setenv("GROQ_API_KEY", "FAKE-KEY-SECRET-SHOULD-NOT-APPEAR")
    info = bot.pipeline_info(None, "deepgram", False, None, "openai/gpt-oss-120b")
    text = json.dumps(info)
    assert "SECRET" not in text
    stages = [c.get("stage") for c in info["components"] if c.get("stage")]
    assert stages == ["recognise", "wait", "translate", "voice"]
    assert info["engine"] == "standard"
    assert info["waits"]["pause"] > 0
    assert all({"who", "name", "detail"} <= set(c) for c in info["components"])


def test_pipeline_info_direct_engine_is_shorter():
    std = bot.pipeline_info(None, "deepgram", False, None, "m")
    direct = bot.pipeline_info(None, "deepgram", True, None, "m")
    assert direct["engine"] == "direct"
    assert len(direct["components"]) < len(std["components"])


def test_vendor_names_say_who_did_each_stage():
    names = bot.vendor_names("deepgram", "openai/gpt-oss-120b", None)
    assert names["recognise"].startswith("Deepgram")
    assert names["translate"] == "Groq openai/gpt-oss-120b"
    assert set(names) == {"recognise", "wait", "translate", "voice"}


def test_active_voice_names_the_service_in_use():
    class CartesiaTTSService: ...
    class Strategy: active_service = CartesiaTTSService()
    class Switcher: strategy = Strategy()
    assert bot.active_voice(Switcher()) == "Cartesia"
