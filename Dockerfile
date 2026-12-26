FROM python:3.12-slim

# onnxruntime (voice-activity detection) needs libgomp
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Run as a normal user, not root
RUN useradd -m -u 1000 user
USER user
RUN mkdir -p /home/user/clone-data
ENV PATH="/home/user/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    CLONE_DIR=/home/user/clone-data \
    LOG_TRANSCRIPTS=0
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user *.py ./
COPY --chown=user scripts/test_gemini_translate.py ./scripts/test_gemini_translate.py
COPY --chown=user scripts/compare_translation.py scripts/benchmark_translation.py scripts/analyze_latency.py ./scripts/

# The free backup voice (Piper) is downloaded now, so a call never waits for it and it needs no internet later.
# A failed download does not stop the build; the app then skips Piper for that language.
COPY --chown=user scripts/get_piper_voices.py ./scripts/get_piper_voices.py
RUN python scripts/get_piper_voices.py /home/user/piper-voices || true

# Lets the host see whether the app answers (podman and docker show it as "healthy")
HEALTHCHECK --interval=60s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:7860/health', timeout=4)" || exit 1

EXPOSE 7860
CMD ["python", "serve.py", "--host", "0.0.0.0", "--port", "7860"]
