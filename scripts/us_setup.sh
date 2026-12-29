#!/usr/bin/env bash
# First-time set-up of the US server. Run on the NEW server, as your normal user (not root):
#   bash ~/voice-translator/scripts/us_setup.sh YOUR-NAME.duckdns.org
# Run it a second time after you filled in ~/translator.env. It is safe to run again: it never deletes anything.
set -u
DOMAIN="${1:-}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
ENVFILE="$HOME/translator.env"
say() { printf '\n%s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not as root (no sudo in front)."
[ -n "$DOMAIN" ] || die "Give the address of this server, for example:  bash ~/voice-translator/scripts/us_setup.sh my-us-translator.duckdns.org"

say "1/7 Installing the programs (git, podman, curl). It may ask for your password."
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y && sudo apt-get install -y git podman curl dnsutils uidmap slirp4netns || die "Could not install the programs."
elif command -v dnf >/dev/null 2>&1; then
  sudo dnf install -y git podman curl bind-utils || die "Could not install the programs."
else
  die "This server is neither Ubuntu/Debian nor Oracle/Red Hat Linux. Tell me which one it is."
fi

say "2/7 Checking that $DOMAIN points at this server."
MYIP="$(curl -4 -fs https://api.ipify.org || true)"
DNSIP="$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1; exit}')"
echo "This server's address: ${MYIP:-unknown}    $DOMAIN points to: ${DNSIP:-nothing yet}"
if [ -n "$MYIP" ] && [ "$MYIP" != "$DNSIP" ]; then
  die "$DOMAIN does not point at this server yet. Open duckdns.org, put $MYIP as the current ip of that name, click update, wait one minute, then run this again."
fi

say "3/7 The settings file."
if [ ! -f "$ENVFILE" ]; then
  cp "$REPO/scripts/translator.us.env.example" "$ENVFILE" && chmod 600 "$ENVFILE"
  die "I created $ENVFILE. Now fill in the keys:  nano ~/translator.env   (Ctrl+O, Enter, Ctrl+X). Then run this same command again."
fi
chmod 600 "$ENVFILE"
grep -q '^ZONE=us' "$ENVFILE" || die "$ENVFILE has no ZONE=us line. This must be the US server: add the line  ZONE=us"
grep -q 'CHANGE-ME' "$ENVFILE" && echo "NOTE: the page address in $ENVFILE still says CHANGE-ME. The server will start, but the US page cannot talk to it until you fix PIPECAT_ALLOWED_ORIGINS."
for k in DEEPGRAM_API_KEY SARVAM_API_KEY GROQ_API_KEY GEMINI_API_KEY; do
  grep -q "^$k=.\+" "$ENVFILE" || echo "NOTE: $k is empty (that service stays off)."
done

say "4/7 Letting the web server use ports 80 and 443 and opening them."
sudo sysctl -w net.ipv4.ip_unprivileged_port_start=80 >/dev/null
echo 'net.ipv4.ip_unprivileged_port_start=80' | sudo tee /etc/sysctl.d/99-unpriv-ports.conf >/dev/null
if command -v ufw >/dev/null 2>&1 && sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow 80/tcp >/dev/null; sudo ufw allow 443/tcp >/dev/null; echo "ufw: ports 80 and 443 opened."
elif command -v firewall-cmd >/dev/null 2>&1 && sudo firewall-cmd --state >/dev/null 2>&1; then
  sudo firewall-cmd --permanent --add-service=http >/dev/null; sudo firewall-cmd --permanent --add-service=https >/dev/null; sudo firewall-cmd --reload >/dev/null; echo "firewalld: ports 80 and 443 opened."
fi
echo "Reminder: the hosting company's own firewall / security list must also allow TCP 80 and 443 (see docs/US_DEPLOY.md). Port 7860 must stay CLOSED."

say "5/7 Building and starting the app (the first build takes 10 to 20 minutes: it downloads the backup voices)."
bash "$REPO/scripts/oracle_update.sh" || die "The app did not start. Run: podman logs translator | tail -30   and send me the output."

say "6/7 Starting the web server (Caddy) that gives the app its https address."
cat > "$HOME/Caddyfile" <<CADDY
$DOMAIN {
	reverse_proxy 127.0.0.1:7860
}
CADDY
podman rm -f caddy >/dev/null 2>&1
podman run -d --name caddy --network host --restart=always -v "$HOME/Caddyfile:/etc/caddy/Caddyfile:ro" -v caddy_data:/data -v caddy_config:/config docker.io/library/caddy:2 >/dev/null || die "Caddy did not start. Run: podman logs caddy | tail -20"

say "7/7 Making everything come back after a server restart."
bash "$REPO/scripts/oracle_autostart.sh"

say "Checking (the certificate can take up to a minute the first time)..."
for _ in $(seq 1 20); do
  curl -fs "https://$DOMAIN/health" && { echo; say "DONE. https://$DOMAIN/health answers. Zone check:"; podman logs translator 2>&1 | grep -E "SERVER ZONE|ZONE:|BACKEND VERSION" | tail -2 | cut -c1-160; exit 0; }
  sleep 5
done
die "https://$DOMAIN/health does not answer yet. Run: podman logs caddy | tail -20   and send me the output."
