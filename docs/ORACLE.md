# Running the backend on Oracle Cloud (what is actually deployed)

This is the real setup, written so it can be repeated or repaired. Nothing here is a number from a test unless it says so.

## What runs where
| Part | Where | Notes |
|---|---|---|
| Page (React) | Vercel, free | Only knows the backend address (`VITE_BOT_URL`, not a secret). Holds no API keys. |
| Backend (Pipecat) | Oracle Cloud VM, a container run by Podman | Keys are in `~/translator.env` on the server (chmod 600), never on GitHub. |
| Public address of the backend | Cloudflare quick tunnel (free) | The address **changes every time the tunnel restarts**. |
| Relay for audio (TURN) | Cloudflare, free, via `HF_TOKEN` | Needed when two people are on different networks. |

Machine used for the measured numbers: VM.Standard.E3.Flex, 1 OCPU, 4 GB, Oracle Linux 9, region India South (Hyderabad), on the free-trial credit.

## One-time facts to know
- The trial credit ends on the date shown in Oracle's Billing page. A paid-shape machine created with trial credit is reclaimed afterwards unless the account is upgraded. We did not upgrade.
- Stopping the machine pauses compute billing (it still counts toward limits); terminating it with "delete the boot volume" ticked removes everything.
- Neither the app nor the tunnel started by themselves after a restart until `oracle_autostart.sh` is run once (the tunnel never does).

## Day-to-day commands (on the server, after `ssh`)
```
bash ~/voice-translator/scripts/oracle_status.sh     # look at everything (changes nothing)
bash ~/voice-translator/scripts/oracle_update.sh     # after uploading new code to GitHub
bash ~/voice-translator/scripts/oracle_tunnel.sh     # (re)start the tunnel and print its address
bash ~/voice-translator/scripts/oracle_autostart.sh  # once: app returns after a server restart
```

### Why `oracle_update.sh` is built the way it is
1. `git pull --ff-only`: if it cannot pull, nothing changes.
2. It builds the new image **before** touching the running one: a broken build leaves the app running.
3. It saves the old log and `latency_log.csv` first: removing a container deletes both, and the performance report needs them.
4. It keeps the previous image and **goes back by itself** if the new one does not answer on `/health` within 60 seconds.
5. It starts the container with `--restart=always`, so a crash restarts it.

### When the tunnel address changes
Vercel → the project → Settings → Environment Variables → `VITE_BOT_URL` (type Config, Production) → new value without a slash at the end → Deployments → Redeploy. Until then the public page cannot reach the backend. This is the weakest part of the setup. A fixed address (a free DuckDNS name plus Caddy for HTTPS, with ports 80 and 443 opened in Oracle's security list and the server firewall) removes it, and is not built yet.

## Fallback
The earlier free Render backend (`https://voice-translator-2505.onrender.com`) still works; setting `VITE_BOT_URL` back to it and redeploying restores the page. It is slower under two-person load (measured flat 15% CPU, see PERFORMANCE.md).

## Settings worth knowing on the server (`~/translator.env`)
- `MAX_SESSIONS` (default 3). A two-person conversation uses two. On this machine 6 is reasonable, but it also spends the free API allowances faster.
- `WAIT_ALONE_SECS` (default 1800). Someone who started a conversation and is waiting for the other person is not cut off for 30 minutes. Alone, nothing is heard or translated.
- `IDLE_END_SECS` (default 300). A call with two people ends after 5 silent minutes.
After changing the env file: `bash ~/voice-translator/scripts/oracle_update.sh restart` (no download, no build).

## Free allowances that can run out during a demo (checked against the providers' pages, not measured here)
- Groq: the translation model has a small daily allowance on the free plan; the app switches to a backup model by itself, which has its own allowance.
- Cartesia (voice): a monthly character allowance; when it is used up the app speaks with the Edge voice, which sounds different.
- Deepgram (hearing) and Gemini (Speech-to-speech): free credits / limits; the page shows a message if one refuses.
Look at each provider's usage page before a live demo.
