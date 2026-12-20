"""Server health meter: one log line every few seconds while a call is busy.

Shows how much CPU the server uses and whether the event loop falls behind. If the
loop falls behind, audio packets leave late and the voice sounds slow and broken.
"""
import asyncio
import time

from loguru import logger

WINDOW_SECS = 5.0
TICK_SECS = 0.05
QUIET_CPU_PCT = 3.0  # do not log when the server is idle


def read_throttle():
    """(periods throttled, ms throttled) from the container's CPU limit, or None."""
    try:
        vals = {}
        with open("/sys/fs/cgroup/cpu.stat") as f:
            for line in f:
                k, _, v = line.partition(" ")
                vals[k] = int(v)
        return vals.get("nr_throttled", 0), vals.get("throttled_usec", 0) / 1000.0
    except Exception:
        return None


def format_line(cpu_pct, lags_ms, throttle_delta):
    worst = max(lags_ms) if lags_ms else 0.0
    avg = sum(lags_ms) / len(lags_ms) if lags_ms else 0.0
    late = sum(1 for x in lags_ms if x > 100)
    text = f"PERF cpu={cpu_pct:.0f}% of one core, loop delay avg={avg:.0f}ms worst={worst:.0f}ms, ticks over 100ms={late}"
    if throttle_delta is not None:
        text += f", CPU-limit throttled {throttle_delta[0]}x for {throttle_delta[1]:.0f}ms"
    return text


def verdict(worst_ms, throttled_ms, window_ms):
    """One word for the page: is the server keeping up?"""
    if worst_ms > 250 or throttled_ms > 0.25 * window_ms:
        return "struggling"
    if worst_ms > 100 or throttled_ms > 0.05 * window_ms:
        return "strained"
    return "healthy"


async def monitor(report=None):
    """Log a PERF line every few seconds. If `report` is given, also hand it the numbers (the page shows them)."""
    loop = asyncio.get_running_loop()
    while True:
        cpu0, wall0, thr0 = time.process_time(), time.monotonic(), read_throttle()
        lags = []
        while time.monotonic() - wall0 < WINDOW_SECS:
            t = loop.time()
            await asyncio.sleep(TICK_SECS)
            lags.append(max(0.0, (loop.time() - t - TICK_SECS) * 1000))
        wall = time.monotonic() - wall0
        cpu_pct = (time.process_time() - cpu0) / wall * 100
        thr1 = read_throttle()
        delta = (thr1[0] - thr0[0], thr1[1] - thr0[1]) if thr0 and thr1 else None
        if cpu_pct >= QUIET_CPU_PCT:
            logger.info(format_line(cpu_pct, lags, delta))
        if report is not None:
            worst = max(lags) if lags else 0.0
            thr_ms = delta[1] if delta else 0.0
            try:
                await report(
                    {
                        "type": "server-health",
                        "cpu": round(cpu_pct),
                        "worst_delay_ms": round(worst),
                        "throttled_ms": round(thr_ms),
                        "window_ms": round(wall * 1000),
                        "verdict": verdict(worst, thr_ms, wall * 1000),
                    }
                )
            except Exception as e:  # the readout must never disturb a call
                logger.debug(f"health report not sent: {e}")
