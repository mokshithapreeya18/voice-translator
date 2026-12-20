"""Two people, one conversation.

Each person opens the page and joins the same room code. Each of them has their own full pipeline on the
server (speech recognition, translation, voice). What changes in a room is where the translated voice goes:
it is sent to the OTHER person's connection, not back to the speaker.

    A's microphone -> A's pipeline (A's language -> B's language) -> RoomLink -> B's injector -> B's speaker

Nothing here talks to the network. The pieces are small so they can be tested without any service.
"""
import re
import time
from typing import Awaitable, Callable, Optional

from loguru import logger
from pipecat.frames.frames import (
    InterruptionFrame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMTextFrame,
    StartFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

CODE_RE = re.compile(r"^[A-Z0-9]{4,8}$")
ROOM_SIZE = 2


def normalize_code(raw) -> Optional[str]:
    """A room code is 4 to 8 letters or digits. Case and spaces do not matter. Returns None if it is not valid."""
    code = re.sub(r"\s+", "", str(raw or "")).upper()
    return code if CODE_RE.match(code) else None


class RoomFull(Exception):
    """The room already has two people."""


class Participant:
    """One person's connection, as far as the room is concerned."""

    def __init__(self, injector: "PeerInjector" = None):
        self.lang = "en"
        self.gender = "unspecified"
        self.pace = "normal"
        self.room: Optional["Room"] = None
        self.injector = injector
        # Both are set by the bot once its pipeline exists.
        self.notify: Callable[[dict], Awaitable[None]] = _nothing
        self.apply: Callable[[], Awaitable[None]] = _nothing


async def _nothing(*_args, **_kwargs):
    return None


class Room:
    def __init__(self, code: str):
        self.code = code
        self.members: list[Participant] = []


class Rooms:
    def __init__(self):
        self._rooms: dict[str, Room] = {}

    def __len__(self):
        return len(self._rooms)

    def join(self, code: str, who: Participant) -> Room:
        if who.room is not None:
            self.leave(who)
        room = self._rooms.get(code)
        if room is None:
            room = self._rooms[code] = Room(code)
        if len(room.members) >= ROOM_SIZE:
            raise RoomFull(code)
        room.members.append(who)
        who.room = room
        return room

    def leave(self, who: Participant) -> Optional[Room]:
        """Takes the person out. Returns the room if someone is still in it (they need to be told)."""
        room = who.room
        if room is None:
            return None
        who.room = None
        if who in room.members:
            room.members.remove(who)
        if not room.members:
            self._rooms.pop(room.code, None)
            return None
        return room

    @staticmethod
    def peer(who: Participant) -> Optional[Participant]:
        if who.room is None:
            return None
        others = [m for m in who.room.members if m is not who]
        return others[0] if others else None

    def blocked(self, who: Participant) -> Optional[str]:
        """Why this person's speech cannot be translated right now: 'alone', 'same', or None when it can."""
        if who.room is None:
            return None
        other = self.peer(who)
        if other is None:
            return "alone"
        if other.lang == who.lang:
            return "same"
        return None

    def target_for(self, who: Participant) -> str:
        """The language this person's speech is translated into: the other person's language."""
        other = self.peer(who)
        if other is not None and other.lang != who.lang:
            return other.lang
        # Nobody to translate for yet; keep the pipeline valid with any other language.
        return "hi" if who.lang == "en" else "en"

    def state_for(self, who: Participant) -> dict:
        other = self.peer(who)
        return {
            "type": "room-state",
            "room": who.room.code if who.room else None,
            "peer": other is not None,
            "peer_lang": other.lang if other else None,
            "problem": self.blocked(who),
        }

    async def sync(self, room: Optional[Room]) -> None:
        """Tell everyone in the room where things stand, and point each pipeline at the other person's language."""
        if room is None:
            return
        for member in list(room.members):
            try:
                await member.apply()
                await member.notify(self.state_for(member))
            except Exception as e:  # one broken connection must not stop the other person's update
                logger.warning(f"room update failed for one person: {e}")


ROOMS = Rooms()


class PeerInjector(FrameProcessor):
    """Sits just before this person's output. Passes everything through, and lets the other person's
    pipeline put the translated voice in front of this person's speaker."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.started = False

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, StartFrame):
            self.started = True
        await self.push_frame(frame, direction)

    async def inject(self, frame) -> bool:
        if not self.started:
            return False
        await self.push_frame(frame, FrameDirection.DOWNSTREAM)
        return True


class RoomLink(FrameProcessor):
    """After the voice. Alone, everything passes on to the speaker's own output. In a room, the translated
    voice is handed to the other person instead (and dropped if there is nobody to hear it)."""

    def __init__(self, me: Participant, rooms: Rooms = ROOMS, on_latency=None, clock=time.monotonic, **kwargs):
        super().__init__(**kwargs)
        self.me = me
        self.rooms = rooms
        self._on_latency = on_latency  # async callable(seconds): speaker stopped -> first translated sound handed over
        self._clock = clock
        self._stopped_at = None

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, UserStoppedSpeakingFrame):
            self._stopped_at = self._clock()
        if self.me.room is not None and isinstance(frame, (TTSAudioRawFrame, TTSStartedFrame, TTSStoppedFrame)):
            other = self.rooms.peer(self.me)
            if other is not None and other.injector is not None and not self.rooms.blocked(self.me):
                delivered = await other.injector.inject(frame)
                if delivered and isinstance(frame, TTSAudioRawFrame) and self._stopped_at is not None:
                    seconds, self._stopped_at = self._clock() - self._stopped_at, None
                    if self._on_latency:
                        await self._on_latency(seconds)
            return  # never back to the speaker
        await self.push_frame(frame, direction)


class RoomGate(FrameProcessor):
    """Stops a translation request that could not be heard anyway (nobody else in the room, or the same
    language on both sides). Saves the free translation quota."""

    def __init__(self, me: Participant, rooms: Rooms = ROOMS, **kwargs):
        super().__init__(**kwargs)
        self.me = me
        self.rooms = rooms

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame) and self.rooms.blocked(self.me):
            logger.info(f"ROOM skipped a translation ({self.rooms.blocked(self.me)})")
            return
        await self.push_frame(frame, direction)


class PeerTranscript(FrameProcessor):
    """After speech recognition: show what was said on the other person's screen too."""

    def __init__(self, me: Participant, rooms: Rooms = ROOMS, **kwargs):
        super().__init__(**kwargs)
        self.me = me
        self.rooms = rooms

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame) and frame.text.strip():
            other = self.rooms.peer(self.me)
            if other is not None and not self.rooms.blocked(self.me):
                await other.notify({"type": "peer-original", "text": frame.text.strip(), "lang": self.me.lang})
        await self.push_frame(frame, direction)


class PeerTranslation(FrameProcessor):
    """After translation: show the translated sentence on the other person's screen once it is complete."""

    def __init__(self, me: Participant, rooms: Rooms = ROOMS, **kwargs):
        super().__init__(**kwargs)
        self.me = me
        self.rooms = rooms
        self._parts: list[str] = []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMTextFrame):
            self._parts.append(frame.text)
        elif isinstance(frame, LLMFullResponseEndFrame):
            text = "".join(self._parts).strip()
            self._parts = []
            other = self.rooms.peer(self.me)
            if text and other is not None and not self.rooms.blocked(self.me):
                await other.notify({"type": "peer-translation", "text": text, "lang": other.lang})
        elif isinstance(frame, InterruptionFrame):
            self._parts = []
        await self.push_frame(frame, direction)
