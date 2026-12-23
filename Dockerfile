FROM python:3.12-slim

# onnxruntime (voice-activity detection) needs libgomp
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Run as a normal user, not root
RUN useradd -m -u 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    LOG_TRANSCRIPTS=0
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user *.py ./
COPY --chown=user scripts/test_gemini_translate.py ./scripts/test_gemini_translate.py

# The free backup voice (Piper) is downloaded now, so a call never waits for it and it needs no internet later.
# A failed download does not stop the build; the app then skips Piper for that language.
COPY --chown=user scripts/get_piper_voices.py ./scripts/get_piper_voices.py
RUN python scripts/get_piper_voices.py /home/user/piper-voices || true

EXPOSE 7860
CMD ["python", "serve.py", "--host", "0.0.0.0", "--port", "7860"]
