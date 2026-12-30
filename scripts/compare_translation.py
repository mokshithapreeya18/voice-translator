"""Compares the translation models on the SAME sentences, with the app's own instructions, and prints what each one wrote and how long it took.
Nothing in the app changes; this only reads. Run it inside the running container (the keys are already there; the script never prints them):

    podman exec translator python scripts/compare_translation.py

Models (only ones whose free tier was checked on Google's pricing page, so nothing here can cost money):
    sarvam-105b         what the app uses now (Sarvam credit, about 0.002 rupees per sentence)
    gemini-3.8-flash    Google, free of charge on the free tier (the model the third-party test used)
    gemini-3.6-flash    Google, free of charge on the free tier
Options:  --models sarvam-105b,gemini-3.8-flash   --tries 2

Send the whole output back: the sentences are the same for every model, so the writing quality and the time can be compared fairly.
"""
import argparse
import asyncio
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# (from, to, what the person said): short, medium, long with fillers, and the awkward kinds (numbers, names, a question, politeness)
SAMPLES = [
    ("en", "hi", "Where is the nearest pharmacy, please?"),
    ("en", "hi", "Um, I have had a fever since yesterday, and, you know, my head hurts a lot, so can I see a doctor today?"),
    ("en", "hi", "My name is Mokshita, I live in Hyderabad, and I would like to book two tickets for the eight thirty train tomorrow morning."),
    ("en", "te", "Where is the nearest pharmacy, please?"),
    ("en", "te", "Um, I have had a fever since yesterday, and, you know, my head hurts a lot, so can I see a doctor today?"),
    ("en", "te", "My name is Mokshita, I live in Hyderabad, and I would like to book two tickets for the eight thirty train tomorrow morning."),
    ("hi", "en", "मुझे कल सुबह डॉक्टर से मिलना है, क्या आप मेरा नंबर लिख लेंगे?"),
    ("hi", "en", "देखिए, मैं पिछले दो दिन से बहुत परेशान हूँ, मेरी दुकान का किराया बढ़ गया है और समझ नहीं आ रहा कि क्या करूँ।"),
    ("te", "en", "నాకు దగ్గరలో ఉన్న మందుల దుకాణం ఎక్కడ ఉందో చెప్పండి."),
    ("te", "en", "నిన్నటి నుంచి నాకు జ్వరంగా ఉంది, తల చాలా నొప్పిగా ఉంది, ఈ రోజు డాక్టర్‌ని కలవచ్చా?"),
    ("hi", "te", "मुझे कल सुबह दवा की दुकान जाना है, क्या आप मेरे साथ आएँगे?"),
    ("te", "hi", "నాకు రేపు ఉదయం ఎనిమిది గంటలకు రైలు ఉంది, దయచేసి టికెట్ బుక్ చేయండి."),
    # Speech-recognition slips and idioms: the first four should come out as the MEANT word (son, not sun; two, not to), not a literal one.
    ("en", "te", "My sun is sick and I need to see a doctor today."),
    ("en", "hi", "My sun has a fever since last night, can you help me?"),
    ("en", "te", "I want to buy to tickets for the night train."),
    ("en", "te", "I will meet you hear at five o'clock."),
    ("en", "te", "It is raining cats and dogs outside, so please take an umbrella."),
    ("en", "hi", "Break a leg at your interview tomorrow."),
    ("en", "te", "I went to the bank of the river to wash my clothes."),
    ("en", "te", "I did not buy it."),  # a plain, correct sentence: must stay exactly as said (the "not" is never dropped)
]
NEEDS = {"sarvam-105b": "SARVAM_API_KEY", "gemini-3.8-flash": "GEMINI_API_KEY", "gemini-3.6-flash": "GEMINI_API_KEY"}


def hide(text: str) -> str:
    for name in set(NEEDS.values()):
        key = os.environ.get(name, "")
        if key:
            text = text.replace(key, "<key>")
    return text


async def ask_sarvam(prompt: str, system: str) -> str:
    from openai import AsyncOpenAI

    key = os.environ["SARVAM_API_KEY"]
    client = AsyncOpenAI(api_key=key, base_url="https://api.sarvam.ai/v1", default_headers={"api-subscription-key": key})
    reply = await client.chat.completions.create(
        model="sarvam-105b", temperature=0.2, max_tokens=2048, reasoning_effort="none",
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    )
    return (reply.choices[0].message.content or "").strip()


async def ask_gemini(model: str, prompt: str, system: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = types.GenerateContentConfig(
        system_instruction=system, temperature=0.2, max_output_tokens=2048,
        thinking_config=types.ThinkingConfig(thinking_budget=0),  # an interpreter must answer at once, not think first
    )
    reply = await client.aio.models.generate_content(model=model, contents=prompt, config=config)
    return (reply.text or "").strip()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", default=",".join(NEEDS))
    parser.add_argument("--context", action="store_true", help="also send the earlier sentence of the same speaker as context (what TRANSLATE_CONTEXT=1 does in the app)")
    parser.add_argument("--tries", type=int, default=2, help="each sentence this many times per model (the first call of a model is slower)")
    args = parser.parse_args()
    from bot import SYSTEM_PROMPT, directive

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    times = {m: [] for m in models}
    failed = {m: 0 for m in models}
    for model in models:
        if model not in NEEDS:
            print(f"(skipping {model}: only {', '.join(NEEDS)} are allowed here, so nothing can cost money)")
            continue
        if not os.environ.get(NEEDS[model]):
            print(f"(skipping {model}: {NEEDS[model]} is not set on this server)")
            continue
    print(f"Instructions: the app's own ({len(SYSTEM_PROMPT)} characters). Each sentence is tried {args.tries}x per model; the SECOND try's time is the fair one.\n")
    import bot as _bot

    if args.context:
        _bot.TRANSLATE_CONTEXT = 1
    previous: dict[str, str] = {}
    for src, dst, text in SAMPLES:
        print(f"=== {src} -> {dst}: {text}")
        prompt = _bot.make_prompt(dst, None, text, [previous[src]] if args.context and src in previous else None)
        previous[src] = text
        for model in models:
            if model not in NEEDS or not os.environ.get(NEEDS[model]):
                continue
            for attempt in range(args.tries):
                began = time.monotonic()
                try:
                    out = await (ask_sarvam(prompt, SYSTEM_PROMPT) if model == "sarvam-105b" else ask_gemini(model, prompt, SYSTEM_PROMPT))
                    took = time.monotonic() - began
                    if attempt == args.tries - 1:
                        times[model].append(took)
                        print(f"  {model:<22} {took:5.2f} s  {hide(out)}")
                except Exception as e:  # one failing model must not stop the comparison
                    failed[model] += 1
                    print(f"  {model:<22} FAILED: {hide(type(e).__name__ + ': ' + str(e))[:300]}")
                    break
        print()
    print("SUMMARY (seconds for a whole sentence, not the first word; the app starts speaking at the first words)")
    for model in models:
        if times.get(model):
            print(f"  {model:<22} median {statistics.median(times[model]):.2f} s, slowest {max(times[model]):.2f} s, failed {failed[model]}")


if __name__ == "__main__":
    asyncio.run(main())
