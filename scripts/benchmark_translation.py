"""Measure translation speed of the models you have keys for. Run it ON THE SERVER, where the keys already are:

    cd ~/voice-translator && set -a && . ~/translator.env && set +a && python3 scripts/benchmark_translation.py

It never prints a key. It only tests a provider whose key is set, so nothing is spent on the others.
For each model and language it sends the same short sentences several times and writes the real
time to the first piece of text (TTFT) and the total time. Paste the table it prints into docs/COMPARISON.md.
Free plans have request limits: if a model answers 429, the script says so and moves on.

Optional judge: BENCH_JUDGE=1 (needs GEMINI_API_KEY) asks a Gemini model (BENCH_JUDGE_MODEL) to score each sample answer from 1 to 5 for
meaning and natural wording. A model judging models is a rough guide, not proof: it can be wrong in Hindi and Telugu and
it may like answers that look like its own. A Hindi / Telugu speaker's reading is what counts for quality."""
import json
import os
import statistics
import sys
import time

import httpx

SENTENCES = {
    "English to Hindi": ("English", "Hindi", "I would like to book a table for two people tomorrow evening."),
    "Hindi to English": ("Hindi", "English", "मुझे कल शाम दो लोगों के लिए एक मेज़ चाहिए।"),
    "English to Telugu": ("English", "Telugu", "Could you tell me where the nearest pharmacy is?"),
    "Telugu to English": ("Telugu", "English", "నాకు రేపు ఉదయం డాక్టర్ అపాయింట్‌మెంట్ కావాలి."),
}
RUNS = int(os.getenv("BENCH_RUNS", "5"))
CANDIDATES = [  # (label, key variable, url, model)
    ("Groq gpt-oss-120b", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b"),
    ("Groq gpt-oss-20b", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b"),
    ("Groq llama-3.3-70b", "GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
    ("Cerebras gpt-oss-120b", "CEREBRAS_API_KEY", "https://api.cerebras.ai/v1/chat/completions", "gpt-oss-120b"),
    # Gemini model names change often (one source says the 2.5 models were shut down on 16 Oct 2026). These two names come
    # from a free-tier guide dated 22 Oct 2026; if one answers HTTP 404, copy the current name from Google AI Studio.
    ("Gemini 3.5 Flash-Lite", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-3.5-flash-lite"),
    ("Gemini 3.8 Flash", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-3.8-flash"),
    ("Sarvam sarvam-105b", "SARVAM_API_KEY", "https://api.sarvam.ai/v2/chat/completions", "sarvam-105b"),
    ("Sarvam 105b-conversations", "SARVAM_API_KEY", "https://api.sarvam.ai/v2/chat/completions", "sarvam-105b-conversations"),
    ("Sarvam gemma4", "SARVAM_API_KEY", "https://api.sarvam.ai/v2/chat/completions", "gemma4"),
    ("Sarvam qwen38-27b", "SARVAM_API_KEY", "https://api.sarvam.ai/v2/chat/completions", "qwen38-27b"),
    # Sarvam's own translation service (not a chat model): POST /translate. Built for translation, answers in one piece (no
    # streaming), mayura also has a spoken style. "model|mode" below. Max 1000 characters (mayura) / 2000 (sarvam-translate).
    ("Sarvam Mayura (spoken style)", "SARVAM_API_KEY", "https://api.sarvam.ai/translate", "mayura:v1|modern-colloquial"),
    ("Sarvam Mayura (formal)", "SARVAM_API_KEY", "https://api.sarvam.ai/translate", "mayura:v1|formal"),
    ("Sarvam-Translate (formal)", "SARVAM_API_KEY", "https://api.sarvam.ai/translate", "sarvam-translate:v1|formal"),
]
SARVAM_CODES = {"English": "en-IN", "Hindi": "hi-IN", "Telugu": "te-IN"}
JUDGE = os.getenv("BENCH_JUDGE") == "1" and bool(os.getenv("GEMINI_API_KEY"))
JUDGE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def one_translate(client, url, key, model, src, dst, text):
    """Sarvam's translation service: one request, one answer (so first text and whole answer are the same time)."""
    name, mode = model.split("|")
    body = {"input": text, "source_language_code": SARVAM_CODES[src], "target_language_code": SARVAM_CODES[dst], "model": name, "mode": mode}
    began = time.perf_counter()
    r = client.post(url, headers={"api-subscription-key": key}, json=body, timeout=30)
    took = time.perf_counter() - began
    if r.status_code != 200:
        return None, None, f"HTTP {r.status_code}"
    return took, took, str(r.json().get("translated_text", "")).strip()


def one(client, url, key, model, src, dst, text):
    if url.endswith("/translate"):
        return one_translate(client, url, key, model, src, dst, text)
    body = {
        "model": model,
        "stream": True,
        "messages": [
            {"role": "system", "content": f"Translate from {src} to {dst}. Reply with the translation only."},
            {"role": "user", "content": text},
        ],
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    if url.startswith("https://api.sarvam.ai") and model in ("sarvam-105b", "sarvam-105b-conversations", "gemma4", "qwen38-27b"):
        body["reasoning_effort"] = "none"  # an interpreter must answer at once, as the app does
    began, first, out = time.perf_counter(), None, ""
    with client.stream("POST", url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=30) as r:
        if r.status_code != 200:
            return None, None, f"HTTP {r.status_code}"
        for line in r.iter_lines():
            if not line.startswith("data:") or line.endswith("[DONE]"):
                continue
            try:
                delta = json.loads(line[5:])["choices"][0]["delta"].get("content") or ""
            except (ValueError, KeyError, IndexError):
                continue
            if delta and first is None:
                first = time.perf_counter() - began
            out += delta
    return first, time.perf_counter() - began, out.strip()


def judge(client, src, dst, text, answer):
    """1 to 5 from Gemini, or None when it cannot be read."""
    ask = (f"Source ({src}): {text}\nTranslation ({dst}): {answer}\n"
           "Score the translation from 1 (wrong or unreadable) to 5 (accurate and natural for a native speaker). "
           "Reply with the single digit only.")
    body = {"model": os.getenv("BENCH_JUDGE_MODEL", "gemini-3.8-flash"), "messages": [{"role": "user", "content": ask}], "max_tokens": 5}
    try:
        r = client.post(JUDGE_URL, headers={"Authorization": f"Bearer {os.environ['GEMINI_API_KEY']}"}, json=body, timeout=30)
        digit = next((c for c in r.json()["choices"][0]["message"]["content"] if c in "12345"), None)
        return digit
    except Exception:
        return None


def main():
    rows = []
    with httpx.Client() as client:
        for label, var, url, model in CANDIDATES:
            key = os.getenv(var)
            if not key:
                print(f"skipped {label}: {var} is not set")
                continue
            for name, (src, dst, text) in SENTENCES.items():
                firsts, totals, sample, problem = [], [], "", ""
                for _ in range(RUNS):
                    try:
                        f, t, out = one(client, url, key, model, src, dst, text)
                    except Exception as e:  # network trouble must not stop the table
                        problem = type(e).__name__
                        break
                    if f is None:
                        problem = out
                        break
                    firsts.append(f)
                    totals.append(t)
                    sample = out
                    time.sleep(1)
                if problem:
                    rows.append((label, name, problem, "", "", "", ""))
                else:
                    score = (judge(client, src, dst, text, sample) or "n/a") if JUDGE else "off"
                    rows.append((label, name, f"{statistics.median(firsts):.2f}", f"{statistics.median(totals):.2f}", f"{len(firsts)}", score, sample))
    print("\n| Model | Direction | First text (s, median) | Whole answer (s, median) | Runs | Judge 1-5 (rough) | Sample answer |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print("\nSample answers must be read by a Hindi / Telugu speaker before you claim a quality winner.")


if __name__ == "__main__":
    sys.exit(main())
