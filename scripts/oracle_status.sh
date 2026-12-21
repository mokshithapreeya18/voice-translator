#!/usr/bin/env bash
# One look at everything:   bash ~/voice-translator/scripts/oracle_status.sh
# Safe to run any time: it only reads.
REPO="$(cd "$(dirname "$0")/.." && pwd)"
echo "== App container =="; podman ps --filter name=translator --format '{{.Names}}  {{.Status}}  restart={{.Restart}}' 2>/dev/null || echo "podman not available"
echo; echo "== Answers locally? =="; curl -fs http://localhost:7860/health && echo || echo "NO"
echo; echo "== Code version in the repo =="; grep -o 'update [A-Z] ([^)]*)' "$REPO/bot.py" | head -1
echo; echo "== Tunnel =="
URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$HOME/tunnel.log" 2>/dev/null | tail -1)"
if pgrep -f "cloudflared tunnel" >/dev/null 2>&1; then echo "running: ${URL:-no address in the log}"; [ -n "$URL" ] && { curl -fs "$URL/health" >/dev/null 2>&1 && echo "address answers" || echo "address does NOT answer"; }; else echo "NOT running (start it with oracle_tunnel.sh)"; fi
echo; echo "== Memory and disk =="; free -m | sed -n '1,2p'; df -h / | tail -1
echo; echo "== Last load and delay lines =="; podman logs translator 2>&1 | grep -E "LOAD:|LATENCY BREAKDOWN" | tail -6
echo; echo "== Problems in the log (last 5) =="; podman logs translator 2>&1 | grep -E "ERROR|Direct voice|DIRECT: unavailable|rejected" | tail -5
echo; echo "== Saved logs =="; ls -1 "$HOME/translator-logs" 2>/dev/null | tail -5
