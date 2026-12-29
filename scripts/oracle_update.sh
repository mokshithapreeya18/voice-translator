#!/usr/bin/env bash
# Update the app on the Oracle server. Run it from anywhere:   bash ~/voice-translator/scripts/oracle_update.sh
# After only editing ~/translator.env:                         bash ~/voice-translator/scripts/oracle_update.sh restart
#
# What it does, in this order, and why:
#   1. pulls the latest code from GitHub            (stops here if that fails: nothing has changed)
#   2. builds a NEW image next to the running one   (stops here if the build fails: the running app is not touched)
#   3. saves the old server log and the latency file to ~/translator-logs
#      (removing a container deletes its log and its latency_log.csv, which the performance report needs)
#   4. keeps the old image as "previous", then starts the new one with the same keys file (~/translator.env)
#   5. waits until the app answers; if it does not, it goes back to the previous image by itself
set -u

REPO="$(cd "$(dirname "$0")/.." && pwd)"
ENVFILE="$HOME/translator.env"
LOGS="$HOME/translator-logs"
STAMP="$(date +%Y%m%d-%H%M%S)"
PORT=7860

say() { printf '\n%s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ -f "$ENVFILE" ] || die "The keys file $ENVFILE is missing. Nothing was changed."
mkdir -p "$LOGS" || die "Could not create $LOGS."
cd "$REPO" || die "Could not open $REPO."

start_container() {  # $1 = image
  podman rm -f translator >/dev/null 2>&1
  # Locked down: no extra Linux powers, no way to gain more, and a ceiling on processes so a runaway cannot take the whole server.
  podman run -d --name translator --network host --restart=always --env-file "$ENVFILE" -v translator-clone:/home/user/clone-data \
    --cap-drop=ALL --security-opt no-new-privileges --pids-limit=1024 "$1" >/dev/null
}

wait_healthy() {  # up to 60 seconds
  for _ in $(seq 1 30); do
    curl -fs "http://localhost:$PORT/health" >/dev/null 2>&1 && return 0
    sleep 2
  done
  return 1
}

if [ "${1:-}" = "restart" ]; then  # after editing ~/translator.env: same image, new settings, no download or build
  say "Restarting with the current settings..."
  start_container localhost/translator:latest
  wait_healthy && say "The app is running again." || die "It did not answer. Run: podman logs translator | tail -30"
  exit 0
fi

say "1/5 Getting the latest code from GitHub..."
git pull --ff-only || die "git pull failed. Nothing was changed."

say "2/5 Building the new image (takes a few minutes)..."
podman build --build-arg PIPER_LANGS="${PIPER_LANGS:-}" -t localhost/translator:new . || die "The build failed. The running app was NOT touched."

say "3/5 Saving the old log and latency file to $LOGS ..."
podman logs translator > "$LOGS/server-$STAMP.log" 2>&1 || echo "(no old log to save)"
podman cp translator:/home/user/app/latency_log.csv "$LOGS/latency-$STAMP.csv" >/dev/null 2>&1 || echo "(no latency file to save)"

say "4/5 Starting the new version..."
podman tag localhost/translator:latest localhost/translator:previous >/dev/null 2>&1 || echo "(there was no earlier image to keep)"
podman tag localhost/translator:new localhost/translator:latest || die "Could not name the new image. The running app was NOT touched."
start_container localhost/translator:latest

say "5/5 Waiting for it to answer..."
if wait_healthy; then
  say "The app is running again."
else
  say "The new version did not start. Going back to the previous one..."
  if podman image exists localhost/translator:previous; then
    podman tag localhost/translator:previous localhost/translator:latest
    start_container localhost/translator:latest
    wait_healthy && die "The new version failed, the previous one is running again. Send me the output above." || die "Neither version answers. Run: podman logs translator | tail -30"
  fi
  die "The new version failed and there is no previous one. Run: podman logs translator | tail -30"
fi

# Reminder only (changes nothing): without this the app does not come back by itself after a server restart
if ! systemctl --user is-enabled podman-restart.service >/dev/null 2>&1; then
  say "NOTE: the app will NOT start by itself after a server restart. Run once: bash ~/voice-translator/scripts/oracle_autostart.sh"
fi
VERSION="$(grep -o 'update [A-Z]\+ ([^)]*)' "$REPO/bot.py" | head -1)"
say "Code version now: ${VERSION:-unknown}"
URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$HOME/tunnel.log" 2>/dev/null | tail -1)"
if [ -n "$URL" ] && pgrep -f "cloudflared tunnel" >/dev/null 2>&1; then
  if curl -fs "$URL/health" >/dev/null 2>&1; then
    say "Public address works: $URL"
  else
    say "The tunnel is running but $URL does not answer yet. Wait a minute and run: bash $REPO/scripts/oracle_status.sh"
  fi
else
  say "The tunnel is NOT running. Start it with: bash $REPO/scripts/oracle_tunnel.sh   (its address changes, so update VITE_BOT_URL in Vercel afterwards)"
fi
say "Done. Old logs are in $LOGS"
