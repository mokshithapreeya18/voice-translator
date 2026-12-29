#!/usr/bin/env bash
# Start (or restart) the free Cloudflare quick tunnel and print its address.
#   bash ~/voice-translator/scripts/oracle_tunnel.sh
# The address CHANGES every time the tunnel starts. Whenever it changes, put the new one in Vercel (VITE_BOT_URL) and redeploy.
LOG="$HOME/tunnel.log"
command -v cloudflared >/dev/null 2>&1 || { echo "cloudflared is not installed."; exit 1; }
curl -fs http://localhost:7860/health >/dev/null 2>&1 || echo "Warning: the app does not answer on port 7860 yet. The tunnel will start anyway."
pkill -u "$(id -u)" -f "cloudflared tunnel --url" 2>/dev/null && sleep 1
nohup cloudflared tunnel --url http://localhost:7860 > "$LOG" 2>&1 &
for _ in $(seq 1 20); do
  URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG" 2>/dev/null | tail -1)"
  [ -n "$URL" ] && break
  sleep 1
done
if [ -z "${URL:-}" ]; then echo "No address yet. Look at: tail -20 $LOG"; exit 1; fi
sleep 2
if curl -fs "$URL/health" >/dev/null 2>&1; then echo "Address works: $URL"; else echo "Address printed but not answering yet (it can take a few seconds): $URL"; fi
echo "Put this value in Vercel as VITE_BOT_URL (no slash at the end), then redeploy."
