"""OpenAI speech to speech (update FN): `gpt-realtime-translate` over a WebSocket, shaped like the Google session that direct.py already knows.

direct.py talks to "a session" with `send_realtime_input(audio=Blob)` and `async for message in session.receive()`, where a message looks
like Google's (server_content.input_transcription / output_transcription / model_turn.parts[].inline_data). This module opens OpenAI's
translation endpoint and turns its events into messages of that shape, so the same DirectInterpreter (bubbles, voice hold, reconnects,
Developer report) runs on either model.

What OpenAI's own page says (developers.openai.com, "Realtime translation"): endpoint wss://api.openai.com/v1/realtime/translations?model=...,
one session per target language, audio in as base64 PCM16 mono 24 kHz (this app sends 16 kHz, so it is resampled here), audio out as PCM16 24 kHz,
events session.input_transcript.delta / session.output_transcript.delta / session.output_audio.delta, `session.close` ends a session, the session
has an `expires_at`. The model takes no voice or prompt setting, so there is no voice choice and no voice copy for it (nothing for the page to offer).

Not proven live (no key could be used from the build machine): the real event stream, the first-sentence delay, voice quality.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import time
from types import SimpleNamespace as NS

import numpy as np
from loguru import logger

from languages import LANGUAGES, candidates, script_of

URL = "wss://api.openai.com/v1/realtime/translations?model={model}"
IN_RATE = 16000  # what direct.py sends
WIRE_RATE = 24000  # what OpenAI wants
EXPIRY_MARGIN = 45.0  # seconds before the session's expires_at at which the connection is called "about to end" (direct.py then opens a new one at the next speech)
HEARD_KEEP = 2.5  # seconds an input language guess is trusted for the echo guard


def resample_16k_to_24k(pcm: bytes) -> bytes:
    """16-bit mono PCM, 16 kHz -> 24 kHz by straight-line interpolation (speech only: fine for a recogniser and a translator)."""
    if len(pcm) < 4:
        return pcm
    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    n_out = int(round(len(x) * WIRE_RATE / IN_RATE))
    pos = np.arange(n_out, dtype=np.float32) * (IN_RATE / WIRE_RATE)
    y = np.interp(pos, np.arange(len(x), dtype=np.float32), x)
    return np.clip(y, -32768, 32767).astype("<i2").tobytes()


def script_languages(text: str) -> list:
    """The offered languages written in the script of this text (empty for Latin letters or no letters: the letters cannot tell)."""
    script = script_of(text)
    return [] if script in (None, "latin") else candidates(script)


def detected_language(text: str) -> str | None:
    """The language of a piece of the source transcript when its letters decide it (Telugu script -> te); None for Latin letters or shared scripts."""
    script = script_of(text)
    if script in (None, "latin"):
        return None
    found = candidates(script)
    return found[0] if len(found) == 1 else None


def _msg(**content) -> NS:
    return NS(go_away=None, server_content=NS(**content))


class OpenAITranslateSession:
    """One open translation WebSocket for one target language."""

    def __init__(self, ws, target: str, source: str | None, clock=time.monotonic):
        self._ws, self.target, self.source, self._clock = ws, target, source, clock
        self.expires_at: float | None = None  # unix time from session.created
        self._warned_end = False
        self._heard: tuple[list, float] | None = None  # (languages the latest source words could be, when): the echo guard
        self.events_seen: dict[str, int] = {}

    async def configure(self):
        # Update GC: only what OpenAI's page documents (the target language). The model finds the spoken language by itself, and its source words come
        # as session.input_transcript.delta without any setting. Before, a Whisper transcription block was added with the OTHER language of the pair
        # as a hint: on one device that hint was wrong for every sentence spoken in the second language (words written in the wrong language, and the
        # guard below misled). OPENAI_TRANSCRIBE=1 puts the old block back.
        audio: dict = {"output": {"language": self.target}}
        if os.getenv("OPENAI_TRANSCRIBE", "0") == "1":
            audio["input"] = {"transcription": {"model": "gpt-realtime-whisper", **({"language": self.source} if self.source else {})}}
        await self._ws.send(json.dumps({"type": "session.update", "session": {"audio": audio}}))

    async def send_realtime_input(self, audio=None, audio_stream_end=None, **_ignored):
        """audio: an object with `.data` (16 kHz PCM16). The end-of-speech marker is not sent: the stream is continuous and `session.close` would end the session."""
        data = getattr(audio, "data", None)
        if not data:
            return
        await self._ws.send(json.dumps({"type": "session.input_audio_buffer.append", "audio": base64.b64encode(resample_16k_to_24k(bytes(data))).decode()}))

    def _echo(self) -> bool:
        """True when the words just heard were already in this connection's own target language: there is nothing to translate, and whatever comes back
        would be the same speech repeated (one device runs a connection per language and both hear everything)."""
        if self._heard is None:
            return False
        langs, at = self._heard
        return self.target in langs and self._clock() - at < HEARD_KEEP

    async def receive(self):
        while True:
            timeout = None
            if self.expires_at and not self._warned_end:
                timeout = max(0.5, self.expires_at - EXPIRY_MARGIN - time.time())
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=timeout)
            except asyncio.TimeoutError:
                self._warned_end = True
                yield NS(go_away=NS(time_left="soon"), server_content=None)
                continue
            if isinstance(raw, (bytes, bytearray)):
                continue
            try:
                ev = json.loads(raw)
            except ValueError:
                continue
            kind = ev.get("type", "")
            self.events_seen[kind] = self.events_seen.get(kind, 0) + 1
            if kind == "session.created":
                self.expires_at = (ev.get("session") or {}).get("expires_at")
            elif kind == "session.input_transcript.delta":
                text = ev.get("delta") or ""
                lang = detected_language(text)
                langs = script_languages(text)
                if langs:
                    self._heard = (langs, self._clock())
                if text:
                    yield _msg(input_transcription=NS(text=text, language_code=lang))
            elif kind == "session.output_transcript.delta":
                text = ev.get("delta") or ""
                if text and not self._echo():
                    yield _msg(output_transcription=NS(text=text))
            elif kind == "session.output_audio.delta":
                try:
                    pcm = base64.b64decode(ev.get("delta") or "")
                except ValueError:
                    continue
                if pcm and not self._echo():
                    yield _msg(model_turn=NS(parts=[NS(inline_data=NS(data=pcm))]))
            elif kind == "error":
                err = ev.get("error") or {}
                logger.warning(f"OPENAI [{self.target}]: error event: {err.get('type')} {err.get('code')}: {str(err.get('message'))[:200]}")
            elif kind == "session.closed":
                raise ConnectionError("the translation session was closed")

    async def aclose(self):
        with contextlib.suppress(Exception):
            await self._ws.send(json.dumps({"type": "session.close"}))
        with contextlib.suppress(Exception):
            await self._ws.close()


class _Connect:
    def __init__(self, api_key: str, model: str, target: str, source: str | None):
        self.api_key, self.model, self.target, self.source = api_key, model, target, source
        self._session: OpenAITranslateSession | None = None

    async def __aenter__(self):
        from websockets.asyncio.client import connect

        ws = await connect(
            URL.format(model=self.model),
            additional_headers={"Authorization": f"Bearer {self.api_key}"},
            max_size=None,
            open_timeout=15,
        )
        self._session = OpenAITranslateSession(ws, self.target, self.source)
        await self._session.configure()
        return self._session

    async def __aexit__(self, *exc):
        if self._session is not None:
            await self._session.aclose()
        return False


def openai_sessions(api_key: str, model: str = "gpt-realtime-translate"):
    """The `open_session` for DirectInterpreter, like google_sessions: open_session(target, source) -> async context manager that yields a session."""

    def open_session(target: str, source: str | None = None, also=None):
        src = None if also else (source if source in LANGUAGES else None)  # one device: both languages may be spoken, so no single-language hint
        logger.info(f"DIRECT [{target}]: opening OpenAI ({model}, source hint {src or 'off'})")
        return _Connect(api_key, model, target, src)

    return open_session


class FailoverSessions:
    """Backup between the two speech-to-speech models (update FP). `open_session(target, source)` tries the main model; if it cannot connect
    (key refused, no credit, service down) the other model is tried at once, and for `STICKY_SECS` new connections start with the model that
    worked. A connection that was open and drops is simply opened again by the link (the same rule applies then). With only one model there is
    no backup and the error goes up as before (the call then falls back to the standard engine)."""

    STICKY_SECS = 600.0

    def __init__(self, models: list, clock=time.monotonic, on_switch=None):
        self.models = models  # [(name, open_session), ...] best first
        self._clock, self._on_switch = clock, on_switch
        self._sticky_until = 0.0
        self._order = list(range(len(models)))
        self.current = models[0][0] if models else None
        self._failed_at: dict = {}

    def mark_failed(self, reason: str = "") -> bool:
        """The model that was answering was refused after it had connected (the limit or free allowance ended, the key was refused). True when the
        other model takes over from the next connection on; False when there is no other model, or it failed just as recently."""
        now = self._clock()
        self._failed_at[self.current] = now
        for index, (name, _factory) in enumerate(self.models):
            if name != self.current and now - self._failed_at.get(name, -1e9) > self.STICKY_SECS:
                logger.warning(f"DIRECT BACKUP: {self.current} was refused ({reason}); new connections use {name}")
                self._order = [index] + [i for i in range(len(self.models)) if i != index]
                self._sticky_until = now + self.STICKY_SECS
                self.current = name
                if self._on_switch:
                    with contextlib.suppress(Exception):
                        self._on_switch(name)
                return True
        return False

    def prefer(self, name: str) -> bool:
        """Update FY: the person chose this model during the call. New connections start with it (and stay on it until it fails). False when
        the model is not one of ours."""
        for index, (model, _factory) in enumerate(self.models):
            if model == name:
                self._order = [index] + [i for i in range(len(self.models)) if i != index]
                self._sticky_until = float("inf")
                self._failed_at.pop(name, None)
                if name != self.current:
                    self.current = name
                    if self._on_switch:
                        with contextlib.suppress(Exception):
                            self._on_switch(name)
                return True
        return False

    def __call__(self, target: str, source: str | None = None, also=None):
        return _FailoverConnect(self, target, source, also)

    def _ordered(self):
        if self._clock() < self._sticky_until:
            return list(self._order)
        return list(range(len(self.models)))

    def _worked(self, index: int, tried_first_failed: bool):
        name = self.models[index][0]
        if name != self.current:
            logger.warning(f"DIRECT BACKUP: speech to speech now runs on {name}")
            self.current = name
            if self._on_switch:
                with contextlib.suppress(Exception):
                    self._on_switch(name)
        if tried_first_failed:
            self._order = [index] + [i for i in range(len(self.models)) if i != index]
            self._sticky_until = self._clock() + self.STICKY_SECS


class _FailoverConnect:
    def __init__(self, owner: FailoverSessions, target: str, source: str | None, also=None):
        self.owner, self.target, self.source, self.also, self._cm = owner, target, source, also, None

    async def __aenter__(self):
        last = None
        order = self.owner._ordered()
        for n, index in enumerate(order):
            name, factory = self.owner.models[index]
            cm = factory(self.target, self.source, also=self.also) if self.also else factory(self.target, self.source)
            try:
                session = await cm.__aenter__()
            except Exception as e:  # noqa: BLE001
                last = e
                logger.warning(f"DIRECT [{self.target}]: {name} could not connect ({type(e).__name__}: {str(e)[:120]})" + ("; trying the other model" if n + 1 < len(order) else ""))
                continue
            self._cm = cm
            self.owner._worked(index, n > 0)
            return session
        raise last if last is not None else ConnectionError("no speech to speech model is set up")

    async def __aexit__(self, *exc):
        return await self._cm.__aexit__(*exc) if self._cm is not None else False
