#!/usr/bin/env bash
# Run ONCE. Makes the app come back by itself after the server restarts (Oracle can restart it for maintenance).
#   bash ~/voice-translator/scripts/oracle_autostart.sh
# The update script already starts the app with --restart=always; this makes the machine honour that at boot.
sudo loginctl enable-linger "$USER" || { echo "Could not enable lingering."; exit 1; }
systemctl --user enable --now podman-restart.service || { echo "Could not enable podman-restart."; exit 1; }
echo "Done. After a restart the app returns by itself."
echo "The free tunnel does NOT: its address changes, so run oracle_tunnel.sh and update VITE_BOT_URL in Vercel."
