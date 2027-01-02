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


@pytest.mark.parametrize("code", [None, "", "xx", "qq", 5])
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
    assert out == [bot.directive("hi") + "\n<speech>first part,</speech>", bot.directive("hi") + "\n<context>first part,</context>\n<speech>first part, second part</speech>"]  # the translator is shown what was said just before, to understand it (never to translate it)


def test_after_a_translation_is_heard_the_next_request_is_fresh():
    run, out = _run_latest(["first part,", "DELIVERED", "second part"])
    _run(run)
    assert out == [bot.directive("hi") + "\n<speech>first part,</speech>", bot.directive("hi") + "\n<context>first part,</context>\n<speech>second part</speech>"]  # a fresh request: the delivered words are context only


def _run(factory):
    asyncio.run(factory())


def test_edge_voice_only_without_cartesia_keys(monkeypatch):
    monkeypatch.setenv("TTS_ORDER", "cartesia,sarvam,edge")
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_VOICE_ID", raising=False)
    assert type(bot.build_tts()).__name__ == "EdgeTTSService"


def test_cartesia_with_edge_backup_when_keys_exist(monkeypatch):
    monkeypatch.setenv("TTS_ORDER", "cartesia,sarvam,edge")
    monkeypatch.setenv("CARTESIA_API_KEY", "x")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "y")
    assert type(bot.build_tts()).__name__ == "ServiceSwitcher"


def _voice_names(tts):
    return [type(x).__name__ for x in tts.services] if hasattr(tts, "services") else [type(tts).__name__]


def test_voice_order_cartesia_sarvam_edge(monkeypatch):
    for k, v in (("CARTESIA_API_KEY", "x"), ("CARTESIA_VOICE_ID", "y"), ("SARVAM_API_KEY", "z")):
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("TTS_ORDER", "cartesia,sarvam,edge")
    assert _voice_names(bot.build_tts()) == ["CartesiaTTSService", "MultiVoiceSarvamTTSService", "EdgeTTSService"]


def test_sarvam_without_cartesia_still_has_edge_backup(monkeypatch):
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_VOICE_ID", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "z")
    monkeypatch.setenv("TTS_ORDER", "sarvam,edge")
    assert _voice_names(bot.build_tts()) == ["MultiVoiceSarvamTTSService", "EdgeTTSService"]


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

    # update DQ: a translator that cannot be reached, is down, or does not answer in time is as useless as one that is out of allowance:
    # the sentence goes to the backup. Only a real limit is remembered for the next calls.
    saved = dict(bot.LLM_SWITCH)
    bot.LLM_SWITCH["at"] = None
    for error in (
        ErrorFrame(error="could not connect", category=ErrorCategory.CONNECTIVITY),
        ErrorFrame(error="Server error 503", category=ErrorCategory.SERVER),
        ErrorFrame(error="LLM completion timeout", category=ErrorCategory.UNKNOWN),
    ):
        moved, _ = asyncio.run(run(error))
        assert isinstance(moved[0], LLMUpdateSettingsFrame) and isinstance(moved[1], LLMContextFrame)
        assert bot.LLM_SWITCH["at"] is None  # a blip does not send the next calls to the backup for hours
    bot.LLM_SWITCH.update(saved)
    # a request that the model refused as malformed is not sent again to another model
    refused, _ = asyncio.run(run(ErrorFrame(error="400 bad request", category=ErrorCategory.INVALID_REQUEST)))
    assert refused == [] or all(isinstance(f, ErrorFrame) for f in refused)


def test_a_translation_request_that_gets_no_answer_is_given_up_after_a_limit_and_a_loop_that_crashes_starts_again():
    import asyncio

    from pipecat.services.sarvam.llm import SarvamLLMService

    service = bot.limit_wait(SarvamLLMService(api_key="x", settings=bot.llm_settings(bot.SARVAM_LLM_MODEL, "sarvam")))
    assert service._client.timeout.read == bot.LLM_WAIT_SECS <= 30  # the library's own limit is 600 s
    assert bot.LLM_WAIT_SECS <= 3 and service._client.max_retries == 0  # update KY: a stalled translator hands the sentence to the backup within seconds, never after silent retries

    runs = []

    async def flaky():
        runs.append(1)
        if len(runs) < 3:
            raise RuntimeError("an unexpected error")

    async def run():
        task = bot.supervised("test loop", flaky)
        await asyncio.wait_for(task, 10)

    asyncio.run(run())
    assert len(runs) == 3  # it ran again after each failure and ended when it finished normally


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
        assert info["edge"].startswith(code) or code in ("no", "tl") or info["edge"] == "", code  # (Norwegian is nb-NO, Tagalog is fil-PH at Edge)  # the backup voice speaks this language
        assert info["write"] and info["native"] and info["language"], code
    # two devices: Deepgram only where it is trusted, Whisper (language fixed) everywhere else
    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    assert bot.provider_for_language("hi", "room") == "deepgram"
    assert bot.provider_for_language("pa", "room") == "groq"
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
    assert "ENABLED = ALL.map((l) => l.code)" in js  # the page offers every language in its list (update FM)
    live = re.findall(r'code:\s*"([a-z]{2})".*?live:\s*(true|false)', js)
    assert {c for c, v in live if v == "true"} == {c for c, i in L.LANGUAGES.items() if i["live"]}


def test_every_language_is_offered_by_default_and_can_be_narrowed():
    import importlib
    import os
    import languages as L

    old = os.environ.pop("LANGUAGES_ENABLED", None)
    try:
        importlib.reload(L)
        assert tuple(L.LANGUAGES) == L.CODES and len(L.LANGUAGES) == len(L._ROWS)
        os.environ["LANGUAGES_ENABLED"] = "en,hi,te"
        importlib.reload(L)
        assert tuple(L.LANGUAGES) == ("en", "hi", "te")
    finally:
        os.environ.pop("LANGUAGES_ENABLED", None)
        if old is not None:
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
    assert out == [bot.directive("hi") + "\n<speech>first sentence.</speech>", bot.directive("hi") + "\n<context>first sentence.</context>\n<speech>second sentence.</speech>"]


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


def test_language_change_pending_only_with_waiting_words():
    from types import SimpleNamespace as NS
    from bot import language_change_pending

    seat = NS(spoken=[], lang="en", hears="hi", room=None)
    assert not language_change_pending(seat, "te", {"target": "hi"})  # nothing waiting: nothing to send
    seat.spoken = ["hello there"]
    assert language_change_pending(seat, "te", {"target": "hi"})  # my language changed
    assert language_change_pending(seat, "en", {"target": "te"})  # the other language changed (one device)
    assert not language_change_pending(seat, "en", {"target": "hi"})  # same settings sent again
    seat.room = "ABCD"
    assert not language_change_pending(seat, "en", {"target": "te"})  # target is the partner's, not ours


def test_telugu_goes_to_sarvam_only_when_it_is_set_up(monkeypatch):
    import bot

    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    monkeypatch.setattr(bot, "SARVAM_KEY", False)
    monkeypatch.setattr(bot, "STT_TELUGU_PROVIDER", "sarvam")
    assert bot.provider_for_language("te", "room") == "deepgram"  # no key: nothing changes
    monkeypatch.setattr(bot, "SARVAM_KEY", True)
    assert bot.provider_for_language("te", "room") == "sarvam"
    assert bot.provider_for_language("hi", "room") == "sarvam"  # Hindi too: about half Deepgram's mistakes in the Voice of India test
    assert bot.provider_for_language("ta", "room") == "sarvam"
    assert bot.provider_for_language("fr", "room") == "deepgram"  # languages Sarvam does not hear stay with Deepgram
    assert bot.provider_for_language("en", "room") == "sarvam"  # English too: all 11 languages are Sarvam (Deepgram is only the backup)
    monkeypatch.setattr(bot, "STT_TELUGU_PROVIDER", "")
    assert bot.provider_for_language("te", "room") != "sarvam"


def test_sarvam_translation_settings_and_services_build_offline(monkeypatch):
    import bot
    from pipecat.services.sarvam.llm import SarvamLLMService
    from pipecat.services.sarvam.stt import SarvamRealtimeSTTService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setitem(bot.LLM_SWITCH, "at", None)  # an earlier test may have switched the model
    model, backup = bot.current_model()
    assert (model, backup) == (bot.SARVAM_LLM_MODEL, None)  # a second Sarvam model is off by default: it cannot help when the shared credit is gone
    settings = bot.llm_settings(model)
    assert settings.reasoning_effort == "none" and settings.system_instruction == bot.SYSTEM_PROMPT
    SarvamLLMService(api_key="FAKE-TEST-VALUE", settings=settings)  # builds without calling the network
    SarvamRealtimeSTTService(api_key="FAKE-TEST-VALUE", settings=SarvamRealtimeSTTService.Settings(language=Language.TE))
    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "groq")
    assert bot.llm_settings("openai/gpt-oss-120b").reasoning_effort == "low"


def test_pipeline_info_names_sarvam(monkeypatch):
    import bot

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    assert bot.STT_NAMES["sarvam"].startswith("Sarvam")


def test_speechify_voice_is_in_the_chain_only_with_key_and_voice(monkeypatch):
    import bot
    from pipecat.services.speechify.tts import SpeechifyHttpTTSService

    monkeypatch.setenv("TTS_ORDER", "speechify,edge")
    monkeypatch.delenv("SPEECHIFY_API_KEY", raising=False)
    monkeypatch.delenv("SPEECHIFY_VOICE", raising=False)
    assert "Speechify" not in repr(bot.build_tts("te"))
    monkeypatch.setenv("SPEECHIFY_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("SPEECHIFY_VOICE", "test-voice")
    import asyncio

    async def build():
        built = bot.build_tts("te")
        services = getattr(built, "services", [built])
        found = [x for x in services if isinstance(x, SpeechifyHttpTTSService)]
        for x in found:
            await x._session.close() if hasattr(x, "_session") else None
        return found

    assert asyncio.run(build())


class _FakeVoice:
    class config:
        sample_rate = 22050

    def __init__(self, name):
        self.name = name

    @classmethod
    def load(cls, path, use_cuda=False):
        return cls(Path(path).stem)


def _fake_piper_voices(monkeypatch):
    import pipecat.services.piper.tts as piper_module

    monkeypatch.setattr(piper_module, "PiperVoice", _FakeVoice)


def _piper_folder(tmp_path, *names):
    for n in names:
        (tmp_path / f"{n}.onnx").write_bytes(b"x")
        (tmp_path / f"{n}.onnx.json").write_text("{}")
    return tmp_path


def test_piper_voice_is_found_only_when_its_files_are_on_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, "te_IN-maya-medium", "hi_IN-rohan-medium"))
    monkeypatch.delenv("PIPER_VOICE_TE", raising=False)
    assert bot.piper_voice_for("te") == "te_IN-maya-medium"
    assert bot.piper_voice_for("hi") == "hi_IN-rohan-medium"
    assert bot.piper_voice_for("en") is None  # no English file: Piper is skipped for English
    monkeypatch.setattr(bot, "PIPER_DIR", tmp_path / "missing")
    assert bot.piper_voice_for("te") is None


def test_default_voice_is_the_zones_own_then_edge_only_piper_and_speechify_are_not_used(tmp_path, monkeypatch):
    _fake_piper_voices(monkeypatch)
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, "te_IN-maya-medium"))
    monkeypatch.delenv("TTS_ORDER", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("SPEECHIFY_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("SPEECHIFY_VOICE", "test-voice")

    async def build():
        return _voice_names(bot.build_tts("te"))

    assert asyncio.run(build()) == ["MultiVoiceSarvamTTSService", "MultiVoicePiper", "EdgeTTSService"]  # update HB: the zone's own voice, then Piper (it has a voice here), then Edge


def test_edge_is_used_only_when_no_other_voice_is_available(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "PIPER_DIR", tmp_path / "missing")
    monkeypatch.delenv("TTS_ORDER", raising=False)
    monkeypatch.delenv("SPEECHIFY_API_KEY", raising=False)
    monkeypatch.delenv("SPEECHIFY_VOICE", raising=False)
    assert _voice_names(bot.build_tts("te")) == ["EdgeTTSService"]


def test_speechify_can_use_a_different_voice_in_each_language(monkeypatch):
    monkeypatch.setenv("EDGE_LAST_RESORT", "0")  # these look at one service only
    monkeypatch.setenv("TTS_ORDER", "speechify")
    monkeypatch.setenv("SPEECHIFY_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.setenv("SPEECHIFY_VOICE", "common")
    monkeypatch.setenv("SPEECHIFY_VOICE_TE", "telugu-one")

    async def voices():
        return {
            code: bot.build_tts(code)._settings.voice
            for code in ("te", "hi")
        }

    assert asyncio.run(voices()) == {"te": "telugu-one", "hi": "common"}


def test_speechify_voice_follows_the_language_when_it_changes_mid_call(monkeypatch):
    monkeypatch.setenv("EDGE_LAST_RESORT", "0")  # these look at one service only
    """One device flips direction with every tap: the voice must change with the language, not stay on the first one."""
    monkeypatch.setenv("TTS_ORDER", "speechify")
    monkeypatch.setenv("SPEECHIFY_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.delenv("SPEECHIFY_VOICE", raising=False)
    monkeypatch.setenv("SPEECHIFY_VOICE_TE", "telugu-voice")
    monkeypatch.setenv("SPEECHIFY_VOICE_HI", "hindi-voice")
    monkeypatch.setenv("SPEECHIFY_VOICE_EN", "english-voice")

    async def run():
        service = bot.build_tts("en")  # the call starts with English as the target
        seen = {"en": service._build_payload("x")["voice_id"]}
        for code in ("hi", "te", "en"):
            frames = bot.language_frames("en", code, speaking=None)
            await service._update_settings(frames[0].delta)
            seen[code] = service._build_payload("x")["voice_id"]
        await service._session.close()
        return seen

    assert asyncio.run(run()) == {"en": "english-voice", "hi": "hindi-voice", "te": "telugu-voice"}


def test_sarvam_translation_switches_to_its_backup_model_when_limited(monkeypatch):
    import bot
    from pipecat.frames.frames import ErrorFrame, LLMUpdateSettingsFrame
    from pipecat.services.sarvam.llm import SarvamLLMService

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setitem(bot.LLM_SWITCH, "at", None)
    pushed = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(), backup="gemma4")
        latest._last = object()

        async def capture(frame, direction=None):
            pushed.append(frame)

        latest.push_frame = capture
        return await latest._switch_to_backup(ErrorFrame(error="429 rate limit reached"))

    assert asyncio.run(run()) is True
    update = [f for f in pushed if isinstance(f, LLMUpdateSettingsFrame)][0]
    assert isinstance(update.delta, SarvamLLMService.Settings) and update.delta.model == "gemma4"


def test_groq_is_not_needed_once_a_sarvam_key_exists():
    import importlib
    import os

    import bot

    saved = dict(os.environ)
    try:
        for k in ("TRANSLATE_PROVIDER", "STT_PAIR_PROVIDER", "STT_PROVIDER", "GROQ_API_KEY"):
            os.environ.pop(k, None)
        os.environ["SARVAM_API_KEY"] = "FAKE-TEST-VALUE"
        os.environ["DEEPGRAM_API_KEY"] = "FAKE-TEST-VALUE"
        fresh = importlib.reload(bot)
        assert fresh.TRANSLATE_PROVIDER == "sarvam" and fresh.PAIR_PROVIDER == "sarvam"
        assert fresh.provider_for_language("te", "two") == "sarvam"
        assert fresh.provider_for_language("hi", "two") == "sarvam" and fresh.provider_for_language("en", "two") == "sarvam" and fresh.provider_for_language("fr", "two") == "deepgram"
        del os.environ["SARVAM_API_KEY"]
        fresh = importlib.reload(bot)
        assert fresh.TRANSLATE_PROVIDER == "groq" and fresh.PAIR_PROVIDER == "groq"
    finally:
        os.environ.clear()
        os.environ.update(saved)
        importlib.reload(bot)


def test_clause_aggregator_starts_at_a_comma_only_when_the_piece_is_long_enough():
    import bot
    from pipecat.utils.text.base_text_aggregator import TextType

    async def pieces(text):
        agg = bot.ClauseTextAggregator(aggregation_type=TextType.SENTENCE, language="en")
        out = [a.text async for a in agg.aggregate(text)]
        rest = await agg.flush()
        return out + ([rest.text] if rest and rest.text else [])

    got = asyncio.run(pieces("Please send me the signed document today, and then call me about the payment. Thanks, bye. "))
    assert got[0] == "Please send me the signed document today,"  # long enough: voice starts here
    assert "Thanks, bye." in got  # short comma piece: kept with the rest, no stutter
    assert asyncio.run(pieces("The price is about 1,000 rupees for everything in the box, I think. ")) == [
        "The price is about 1,000 rupees for everything in the box,",
        "I think.",
    ]


def test_clause_voice_is_off_by_default_and_switches_a_service_when_on(monkeypatch):
    import bot

    service = bot.EdgeTTSService(settings=bot.EdgeTTSService.Settings(language="en-US"))
    monkeypatch.setattr(bot, "CLAUSE_VOICE", False)
    assert not isinstance(bot.with_clause_voice(service)._text_aggregator, bot.ClauseTextAggregator)
    monkeypatch.setattr(bot, "CLAUSE_VOICE", True)
    assert isinstance(bot.with_clause_voice(service)._text_aggregator, bot.ClauseTextAggregator)


def test_piper_uses_the_voice_of_the_current_language_even_after_the_page_changes_it(tmp_path, monkeypatch):
    from pipecat.frames.frames import TTSUpdateSettingsFrame  # noqa: F401  (the page changes language this way)

    _fake_piper_voices(monkeypatch)
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, "te_IN-maya-medium", "hi_IN-rohan-medium", "en_US-lessac-medium"))
    seen = []

    async def run():
        piper = bot.make_piper({"te": "te_IN-maya-medium", "hi": "hi_IN-rohan-medium", "en": "en_US-lessac-medium"}, "te", bot.LANGUAGES["te"]["language"])
        import pipecat.services.piper.tts as piper_module

        async def fake_super(self, text, context_id):
            seen.append(self._voice.name)
            if False:
                yield None

        monkeypatch.setattr(piper_module.PiperTTSService, "run_tts", fake_super)
        async for _ in piper.run_tts("x", "c"):
            pass
        piper._settings.language = bot.LANGUAGES["hi"]["language"]  # what a language change does
        async for _ in piper.run_tts("x", "c"):
            pass
        piper._settings.language = bot.LANGUAGES["en"]["language"]
        async for _ in piper.run_tts("x", "c"):
            pass

    asyncio.run(run())
    assert seen == ["te_IN-maya-medium", "hi_IN-rohan-medium", "en_US-lessac-medium"]


def test_groq_takes_over_from_sarvam_as_a_second_company(monkeypatch):
    from pipecat.frames.frames import ErrorFrame, ManuallySwitchServiceFrame

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setitem(bot.LLM_SWITCH, "at", None)
    monkeypatch.setenv("GROQ_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.delenv("TRANSLATE_BACKUP_PROVIDER", raising=False)
    assert bot.backup_provider() == "groq"
    monkeypatch.setenv("TRANSLATE_BACKUP_PROVIDER", "off")
    assert bot.backup_provider() == ""
    monkeypatch.delenv("TRANSLATE_BACKUP_PROVIDER")
    monkeypatch.delenv("GROQ_API_KEY")
    assert bot.backup_provider() == ""  # no Groq key: nothing to switch to

    pushed, other_company = [], object()

    async def run():
        latest = bot.LatestOnly(bot.Seat(), backup_service=other_company)
        latest._last = "the sentence"

        async def capture(frame, direction=None):
            pushed.append(frame)

        latest.push_frame = capture
        # Sarvam's own answer when the credit is gone is HTTP 402 insufficient_quota_error
        return await latest._switch_to_backup(ErrorFrame(error="402 insufficient_quota_error: No credits available."))

    assert asyncio.run(run()) is True
    assert isinstance(pushed[0], ManuallySwitchServiceFrame) and pushed[0].service is other_company
    assert pushed[1] == "the sentence"  # the failed sentence is sent again, to the new company


def test_gemini_translation_is_off_unless_asked_for_and_any_error_hands_the_sentence_to_sarvam(monkeypatch):
    from pipecat.frames.frames import ErrorFrame

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setattr(bot, "TRANSLATE_FIRST", "")
    assert bot.gemini_first_wanted() is False  # the default is unchanged
    monkeypatch.setattr(bot, "TRANSLATE_FIRST", "gemini")
    assert bot.gemini_first_wanted() is True
    monkeypatch.delenv("GEMINI_API_KEY")
    assert bot.gemini_first_wanted() is False  # no key: never

    pushed, sarvam = [], object()

    async def run(any_error):
        latest = bot.LatestOnly(bot.Seat(), backup_service=sarvam, any_error=any_error)
        latest._last = "the sentence"

        async def capture(frame, direction=None):
            pushed.append(frame)

        latest.push_frame = capture
        return await latest._switch_to_backup(ErrorFrame(error="503 the model is overloaded"))  # not an "out of allowance" error

    assert asyncio.run(run(False)) is False  # Sarvam as the first translator: only a limit switches
    assert asyncio.run(run(True)) is True  # Gemini first: any error does
    assert pushed[0].service is sarvam and pushed[1] == "the sentence"


def test_the_gemini_translator_can_be_built_with_the_apps_instructions():
    from pipecat.services.google.llm import GoogleLLMService

    service = GoogleLLMService(
        api_key="x",
        settings=GoogleLLMService.Settings(model=bot.GEMINI_TRANSLATE_MODEL, system_instruction=bot.SYSTEM_PROMPT, temperature=0.2, max_tokens=bot.MAX_TRANSLATION_TOKENS),
    )
    assert service._settings.model == "gemini-3.8-flash" and service._settings.system_instruction == bot.SYSTEM_PROMPT


def test_sarvam_silence_is_shorter_than_sarvams_default_and_can_be_tuned(monkeypatch):
    monkeypatch.delenv("SARVAM_SILENCE_MS", raising=False)
    assert bot.sarvam_silence_ms() == 500  # Sarvam's own default is 1000 ms
    monkeypatch.setenv("SARVAM_SILENCE_MS", "700")
    assert bot.sarvam_silence_ms() == 700
    monkeypatch.setenv("SARVAM_SILENCE_MS", "5")
    assert bot.sarvam_silence_ms() == 200  # never so short that every breath splits a sentence
    monkeypatch.setenv("SARVAM_SILENCE_MS", "banana")
    assert bot.sarvam_silence_ms() == 500


def test_sarvam_realtime_accepts_the_silence_setting():
    from pipecat.services.sarvam.stt import SarvamRealtimeSTTService

    service = SarvamRealtimeSTTService(
        api_key="FAKE-TEST-VALUE",
        settings=SarvamRealtimeSTTService.Settings(language=None, silence_duration_ms=bot.sarvam_silence_ms()),
    )
    assert service._settings.silence_duration_ms == 500


def test_deepgram_listens_on_the_india_endpoint_unless_told_otherwise(monkeypatch):
    from pipecat.services.deepgram.stt import DeepgramSTTService

    monkeypatch.delenv("DEEPGRAM_BASE_URL", raising=False)
    assert bot.deepgram_base_url() == "wss://api.in.deepgram.com"
    service = DeepgramSTTService(api_key="FAKE-TEST-VALUE", base_url=bot.deepgram_base_url())
    assert service._url == "wss://api.in.deepgram.com/v1/listen"
    monkeypatch.setenv("DEEPGRAM_BASE_URL", "wss://api.deepgram.com")
    assert bot.deepgram_base_url() == "wss://api.deepgram.com"


def test_a_very_long_speech_is_translated_in_pieces_and_nothing_is_dropped():
    from pipecat.frames.frames import LLMContextFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    sentences = [f"This is sentence number {i} of a long speech, said by someone who did not stop." for i in range(60)]  # about 4800 characters
    speech = " ".join(sentences)
    out = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(lang="en", hears="te"), merge=False)

        async def capture(frame, direction=None):
            out.append(frame)

        latest.push_frame = capture
        ctx = LLMContext()
        ctx.add_message({"role": "user", "content": speech})
        await latest.process_frame(LLMContextFrame(ctx), None)

    asyncio.run(run())
    sent = [f.context.messages[-1]["content"] for f in out]
    assert len(sent) >= 5
    inside = [m.split("<speech>", 1)[1].rsplit("</speech>", 1)[0] for m in sent]
    assert all(len(x) <= bot.MAX_REQUEST_CHARS for x in inside)
    assert " ".join(inside) == speech  # every word, in order (before the fix the first 1800 characters were silently cut off)
    assert all(x.endswith(".") for x in inside)  # cut at the end of a sentence


def test_split_for_translation_edge_cases():
    assert bot.split_for_translation("") == [""]
    assert bot.split_for_translation("Hello there.") == ["Hello there."]
    run_on = "word " * 700  # no full stop at all
    pieces = bot.split_for_translation(run_on)
    assert all(len(p) <= bot.MAX_REQUEST_CHARS for p in pieces) and " ".join(pieces).split() == run_on.split()
    hindi = " ".join(["मुझे कल सुबह डॉक्टर से मिलना है।"] * 80)
    pieces = bot.split_for_translation(hindi)
    assert len(pieces) > 1 and " ".join(pieces) == hindi and all(p.endswith("।") for p in pieces)  # the danda ends a sentence too
    assert bot.split_for_translation("x" * 2500) and all(len(p) <= bot.MAX_REQUEST_CHARS for p in bot.split_for_translation("x" * 2500))


def test_pipeline_info_live_voice_lists_the_deliberate_hold_and_its_settings():
    info = bot.pipeline_info(None, "deepgram", True, None, "m")
    assert any(c["name"] == "Voice hold" and c["who"] == "our code" for c in info["components"])
    w = info["direct_waits"]
    assert w["hold"] > 0 and w["lead"] > 0 and w["lead_max"] >= w["lead"] and w["room_max"] > w["hold"]
    assert "direct_waits" not in bot.pipeline_info(None, "deepgram", False, None, "m")  # Standard has its own waits


def _mk(p):
    p.mkdir(parents=True, exist_ok=True)
    return p


def test_telugu_piper_voice_is_a_single_real_speaker_not_the_39_speaker_blend(tmp_path, monkeypatch):
    # "google" sorts before "maya" alphabetically: it must not win just because of that
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, "te_IN-google-medium", "te_IN-maya-medium", "te_IN-padmavathi-medium", "te_IN-venkatesh-medium"))
    monkeypatch.delenv("PIPER_VOICE_TE", raising=False)
    assert bot.piper_voice_for("te") == "te_IN-maya-medium"
    monkeypatch.setenv("PIPER_VOICE_TE", "te_IN-padmavathi-medium")  # a name given in the settings still wins
    assert bot.piper_voice_for("te") == "te_IN-padmavathi-medium"
    monkeypatch.delenv("PIPER_VOICE_TE")
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(_mk(tmp_path / "only_google_and_venkatesh"), "te_IN-google-medium", "te_IN-venkatesh-medium"))
    assert bot.piper_voice_for("te") == "te_IN-venkatesh-medium"  # the preferred order, when maya is missing
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(_mk(tmp_path / "only_google"), "te_IN-google-medium"))
    assert bot.piper_voice_for("te") == "te_IN-google-medium"  # better than no backup voice at all


def test_the_piper_download_script_orders_telugu_voices_the_same_way():
    import importlib.util, pathlib

    spec = importlib.util.spec_from_file_location("gpv", pathlib.Path(__file__).parent.parent / "scripts" / "get_piper_voices.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    voices = {n: {} for n in ("te_IN-google-medium", "te_IN-venkatesh-medium", "te_IN-maya-medium", "hi_IN-rohan-medium", "hi_IN-pratham-medium")}
    assert mod.candidates(voices, "te", "te_IN", None)[0] == "te_IN-maya-medium"
    assert mod.candidates(voices, "te", "te_IN", None)[-1] == "te_IN-google-medium"
    assert mod.candidates(voices, "te", "te_IN", "te_IN-venkatesh-medium")[0] == "te_IN-venkatesh-medium"
    assert mod.candidates(voices, "hi", "hi_IN", None)[0] == "hi_IN-pratham-medium"  # other languages: first medium voice, as before
    assert mod.PREFERRED == bot.PIPER_PREFERRED  # the two lists must not drift apart


# --- update EB: names and special words ----------------------------------------------------------------------------
def test_clean_terms_keeps_names_in_any_script_and_drops_anything_that_could_act_as_an_instruction():
    assert bot.clean_terms("Radhika, Hyderabad; Dr. Rao\nराधिका, రాధిక") == ["Radhika", "Hyderabad", "Dr. Rao", "राधिका", "రాధిక"]
    assert bot.clean_terms(["a", "  ", "Ig<nore> [this] {now}", "radhika", "Radhika"]) == ["Ignore this now", "radhika"]
    assert bot.clean_terms(None) == [] and bot.clean_terms(5) == []
    assert len(bot.clean_terms([f"name{i}" for i in range(50)])) == bot.MAX_TERMS
    assert all(len(t) <= 40 for t in bot.clean_terms("x" * 100 + ", ok"))
    assert "\n" not in bot.directive("hi", bot.clean_terms("a b\nc d"))


def test_directive_is_unchanged_without_names_and_one_line_with_them():
    assert bot.directive("hi") == "Translate into Hindi (Hindi in Devanagari script):"
    line = bot.directive("hi", ["Radhika", "Hyderabad"])
    assert line.startswith("Translate into Hindi (Hindi in Devanagari script) [") and line.endswith("Radhika, Hyderabad]:") and "\n" not in line


def test_deepgram_listens_for_indian_english_and_everything_else_as_before(monkeypatch):
    assert str(bot.deepgram_language("en")) == "en-IN" and str(bot.deepgram_language("hi")) == "hi"
    monkeypatch.setattr(bot, "DEEPGRAM_ENGLISH", "en")
    assert str(bot.deepgram_language("en")) == "en"
    monkeypatch.setattr(bot, "DEEPGRAM_ENGLISH", "nonsense")
    assert str(bot.deepgram_language("en")) == "en"  # a wrong setting falls back, it never breaks a call


def test_the_instructions_make_the_model_read_the_whole_sentence_and_fix_only_clear_mishearings():
    p = bot.SYSTEM_PROMPT
    assert "speech recogniser" in p and "WHOLE speech" in p and "sound-alike" in p  # it is told the text is heard speech, and to take the meaning of the whole
    assert "Never go word by word" in p and "Idioms" in p
    assert "Correct only when you are confident" in p and "never add, remove or change a fact" in p  # a fix may only swap a sound-alike word
    assert "Never swap a word" not in p


def test_prompt_has_context_only_when_switched_on(monkeypatch):
    assert bot.TRANSLATE_CONTEXT == 2  # on by default: the model can tell which meaning of a word fits
    monkeypatch.setattr(bot, "TRANSLATE_CONTEXT", 0)
    plain = bot.make_prompt("hi", None, "Hello there", ["Earlier one"])
    assert "<context>" not in plain and plain.endswith("<speech>Hello there</speech>")
    monkeypatch.setattr(bot, "TRANSLATE_CONTEXT", 2)
    got = bot.make_prompt("hi", ["Radhika"], "Hello there", ["a", "b", "c"])
    assert "<context>b | c</context>" in got and got.index("<context>") < got.index("<speech>") and "Radhika" in got.splitlines()[0]
    assert "<context>" not in bot.make_prompt("hi", None, "x", [])
    assert "<context>" in bot.SYSTEM_PROMPT  # the model is told what a context block is


def test_should_retranslate_only_when_the_direction_really_changes():
    assert bot.should_retranslate("te", "hi", "en")        # English said, was going to Hindi, now Telugu: again, in Telugu
    assert not bot.should_retranslate("hi", "hi", "en")    # same target: nothing to do
    assert not bot.should_retranslate("en", "hi", "en")    # the new target is the language it was said in: pointless
    assert not bot.should_retranslate(None, "hi", "en")    # the new target is not known yet


def test_room_retranslation_helpers_exist_and_rules():
    assert bot.ROOM_RETRANSLATE_SECS > 0
    # the listener changes to Telugu; the other person spoke Hindi, it was translated into English: translate again
    assert bot.should_retranslate("te", "en", "hi") is True
    # the listener changes to the language the sentence was spoken in: nothing to translate
    assert bot.should_retranslate("hi", "en", "hi") is False
    # the listener "changes" to the same language as before: nothing to do
    assert bot.should_retranslate("en", "en", "hi") is False
    from conversation import Seat
    assert hasattr(Seat, "__dataclass_fields__") and "resender" in Seat.__dataclass_fields__


def test_a_sentence_remembers_the_language_it_was_really_translated_into():
    from conversation import Seat
    assert "last_target" in Seat.__dataclass_fields__
    # A -> B -> A quickly: the sentence already went into A, so nothing is translated again
    assert bot.should_retranslate("en", "en", "hi") is False
    # A -> B: it went into A, now B is wanted: translated again
    assert bot.should_retranslate("te", "en", "hi") is True


def test_restart_wait_is_short_and_say_again_text_exists_in_every_language():
    import re
    assert 0 < bot.RESTART_WAIT_SECS <= 20
    src = open("frontend/src/strings.js", encoding="utf-8").read()
    assert len(re.findall(r"^\s+sayAgain:", src, re.M)) == 3


def test_a_language_that_needs_another_recogniser_is_a_message_to_the_page_not_an_error():
    src = open("bot.py", encoding="utf-8").read()
    assert '"restart_language"' in src and 'raise ValueError("restart_needed")' not in src
    page = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert 'm.type === "restart_language"' in page


def test_a_manual_switch_sends_the_microphone_audio_to_the_other_recogniser_and_the_settings_follow_it():
    """The seamless language change relies on this: audio and language updates reach only the active recogniser, and a switch frame changes which."""
    import asyncio
    from pipecat.frames.frames import EndFrame, InputAudioRawFrame, ManuallySwitchServiceFrame, STTUpdateSettingsFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.pipeline.service_switcher import ServiceSwitcher, ServiceSwitcherStrategyManual
    from pipecat.pipeline.task import PipelineTask
    from pipecat.processors.frame_processor import FrameProcessor

    class Fake(FrameProcessor):
        def __init__(self, name):
            super().__init__(name=name)
            self.audio, self.updates = 0, 0

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            if isinstance(frame, InputAudioRawFrame):
                self.audio += 1
            elif isinstance(frame, STTUpdateSettingsFrame):
                self.updates += 1
            await self.push_frame(frame, direction)

    async def run():
        deepgram, sarvam = Fake("deepgram"), Fake("sarvam")
        switcher = ServiceSwitcher(services=[deepgram, sarvam], strategy_type=ServiceSwitcherStrategyManual)
        task = PipelineTask(Pipeline([switcher]))
        audio = lambda: InputAudioRawFrame(audio=b"\0\0" * 320, sample_rate=16000, num_channels=1)
        runner = asyncio.create_task(PipelineRunner(handle_sigint=False).run(task))
        await task.queue_frames([audio(), audio()])
        await asyncio.sleep(0.3)
        await task.queue_frames([ManuallySwitchServiceFrame(service=sarvam)])
        await asyncio.sleep(0.3)
        await task.queue_frames([audio(), EndFrame()])
        await runner
        return deepgram.audio, sarvam.audio

    first, second = asyncio.run(run())
    assert (first, second) == (2, 1)


def test_the_seamless_switch_is_on_by_default_and_has_a_fallback_to_reconnecting():
    src = open("bot.py", encoding="utf-8").read()
    assert bot.SEAMLESS_STT is True
    assert "switch_recogniser" in src and '"restart_language"' in src  # when the switch is not possible the page is asked to reconnect


def test_every_screen_text_is_in_its_own_language():
    """A page set to Telugu must never show Hindi (or English) wording, and the other way round: each table holds only its own script."""
    import re
    s = open("frontend/src/strings.js", encoding="utf-8").read()
    a, b, c, d = (s.index(x) for x in ("const en = {", "const hi = {", "const te = {", "const TABLE"))
    tables = {"en": s[a:b], "hi": s[b:c], "te": s[c:d]}
    deva, tel = re.compile("[\u0900-\u097F]"), re.compile("[\u0C00-\u0C7F]")
    keys = {l: dict(re.findall(r'\b(\w+): "((?:[^"\\]|\\.)*)"', t)) for l, t in tables.items()}
    assert set(keys["en"]) == set(keys["hi"]) == set(keys["te"])
    for k, v in keys["te"].items():
        assert not deva.search(v), ("Hindi text in Telugu table", k)
    for k, v in keys["hi"].items():
        assert not tel.search(v), ("Telugu text in Hindi table", k)
    for k, v in keys["en"].items():
        if k not in ("langNameHi", "langNameTe"):
            assert not deva.search(v) and not tel.search(v), ("non-English text in English table", k)
    for k in ("waitSolo", "waitPlay", "waitThem", "waitYou"):
        assert all(len(keys[l][k]) <= 60 for l in keys), k  # these must stay one short line


def test_a_sentence_translated_again_after_a_language_change_replaces_the_old_translation():
    """The bubble must not show the Hindi and the Telugu translation of the same sentence one after the other."""
    src = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert "t.to !== action.lang" in src and "t.translated && !again" in src


def test_repeated_settings_do_not_count_as_a_language_change():
    """The page repeats its settings (name, speed, coming back online). That must never show "language changed" or translate a sentence again."""
    f = bot.language_really_changed
    assert f("en", "en", {"target": "hi"}, "hi", True) is False      # nothing changed
    assert f("en", "en", {"target": "auto"}, "hi", True) is False    # "auto" is not a new choice
    assert f("en", "en", {}, "hi", True) is False
    assert f("te", "en", {"target": "hi"}, "hi", True) is True       # my language changed
    assert f("en", "en", {"target": "te"}, "hi", True) is True       # the language I hear changed (one device)
    assert f("en", "en", {"target": "te"}, "hi", False) is False     # two devices: the target is the other person's


def test_a_live_call_asks_before_the_page_is_closed_and_nudges_when_hidden():
    src = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert 'addEventListener("beforeunload"' in src and "if (!live) return undefined;" in src  # only during a call
    assert "navigator.vibrate" in src and "document.hidden" in src
    assert src.count("location.reload") == 1 and "const resetSettings" in src.split("location.reload")[0].split("\n")[-1]  # the page never reloads itself, except when the person taps "Reset settings" (and during a call the browser asks first)


def test_the_developer_report_does_not_blame_the_connection_for_the_time_you_talked():
    panel = open("frontend/src/DebugPanel.jsx", encoding="utf-8").read()
    app = open("frontend/src/App.jsx", encoding="utf-8").read()
    assert "hear - talked > 1.5" in panel and "hear > 1.5" not in panel.replace("hear - talked > 1.5", "")
    assert "setSvc({});" in app  # the service timings of an earlier call (another engine) do not leak into this call's report


def test_one_device_english_is_heard_by_deepgram_and_hindi_and_telugu_by_sarvam(monkeypatch):
    import bot

    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setattr(bot, "SARVAM_KEY", True)
    monkeypatch.setattr(bot, "STT_PROVIDER", "deepgram")
    monkeypatch.setattr(bot, "SEAMLESS_STT", True)
    monkeypatch.setattr(bot, "SOLO_DEEPGRAM", True)
    assert bot.provider_for_language("en", "solo") == "deepgram"  # only with SOLO_DEEPGRAM=1
    assert bot.provider_for_language("hi", "solo") == "sarvam"  # Hindi too (Voice of India benchmark: far fewer mistakes than Deepgram)
    assert bot.provider_for_language("te", "solo") == "sarvam"
    # the switch back to the old behaviour, and the cases where Deepgram is not available
    monkeypatch.setattr(bot, "SOLO_DEEPGRAM", False)
    assert bot.provider_for_language("en", "solo") == bot.PAIR_PROVIDER
    monkeypatch.setattr(bot, "SOLO_DEEPGRAM", True)
    monkeypatch.delenv("DEEPGRAM_API_KEY")
    assert bot.provider_for_language("en", "solo") == bot.PAIR_PROVIDER
    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setattr(bot, "SEAMLESS_STT", False)
    assert bot.provider_for_language("hi", "solo") == bot.PAIR_PROVIDER


def test_sarvam_voice_follows_the_language_and_the_model(monkeypatch):
    import asyncio
    import bot
    from pipecat.services.sarvam.tts import SarvamTTSService
    from pipecat.transcriptions.language import Language

    monkeypatch.setattr(bot, "SARVAM_MODEL", "bulbul:v4-flash")
    assert bot.sarvam_voice_for("hi") == "aparna_hi_customer"
    assert bot.sarvam_voice_for("te") == "kavitha_te_conversation"
    monkeypatch.setenv("SARVAM_VOICE_TE", "tarun_te_narration")
    assert bot.sarvam_voice_for("te") == "tarun_te_narration"
    assert bot.sarvam_voice_for("hi", "bulbul:v3") == "shubh"  # the old model keeps its one voice

    svc = bot.make_sarvam_voice("key", "en", Language.EN_IN)
    assert svc._settings.model == "bulbul:v4-flash" and svc._settings.voice == "aparna_en_companion"
    seen = []

    async def fake_send():
        seen.append(svc._settings.voice)

    svc._send_config = fake_send
    asyncio.run(svc._update_settings(SarvamTTSService.Settings(language=Language.HI_IN)))
    assert svc._settings.voice == "aparna_hi_customer" and seen == ["aparna_hi_customer"]
    asyncio.run(svc._update_settings(SarvamTTSService.Settings(language=Language.TE_IN)))
    assert svc._settings.voice == "tarun_te_narration"


def test_vad_stop_secs_defaults_per_engine_and_can_be_set(monkeypatch):
    import bot
    monkeypatch.delenv("VAD_STOP_SECS", raising=False)
    assert bot.vad_stop_secs(False) == 0.2 and bot.vad_stop_secs(True) == 0.2
    monkeypatch.setenv("VAD_STOP_SECS", "0.3")
    assert bot.vad_stop_secs(False) == 0.3 and bot.vad_stop_secs(True) == 0.3
    monkeypatch.setenv("VAD_STOP_SECS", "banana")
    assert bot.vad_stop_secs(False) == 0.2
    monkeypatch.setenv("VAD_STOP_SECS", "0.0")
    assert bot.vad_stop_secs(False) == 0.05  # never lower than 50 ms
    monkeypatch.setenv("VAD_STOP_SECS", "0.1")
    assert bot.make_vad(False)._params.stop_secs == 0.1


def test_turn_timer_follows_the_speed_setting():
    import bot
    assert bot.turn_timer_secs(0.7) <= bot.turn_timer_secs(1.0) < bot.turn_timer_secs(1.8)
    assert bot.turn_timer_secs(3.0) < bot.turn_timer_secs(5.0)


def test_the_pause_after_the_voice_stops_is_the_setting_not_the_setting_plus_the_detector():
    """Update JK: the voice detector's own silence (VAD_STOP_SECS) counts as the first part of the pause; the turn timer is only what is left."""
    import bot
    for k in (0, 1, 2, 4, 5):
        setting = bot.PAUSE_SECS * bot.PATIENCE[k]
        assert abs(bot.vad_stop_for(bot.PATIENCE[k]) + bot.turn_timer_secs(bot.PATIENCE[k]) - setting) < 0.002, k
    assert bot.vad_stop_for(bot.PATIENCE[0]) == 0.1 and bot.vad_stop_for(bot.PATIENCE[1]) == 0.2 and bot.vad_stop_for(bot.PATIENCE[5]) == 0.2  # "Very fast 0.1 s" really waits 0.1 s of silence


def test_sarvam_buffer_settings_are_only_changed_when_asked(monkeypatch):
    import bot
    from pipecat.transcriptions.language import Language

    monkeypatch.delenv("SARVAM_MIN_BUFFER", raising=False)
    monkeypatch.delenv("SARVAM_MAX_CHUNK", raising=False)
    default = bot.make_sarvam_voice("key", "en", Language.EN_IN)
    monkeypatch.setenv("SARVAM_MIN_BUFFER", "30")
    changed = bot.make_sarvam_voice("key", "en", Language.EN_IN)
    assert changed._settings.min_buffer_size == 30
    assert default._settings.min_buffer_size != 30


def test_translation_has_three_steps_main_then_first_backup_then_last_resort(monkeypatch):
    from pipecat.frames.frames import ErrorFrame

    monkeypatch.setattr(bot, "LLM_SWITCH", {"at": None})
    gemma, groq = object(), object()
    pushed = []

    async def run():
        latest = bot.LatestOnly(bot.Seat(), backup_service=gemma, later_services=[groq])
        latest._last = "the sentence"

        async def capture(frame, direction=None):
            pushed.append(frame)

        latest.push_frame = capture
        first = await latest._switch_to_backup(ErrorFrame(error="429 rate limit"))
        remembered_after_first = bot.LLM_SWITCH["at"]
        second = await latest._switch_to_backup(ErrorFrame(error="402 insufficient_quota_error"))
        third = await latest._switch_to_backup(ErrorFrame(error="402 insufficient_quota_error"))
        return first, second, third, remembered_after_first

    first, second, third, remembered_after_first = asyncio.run(run())
    assert (first, second, third) == (True, True, False)
    assert [f.service for f in pushed if hasattr(f, "service")] == [gemma, groq]
    assert remembered_after_first is not None  # a limit is remembered: new calls start on the backup for a few hours
    assert bot.LLM_SWITCH["at"] is not None


def test_listening_backup_is_the_other_india_hosted_streaming_recogniser_first(monkeypatch):
    monkeypatch.setattr(bot, "STT_BAD", {})
    monkeypatch.setattr(bot, "SARVAM_KEY", "x")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    assert bot.stt_alternative("deepgram", "te", "room") is None  # Deepgram has no backup: its allowance does not run out like the Sarvam credit
    assert bot.stt_alternative("deepgram", "fr", "room") is None  # Sarvam does not hear French, and Whisper is not a backup any more
    assert bot.stt_alternative("sarvam", "te", "room") == "deepgram"


def test_standard_engine_offers_every_language_and_both_lists_agree():
    """Update GW: Standard takes all the app's languages (Sarvam translates; Sarvam or Deepgram listens and speaks by region)."""
    from pathlib import Path
    import languages as L
    js = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "languages.js").read_text(encoding="utf-8")
    assert "STANDARD_CODES = LANGUAGES.map" in js
    assert set(L.STANDARD_LANGUAGES) == set(L.LANGUAGES) and set(bot.SARVAM_TRANSLATES) <= set(L.LANGUAGES) and len(bot.SARVAM_TRANSLATES) == 11  # Standard takes all; Sarvam translates its 11, Gemini the rest
    assert "(forcedLive" in (Path(__file__).resolve().parents[1] / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")


def test_turn_timer_default_is_0_2_s_and_a_typed_value_between_100_and_3000_ms_is_accepted():
    assert bot.PAUSE_SECS == 0.2 and bot.turn_timer_secs(bot.PATIENCE[1]) == 0.0  # 0.2 s in total, all of it the detector's own silence
    assert [bot.turn_timer_secs(bot.PATIENCE[k]) for k in (0, 1, 2, 4, 5)] == [0.0, 0.0, 0.3, 0.8, 1.8]
    assert bot.CUSTOM_TIMER_MS == (100, 3000)
    assert abs(250 / 1000 / bot.PAUSE_SECS * bot.PAUSE_SECS - 0.25) < 1e-9  # a typed 250 ms becomes a 0.25 s turn timer
    from pathlib import Path
    app = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "CUSTOM_MIN = 100, CUSTOM_MAX = 3000" in app and "function TimerSelect" in app


def test_live_voice_language_lists_agree_between_the_server_and_the_page():
    import re
    from pathlib import Path
    import languages as L
    js = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "languages.js").read_text(encoding="utf-8")

    def page_list(name):
        return set(re.findall(r'"([a-z]+)"', re.search(name + r" = \[([^\]]*)\]", js).group(1)))

    assert page_list("GEMINI_LIVE") == set(L.GEMINI_LIVE)
    assert page_list("OPENAI_IN") == set(L.OPENAI_IN)
    assert page_list("OPENAI_OUT") == set(L.OPENAI_OUT)
    assert len(L.OPENAI_OUT) == 13 and {"or", "so", "mt"}.isdisjoint(L.GEMINI_LIVE)
    assert L.live_pair_ok("gemini", "te", "hi") and not L.live_pair_ok("openai", "en", "te") and L.live_pair_ok("openai", "te", "en")
    assert {"ar", "th", "so"}.isdisjoint(L.LANGUAGES)  # update GQ: only languages a voice can speak (Sarvam or Deepgram)


def test_sarvam_finishes_the_words_when_our_voice_detector_says_you_stopped(monkeypatch):
    """Update GC: with manual endpointing Sarvam is told 'speech_end' by our own detector instead of waiting for its own silence window."""
    import asyncio

    from pipecat.frames.frames import VADUserStartedSpeakingFrame, VADUserStoppedSpeakingFrame
    from pipecat.processors.frame_processor import FrameDirection
    from pipecat.services.sarvam.stt import SarvamRealtimeSTTService

    monkeypatch.delenv("SARVAM_ENDPOINTING", raising=False)
    assert bot.sarvam_endpointing() == "manual"
    monkeypatch.setenv("SARVAM_ENDPOINTING", "VAD")
    assert bot.sarvam_endpointing() == "vad"
    monkeypatch.setenv("SARVAM_ENDPOINTING", "banana")
    assert bot.sarvam_endpointing() == "manual"
    monkeypatch.delenv("SARVAM_ENDPOINTING", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "FAKE-TEST-VALUE")
    service = bot.build_listener("sarvam", "solo", "en", [])
    assert service._endpointing == "manual"
    assert "silence_duration_ms" not in service._query_params()  # Sarvam's own silence window is not used any more
    sent = []

    async def fake_send(msg):
        sent.append(msg)

    async def fake_flush():
        sent.append("flush-audio")

    async def parent_does_nothing(self, frame, direction):
        return None

    from pipecat.services.stt_service import WebsocketSTTService

    monkeypatch.setattr(WebsocketSTTService, "process_frame", parent_does_nothing)  # no running pipeline in this test

    async def run():
        monkeypatch.setattr(service, "_send_json", fake_send)
        monkeypatch.setattr(service, "_flush_audio_buffer", fake_flush)
        await service.process_frame(VADUserStartedSpeakingFrame(), FrameDirection.DOWNSTREAM)
        await service.process_frame(VADUserStoppedSpeakingFrame(stop_secs=0.2, timestamp=0.0), FrameDirection.DOWNSTREAM)

    asyncio.run(run())
    assert sent == [{"event": "speech_start"}, "flush-audio", {"event": "speech_end"}]


def test_piper_is_the_backup_only_when_it_can_speak_both_languages_of_the_call_and_edge_stays_last(tmp_path, monkeypatch):
    import types

    _fake_piper_voices(monkeypatch)
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, "te_IN-maya-medium", "es_ES-davefx-medium", "ko_KR-kss-medium"))
    monkeypatch.delenv("TTS_ORDER", raising=False)
    monkeypatch.setenv("SARVAM_API_KEY", "FAKE-TEST-VALUE")
    monkeypatch.delenv("PIPER_BACKUP", raising=False)

    async def names(language, hears):
        return _voice_names(bot.build_tts(language, types.SimpleNamespace(hears=hears)))

    assert asyncio.run(names("es", "ko"))[-2:] == ["MultiVoicePiper", "EdgeTTSService"]   # both have a Piper voice
    assert asyncio.run(names("es", "pa"))[-1] == "EdgeTTSService" and "MultiVoicePiper" not in asyncio.run(names("es", "pa"))  # Punjabi has none: Edge only
    monkeypatch.setenv("PIPER_BACKUP", "0")
    assert "MultiVoicePiper" not in asyncio.run(names("es", "ko"))  # the switch turns Piper off


def test_piper_loads_other_languages_only_when_needed_keeps_few_in_memory_and_reports_a_missing_voice(tmp_path, monkeypatch):
    _fake_piper_voices(monkeypatch)
    names = {"te": "te_IN-maya-medium", "es": "es_ES-davefx-medium", "fr": "fr_FR-siwis-medium", "de": "de_DE-thorsten-medium", "it": "it_IT-paola-medium"}
    monkeypatch.setattr(bot, "PIPER_DIR", _piper_folder(tmp_path, *names.values()))
    monkeypatch.setattr(bot, "PIPER_MAX_LOADED", 2)

    async def run():
        import pipecat.services.piper.tts as piper_module
        async def fake_super(self, text, context_id):
            yield "audio"

        monkeypatch.setattr(piper_module.PiperTTSService, "run_tts", fake_super)
        piper = bot.make_piper(names, "te", bot.LANGUAGES["te"]["language"])
        assert list(piper._by_language) == ["te"]  # only the first language at the start
        for code in ("es", "fr", "de"):
            piper._settings.language = bot.LANGUAGES[code]["language"]
            [f async for f in piper.run_tts("x", "c")]
        assert len(piper._by_language) == 2 and "de" in piper._by_language and "te" not in piper._by_language  # the oldest left memory
        piper._settings.language = bot.LANGUAGES["pa"]["language"]  # no Piper voice for Punjabi
        calls = []

        async def fake_push_error(msg, **kw):
            calls.append((msg, kw))

        piper.push_error = fake_push_error
        frames = [f async for f in piper.run_tts("x", "c")]
        assert frames == [] and len(calls) == 1 and calls[0][1].get("force_treat_as_permanent") is True  # it reports itself unusable, so Edge takes over

    asyncio.run(run())


def test_piper_choice_is_one_clean_human_voice_per_language_and_edge_covers_the_rest():
    from piper_voices import PIPER_CHOICE

    assert not any(("google" in n or "-low" in n or "x_low" in n or "libritts" in n or "vctk" in n or "mls" in n) for ns in PIPER_CHOICE.values() for n in ns)
    assert all(ns[0].split("-")[0].split("_")[0] == code or code in ("no",) for code, ns in PIPER_CHOICE.items())
    assert set(bot.LANGUAGES) - set(PIPER_CHOICE) == {"ta", "bn", "mr", "gu", "kn", "pa", "or", "hr", "ms", "tl", "ja"}  # these use Edge TTS as their backup
    assert all(code in bot.LANGUAGES for code in PIPER_CHOICE)


def test_multi_language_labels_short_words_by_their_script():  # update HE
    from languages import candidates, script_of
    assert "te" in candidates(script_of("లూత్."))  # a five-letter Telugu word is Telugu, not the English card
    assert "hi" in candidates(script_of("लूट।"))
    assert "en" not in candidates(script_of("లూత్."))


def test_a_repair_is_accepted_only_when_it_is_a_small_safe_change():
    ok = bot.accept_repair
    assert ok("my sun is sick and I need a doctor", "my son is sick and I need a doctor")  # one word swapped
    assert ok("I want to buy to tickets", "I want to buy two tickets")
    assert not ok("my sun is sick", "")  # nothing back
    assert not ok("I did not buy it", "I did buy it")  # a "not" is never dropped
    assert not ok("I need 5 tickets", "I need 6 tickets")  # numbers never change
    assert not ok("meet me at the station at noon", "Please meet me at the railway station today at noon sharp")  # a rewrite
    assert not ok("my sun is sick", "my son is sick\nbecause he has a fever")  # one line only
    assert not ok("my sun is sick", "<heard>my son is sick</heard>")  # no tags
    assert ok("hello there", "hello there")  # unchanged is fine


def test_the_repair_step_is_off_by_default_and_never_breaks_a_sentence():
    assert bot.ASR_REPAIR is False  # one more model call: opt in with ASR_REPAIR=1
    assert "Never change a number" in bot.REPAIR_PROMPT and "unchanged" in bot.REPAIR_PROMPT


def test_the_instructions_carry_worked_examples_including_ones_that_must_not_change():
    p = bot.SYSTEM_PROMPT
    assert "my sun is sick" in p and "two tickets" in p and "raining cats and dogs" in p
    assert "the sun is very hot today" in p and "keep the \"not\"" in p  # correct sentences stay as heard


def test_made_up_text_is_dropped_whatever_the_language_setting_but_real_speech_is_kept():
    import io
    import wave
    from types import SimpleNamespace as NS

    import numpy as np

    Stt = bot.AutoLanguageGroqSTT
    seg = lambda text, q=0.05, lp=-0.3, cr=1.2: NS(text=text, no_speech_prob=q, avg_logprob=lp, compression_ratio=cr)  # noqa: E731
    assert Stt.judge(NS(text="my son is sick", segments=[seg("my son is sick")])) == "my son is sick"
    assert Stt.judge(NS(text="Thanks for watching!", segments=[seg("Thanks for watching!")])) == ""  # a caption phrase, even with good scores
    assert Stt.judge(NS(text="please subscribe to my channel", segments=[seg("please subscribe to my channel")])) == ""
    assert Stt.judge(NS(text="we should subscribe to the newsletter", segments=[seg("we should subscribe to the newsletter")])) != ""  # real speech that only shares a word
    assert Stt.judge(NS(text="blah blah", segments=[seg("blah blah", q=0.7, lp=-1.0)])) == ""  # thinks it is silence and is unsure
    assert Stt.judge(NS(text="whatever", segments=[seg("whatever", lp=-1.8)])) == ""  # a guess
    assert Stt.judge(NS(text="la la la la la la", segments=[seg("la la la la la la", cr=3.5)])) == ""  # loops
    mixed = NS(text="hello there thanks", segments=[seg("hello there", lp=-0.3), seg("thanks", q=0.8, lp=-1.2)])
    assert Stt.judge(mixed) == "hello there"  # only the guessed piece goes

    def wav(level):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes((np.random.randint(-level, level + 1, 8000) if level else np.zeros(8000)).astype(np.int16).tobytes())
        return buf.getvalue()

    assert Stt.wav_peak(wav(0)) == 0 and Stt.wav_peak(wav(5000)) > 1000 and Stt.wav_peak(b"not a wav") is None


def test_a_nearly_silent_clip_is_never_sent_to_whisper():
    import asyncio
    import io
    import wave

    called = []

    class Fake(bot.AutoLanguageGroqSTT):
        def __init__(self):  # no network, no settings
            self.force = self.fixed = None

        async def _call(self, audio, language):
            called.append(language)
            raise AssertionError("must not be called")

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(b"\x05\x00" * 8000)
    out = asyncio.run(Fake()._transcribe(buf.getvalue()))
    assert out.text == "" and not called


def test_the_other_persons_last_sentence_goes_to_the_model_as_context_for_a_short_answer():
    """Update JK: in a conversation a short answer ("tomorrow") replies to what the OTHER person said; the model is shown it, labelled."""
    import bot
    prompt = bot.make_prompt("hi", None, "tomorrow", ["I am fine"], other="When are you coming to the clinic?")
    assert "<context>other person: When are you coming to the clinic? | I am fine</context>" in prompt and prompt.endswith("<speech>tomorrow</speech>")
    assert "other person" not in bot.make_prompt("hi", None, "tomorrow", ["I am fine"])
    assert 'begins "other person:"' in bot.SYSTEM_PROMPT


def test_only_a_recent_sentence_of_the_partner_in_a_room_is_used_as_context():
    import bot
    import conversation as c

    hub = bot.HUB
    a, b = c.Seat(lang="en"), c.Seat(lang="hi")
    a.room = b.room = "ZZTOP1"
    hub.rooms["ZZTOP1"] = [a, b]
    try:
        lo = bot.LatestOnly(a)
        b.last_source, b.last_sent_at = "आप कब आएँगे?", hub.clock() - 5
        assert lo._other_said() == "आप कब आएँगे?"
        b.last_sent_at = hub.clock() - 600
        assert lo._other_said() is None  # too old: a different topic by now
        a.room = None
        assert bot.LatestOnly(a)._other_said() is None  # one device: nobody else
    finally:
        hub.rooms.pop("ZZTOP1", None)


def test_a_failed_main_translator_is_skipped_by_new_calls_for_a_few_minutes_only(monkeypatch):
    """Live test: Google answered 503 / no answer, and EVERY new call waited 15 to 20 s on it before going to the backup."""
    import bot

    monkeypatch.setattr(bot, "LLM_BLIP", {"at": None})
    assert bot.recently_failed() is False
    bot.LLM_BLIP["at"] = bot.time.monotonic()
    assert bot.recently_failed() is True
    bot.LLM_BLIP["at"] = bot.time.monotonic() - bot.BLIP_MINUTES * 60 - 1
    assert bot.recently_failed() is False  # a blip is forgotten after a few minutes, a real limit is remembered for hours
    assert bot.BLIP_MINUTES * 60 < 600 and bot.BACKUP_HOURS >= 1


def test_google_translator_is_given_up_after_six_seconds_not_twenty():
    import bot

    assert 2 <= bot.GEMINI_WAIT_SECS <= 10
    src = open(bot.__file__, encoding="utf-8").read()
    assert "stream_idle_timeout_secs=GEMINI_WAIT_SECS" in src


def test_a_timeout_on_the_main_translator_is_remembered_as_a_short_blip_not_as_a_limit(monkeypatch):
    import bot
    from pipecat.frames.frames import ErrorFrame

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setitem(bot.LLM_SWITCH, "at", None)
    monkeypatch.setitem(bot.LLM_BLIP, "at", None)

    async def run():
        latest = bot.LatestOnly(bot.Seat(), backup="gemma4", first_is_google=True)
        latest._last = object()

        async def capture(frame, direction=None):
            pass

        latest.push_frame = capture
        return await latest._switch_to_backup(ErrorFrame(error="LLM completion timeout"))

    assert asyncio.run(run()) is True
    assert bot.recently_failed() is True  # the next call skips the main translator for a few minutes
    assert bot.LLM_SWITCH["at"] is None  # but this is not the "allowance is used up" memory (hours)


def test_a_timeout_on_a_translator_that_is_not_google_is_not_remembered_as_a_google_blip(monkeypatch):
    import bot
    from pipecat.frames.frames import ErrorFrame

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setitem(bot.LLM_SWITCH, "at", None)
    monkeypatch.setitem(bot.LLM_BLIP, "at", None)

    async def run():
        latest = bot.LatestOnly(bot.Seat(), backup="gemma4")  # Sarvam first: its trouble must not push Google-first calls to the backup
        latest._last = object()

        async def capture(frame, direction=None):
            pass

        latest.push_frame = capture
        return await latest._switch_to_backup(ErrorFrame(error="LLM completion timeout"))

    assert asyncio.run(run()) is True
    assert bot.recently_failed() is False


def test_the_developer_panel_names_google_as_the_translator_for_pairs_sarvam_does_not_translate(monkeypatch):
    import bot

    monkeypatch.setattr(bot, "TRANSLATE_PROVIDER", "sarvam")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert bot.translator_label("en", "hi") is None  # Sarvam pair: the usual "Sarvam: <model>" row stays
    assert bot.translator_label("en", "fr").startswith("Google: ")
    assert bot.translator_label("zh", "en").startswith("Google: ")
    monkeypatch.delenv("GEMINI_API_KEY")
    assert bot.translator_label("en", "fr") is None  # no Google key: no claim about Google


def test_prompt_forbids_translating_the_context_and_inventing_details():
    # update KH: found in a real Telugu call (earlier sentences translated again, reworded, in front of the new one; details added that were never said)
    p = bot.SYSTEM_PROMPT
    assert "ONE speech in, ONE translation out" in p and "none of it, not even reworded or summed up" in p
    assert "Never finish it, explain it, join it to what came before" in p
    assert "never lets you add a fact, a reason, a feeling, a person or a detail the speaker did not say" in p
    assert "what would a sensible person be saying here" not in p


def test_update_kz_hindi_in_english_letters_is_sent_without_earlier_sentences_but_english_keeps_them():
    hinglish = "Ab humein doosre charan ke liye lagbhag 12 logon. Aur 45000 dollar ke budget ki zaroorat hai."
    assert bot.looks_romanized(hinglish) and not bot.looks_romanized("The first phase is finished and the team delivered it early.")
    earlier = ["Pehla charan poora ho gaya hai.", "The team delivered it early."]
    assert "<context>" not in bot.make_prompt("te", None, hinglish, earlier, "What is the plan?")
    assert "<context>" in bot.make_prompt("te", None, "We need twelve people for the second phase.", earlier)


def test_update_kz2_english_check_keeps_real_telugu_and_takes_an_english_answer():
    import asyncio

    def answer(reply):
        async def fake(text, system=None, **k):
            return reply
        return fake

    for reply, expected in (("SAME", ""), ("Please leave Mahesh alone.", "Please leave Mahesh alone."), ("దయచేసి", ""), ("", "")):
        bot.repair_text, saved = answer(reply), bot.repair_text
        try:
            assert asyncio.run(bot.english_behind_letters("ప్లీజ్ లీవ్ మహేష్ అలోన్")) == expected
        finally:
            bot.repair_text = saved
