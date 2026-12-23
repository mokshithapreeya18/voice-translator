"""Real-browser test of the reconnect screens (one device). Not part of the server image.

What it does: starts the backend and a Chromium with a fake microphone, opens the page, starts a call, KILLS the backend, and prints what the
page shows every 2 s (it must say "Reconnecting (try n of 10)", keep Start disabled, show no stale error), then restarts the backend and checks
that the page is live again by itself. Second run: the backend stays down until all 10 attempts fail (the waits are shortened with ?retryscale=0.05, because the real ones add up to about 3 minutes); the page must then show one clear error and
Start must work again.

Needs: pip install playwright && playwright install chromium; the frontend running with `cd frontend && npx vite --port 5199`
(dev mode, because it uses ?media=wav, a test microphone that does not need Daily's servers).
Run from the repository root:  python scripts/e2e_reconnect.py   (SERVER_PYTHON=/path/to/python if the backend uses another environment)
Dummy keys are used: speech and translation services are NOT reached, so only the connection behaviour is tested, not translations.
"""
import os, subprocess, sys, time
from playwright.sync_api import sync_playwright

PAGE = os.getenv("PAGE_URL", "http://127.0.0.1:5199/?media=wav")
PAGE_FAST = PAGE + "&retryscale=0.05"
ENV = dict(os.environ, GROQ_API_KEY="x", DEEPGRAM_API_KEY="x", SARVAM_API_KEY="x", GEMINI_API_KEY="x")
ARGS = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]


def start_server():
    subprocess.Popen([os.getenv("SERVER_PYTHON", sys.executable), "serve.py", "--host", "127.0.0.1", "--port", "7860"], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    time.sleep(8)


def kill_server():
    subprocess.run(["pkill", "-9", "-f", "serve.py --host 127.0.0.1"])
    time.sleep(1)


def state(pg):
    start = pg.locator("button.start")
    return {
        "live": pg.locator("button.talk").count() > 0 and start.count() == 0,
        "start": (start.first.inner_text()[:12], start.first.is_disabled()) if start.count() else None,
        "notes": [x.inner_text().replace("\n", " ")[:60] for x in pg.locator(".warn-note,p.error").all()],
    }


def main():
    failures = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=ARGS)
        for run, down_secs in (("short outage", 14), ("long outage", 80)):
            kill_server(); start_server()
            ctx = b.new_context(viewport={"width": 420, "height": 860}, permissions=["microphone"])
            pg = ctx.new_page()
            pg.add_init_script("localStorage.langChosen='1'")
            pg.goto(PAGE_FAST if run == "long outage" else PAGE); time.sleep(1.5)
            pg.locator("button.start").first.click(); time.sleep(5)
            if not state(pg)["live"]:
                failures.append(f"{run}: the call did not start"); ctx.close(); continue
            kill_server()
            seen_retry, t0 = False, time.time()
            while time.time() - t0 < 90 and not (seen_retry and time.time() - t0 > down_secs + 20):
                time.sleep(2); st = state(pg)
                if any("Reconnecting" in n for n in st["notes"]):
                    seen_retry = True
                    if st["start"] and not st["start"][1]:
                        failures.append(f"{run}: Start was enabled while reconnecting")
                    if any("Could not reach" in n for n in st["notes"]):
                        failures.append(f"{run}: a stale error showed next to 'Reconnecting'")
                if seen_retry and time.time() - t0 > down_secs + 16 and run == "short outage":
                    break
                if run == "long outage" and st["start"] and not st["start"][1] and seen_retry and not any("Reconnecting" in n for n in st["notes"]):
                    break  # all attempts used
            if not seen_retry:
                failures.append(f"{run}: never showed 'Reconnecting'")
            start_server()
            if run == "short outage":
                time.sleep(25)
                if not state(pg)["live"]:
                    failures.append("short outage: did not come back by itself")
            else:
                st = state(pg)
                if not (st["start"] and not st["start"][1] and any("Could not reach" in n for n in st["notes"])):
                    failures.append(f"long outage: expected one error and an enabled Start, got {st}")
                pg.locator("button.start").first.click(); time.sleep(6)
                if not state(pg)["live"]:
                    failures.append("long outage: Start did not work afterwards")
            ctx.close()
        b.close()
    kill_server()
    print("FAILED:" if failures else "ALL OK", *failures, sep="\n  ")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
