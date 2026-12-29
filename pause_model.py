"""How likely is a pause inside a sentence to be longer than our wait? (update DN)

The three speed settings (Fast / Normally / Slowly) are meant to cover how long people pause in the middle of what they are saying. This script
turns published pause statistics into pause-length distributions and asks, for every setting and language, how much of each distribution the
wait covers. It reads the waits from the real Dispatcher, so the table cannot drift away from the code.

  python scripts/pause_model.py            prints the tables (copied into docs/PAUSE_RESEARCH.md)

Method, so it can be explained and challenged:
  1. Pause lengths in speech are close to log-normal (the logarithm of the length is bell-shaped): Demol, Verhelst and Verhoeve 2007 (log pause
     length well approximated by a bi-Gaussian, at slow, normal and fast rates); Campione and Veronis 2002 work with geometric means for the same reason.
  2. Each population below is fitted from numbers its authors published (mean and standard deviation, or median and mean).
  3. The fit is CHECKED against numbers it was not fitted to (the authors' own percentages of pauses over 500 ms and over 1000 ms).
  4. Coverage of a wait w = the share of pauses that are shorter than w, i.e. that the wait would join.
What this cannot tell you: nothing here is Hindi or Telugu (no such study was found), the populations are Dutch, English and Swedish conversation,
and "pause" in those studies includes the pause between two sentences, which does not matter for us (two sentences translated apart is fine) - so the
numbers are cautious for the pauses that do matter (inside a sentence)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def cdf(x: float, mu: float, sigma: float) -> float:
    """Share of pauses shorter than x seconds, for a log-normal with log-mean mu and log-spread sigma."""
    if x <= 0:
        return 0.0
    return 0.5 * (1 + math.erf((math.log(x) - mu) / (sigma * math.sqrt(2))))


def quantile(p: float, mu: float, sigma: float) -> float:
    # inverse of the normal CDF by bisection (no scipy needed)
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            lo = mid
        else:
            hi = mid
    return math.exp(mu + sigma * (lo + hi) / 2)


def fit_mean_sd(mean: float, sd: float):
    s2 = math.log(1 + (sd / mean) ** 2)
    return math.log(mean) - s2 / 2, math.sqrt(s2)


def fit_median_mean(median: float, mean: float):
    mu = math.log(median)
    s2 = 2 * (math.log(mean) - mu)
    return mu, math.sqrt(s2)


# name, what it is, fit (mu, sigma), published numbers it is checked against
POPULATIONS = {
    "P1": ("Fluent conversation, pauses INSIDE an utterance (Dutch)", fit_mean_sd(0.300, 0.210),
           "ten Bosch et al. 2005 (via Heldner & Edlund 2010, Table 2): mean 300 ms, median 280 ms, SD 210 ms", {"median": 0.280}),
    "P2": ("Conversation, pauses BETWEEN utterances of one turn (Dutch)", fit_mean_sd(0.520, 0.380),
           "ten Bosch et al. 2005 (same table): mean 520 ms, median 450 ms, SD 380 ms", {"median": 0.450}),
    "P3": ("Task dialogue, ALL pauses, English (HCRC Map Task, n=12,002)", fit_median_mean(0.580, 0.872),
           "Heldner & Edlund 2010, Table 7: median 580 ms, mean 872 ms; 56.0 % over 500 ms, 27.7 % over 1000 ms", {"over500": 0.560, "over1000": 0.277}),
    "P4": ("Task dialogue, ALL pauses, Swedish (Swedish Map Task, n=1,496)", fit_median_mean(0.640, 0.990),
           "Heldner & Edlund 2010, Table 7: median 640 ms, mean 990 ms; 59.6 % over 500 ms, 31.0 % over 1000 ms", {"over500": 0.596, "over1000": 0.310}),
}

SETTINGS = {"Fast": 0.7, "Normally": 1.0, "Slowly": 1.8}


def waits_from_code(lang: str, scale: float, extra: float):
    """The two waits that protect a sentence, in seconds of silence that are still joined, read from the real Dispatcher.
    first  = the sentence looks finished (full stop): only this wait protects it
    second = the sentence looks unfinished: this wait plus the extra wait for an unfinished sentence"""
    import conversation as c

    seat = c.Seat(lang=lang, hears="en" if lang != "en" else "hi")
    d = c.Dispatcher(seat, after_stop=0.2, fallback=0.9, patience=1.2, extra=extra, max_hold=15.0)
    d.scale = scale
    first = d.finished_wait()
    second = first + d.mid_sentence_wait()
    return first, second


def main():
    extra = float(os.getenv("INDIC_EXTRA_WAIT", "0.2"))
    print("## Check of the fits (fitted from mean and SD, or median and mean; compared with numbers the authors published but the fit did not use)\n")
    print("| Population | log-mean | log-spread | median of fit | published | over 500 ms (fit) | over 1000 ms (fit) |")
    print("|---|---|---|---|---|---|---|")
    for key, (name, (mu, sg), src, check) in POPULATIONS.items():
        med = math.exp(mu)
        pub = []
        if "median" in check:
            pub.append(f"median {check['median'] * 1000:.0f} ms")
        if "over500" in check:
            pub.append(f"{check['over500'] * 100:.1f} % over 500, {check['over1000'] * 100:.1f} % over 1000")
        print(f"| {key} {name} | {mu:.3f} | {sg:.3f} | {med * 1000:.0f} ms | {'; '.join(pub)} | {(1 - cdf(0.5, mu, sg)) * 100:.1f} % | {(1 - cdf(1.0, mu, sg)) * 100:.1f} % |")

    print("\n## Pause length by share of pauses (from the fits)\n")
    print("| Population | 90 % of pauses shorter than | 95 % | 99 % | 99.9 % |")
    print("|---|---|---|---|---|")
    for key, (name, (mu, sg), _, _) in POPULATIONS.items():
        print(f"| {key} | " + " | ".join(f"{quantile(p, mu, sg):.2f} s" for p in (0.90, 0.95, 0.99, 0.999)) + " |")

    print("\n## What each setting joins (waits read from the real Dispatcher; INDIC_EXTRA_WAIT %.2f s for Hindi and Telugu)\n" % extra)
    print("first = longest silence still joined when the text looks finished (full stop); second = when it looks unfinished (first + the extra wait).\n")
    print("| Setting | Language | first | second | " + " | ".join(f"{k} joined by first / second" for k in POPULATIONS) + " |")
    print("|---|---|---|---|" + "---|" * len(POPULATIONS))
    for sname, scale in SETTINGS.items():
        for lang in ("en", "hi"):
            first, second = waits_from_code(lang, scale, extra)
            cells = []
            for key, (_, (mu, sg), _, _) in POPULATIONS.items():
                cells.append(f"{cdf(first, mu, sg) * 100:.1f} % / {cdf(second, mu, sg) * 100:.1f} %")
            print(f"| {sname} | {'English' if lang == 'en' else 'Hindi / Telugu'} | {first:.2f} s | {second:.2f} s | " + " | ".join(cells) + " |")

    print("\n## Chance that ONE pause inside a sentence is longer than the wait (= the sentence is cut), by who is speaking and what the setting is\n")
    print("First wait only (the text looks finished: worst case). English, in per cent. Read a row as: if this kind of speaker pauses once in the middle of a sentence, how often is that sentence cut.\n")
    print("| Kind of speaker | Fast | Normally | Slowly |")
    print("|---|---|---|---|")
    for key in ("P1", "P2", "P3"):
        name, (mu, sg), _, _ = POPULATIONS[key]
        row = []
        for scale in SETTINGS.values():
            first, _ = waits_from_code("en", scale, extra)
            row.append(f"{(1 - cdf(first, mu, sg)) * 100:.1f} %")
        print(f"| {key}: {name} | " + " | ".join(row) + " |")


if __name__ == "__main__":
    main()
