"""Update JL: start translating while the person is still finishing the sentence (off unless SPECULATE=1).

A live interpreter does not wait for the last word. Here the recogniser's partial text is translated in the background once it has stopped changing for a
moment. When the final text arrives and it is the SAME words, the answer is already there: the model call (the biggest wait after the pause) is skipped.
If the person kept talking, the text differs and the background answer is thrown away: nothing is shown or spoken from a guess, so the page never flickers.
The price is extra translator calls (one per pause inside a sentence), so it stays off until asked for."""
from __future__ import annotations

import asyncio
import re
import time

_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)


def norm(text: str) -> str:
    """The words only: lower case, no punctuation, one space between them, so "Hello, there." and "hello there" are the same."""
    return " ".join(_NON_WORD.sub(" ", (text or "").lower()).split())


class Speculator:
    def __init__(self, translate, wait: float = 0.35, min_words: int = 4, keep: float = 20.0, clock=time.monotonic):
        self.translate = translate  # async (text, target) -> str ; may raise
        self.wait, self.min_words, self.keep, self.clock = wait, min_words, keep, clock
        self._timer = None
        self._runs: dict = {}  # (words, target) -> (task, started)
        self.calls = self.hits = 0

    def hear(self, text: str, target: str):
        """A partial text arrived. After it has stayed the same for `wait` seconds it is translated in the background."""
        words = norm(text)
        self._cancel_timer()
        if len(words.split()) < self.min_words or not target:
            return
        key = (words, target)
        if key in self._runs:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._timer = loop.create_task(self._fire(text, target, key))

    async def _fire(self, text, target, key):
        try:
            await asyncio.sleep(self.wait)
        except asyncio.CancelledError:
            return
        now = self.clock()
        for k, (t, started) in list(self._runs.items()):
            if now - started > self.keep or not t.done():
                if not t.done():
                    t.cancel()  # an older guess that is still running is no longer the latest one
                del self._runs[k]
        self.calls += 1
        self._runs[key] = (asyncio.get_running_loop().create_task(self._run(text, target)), now)

    async def _run(self, text, target):
        return await self.translate(text, target)

    def _cancel_timer(self):
        if self._timer is not None and not self._timer.done():
            self._timer.cancel()
        self._timer = None

    def final(self):
        """The sentence is final: a guess that has not started yet is no longer needed."""
        self._cancel_timer()

    async def take(self, text: str, target: str, timeout: float = 0.5):
        """The translation already made for exactly these words, or None (nothing was started, other words, too slow, or it failed). Used once."""
        entry = self._runs.pop((norm(text), target), None)
        if entry is None:
            return None
        task = entry[0]
        try:
            result = task.result() if task.done() else await asyncio.wait_for(asyncio.shield(task), timeout)
        except BaseException:  # noqa: BLE001  (timeout, cancelled or failed: the normal path translates it)
            return None
        result = (result or "").strip()
        if not result:
            return None
        self.hits += 1
        return result

    def reset(self):
        self._cancel_timer()
        for t, _ in self._runs.values():
            if not t.done():
                t.cancel()
        self._runs.clear()
