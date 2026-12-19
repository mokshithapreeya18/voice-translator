"""Start the bot server (with a free TURN relay when HF_TOKEN is set).

    python serve.py                      # local: http://localhost:7860
    python serve.py --host 0.0.0.0       # what the Docker image runs

Accepts the same options as the Pipecat development runner.
"""
from dotenv import load_dotenv

load_dotenv()

from turn import install_relay_retry, setup_ice  # noqa: E402

setup_ice()
install_relay_retry()

from bot import bot  # noqa: E402,F401  (the runner looks for bot() in this module)
from pipecat.runner.run import main  # noqa: E402

if __name__ == "__main__":
    main()
