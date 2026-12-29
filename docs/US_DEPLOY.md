# The US deployment (update JA)

One code base, two deployments. **You do not need a second GitHub repository.** The same repository feeds two servers and two pages; the only differences are settings:

| | India (running now) | US (new) |
|---|---|---|
| GitHub repository | `mokshithapreeya18/voice-translator` | the same one |
| Server (runs Pipecat) | Oracle, Hyderabad, `voice-interpreter.duckdns.org` | the new US server, its own DuckDNS name |
| Server setting | no `ZONE` line (means India) | `ZONE=us` |
| Page (Vercel project) | the existing one, `VITE_BOT_URL` = India server | a NEW project from the same repository, `VITE_BOT_URL` = US server, `VITE_REGION=us` |
| Updating | upload to GitHub, then `git pull` + `oracle_update.sh` on **each** server | same |

Why one repository: every fix reaches both places with one upload, and the two can never drift apart. A page can never change a server's zone: the zone is the server's own setting.

## Who does what in the US zone
| Part | Where it runs / who does it |
|---|---|
| Pipecat app (all audio handling, turn logic, translation orchestration) | the US server |
| Listening | Deepgram Nova-3 on its US endpoint (`api.us.deepgram.com`) for every language it has; Sarvam only as backup |
| Translating | Gemini first, Sarvam (India) on any error, then Groq |
| Speaking | Deepgram Aura-2 / Flux (US endpoint); Sarvam for Malayalam, Punjabi, Odia and as backup; Edge/Piper as last backups |
| More languages (Whisper) | Groq (US) |
| Live voice | Google Gemini (global) |
| English listening | US English (`en-US`); the India server keeps Indian English (`en-IN`) |
| Page | Vercel (a worldwide network, so nothing to choose) |

### Choices (details and sources in `docs/US_AUDIT.md`)
1. **Deepgram listens to every language it has, in the US too; Sarvam only for what it lacks or when Deepgram is refused.** That is your rule. One thing to know: a published benchmark (arXiv 2604.19151, phone speech) reports Deepgram making more errors than Sarvam on Hindi (13.0% vs 6.2%) and Telugu (43.1% vs 18.9%). If Telugu feels weak in your test, one line fixes it: `US_SARVAM_LISTENS=hi,te` in the server settings.
2. **Translation goes to Google Gemini first** (Google's servers, not India), and Sarvam takes over on any error. The setting is `TRANSLATE_FIRST=gemini` in the US env file. A third-party test measured Gemini Flash level with Sarvam into Indian languages and better into English. It has not been tried on real speech here, so watch the first calls; delete that line to go back to Sarvam first.
3. **Malayalam, Punjabi and Odia are spoken by Sarvam** (India), because Deepgram has no voice for them.

## Steps (one at a time)
**A. What the server needs.** Ubuntu 22.04/24.04 (or Oracle Linux 9), 64-bit, at least 2 GB of memory (4 GB is what India has), at least 20 GB of disk, a public IPv4 address, SSH access. In the hosting company's own firewall (security list / firewall rules) allow **TCP 80 and 443** from anywhere and keep **7860 closed**.

**B. A free DuckDNS name for it.** On duckdns.org create a second name (for example `voice-translator-us`). Put the server's public IP as its "current ip" and click update. (Never send me the DuckDNS token.)

**C. Upload this zip to GitHub exactly like every update** (same repository). The India page redeploys by itself. The India server needs nothing special: it has no `ZONE` line, so it stays India. Update it the usual way when you like.

**D. On the US server** (after `ssh` in):
```
git clone https://github.com/mokshithapreeya18/voice-translator.git ~/voice-translator
```
```
bash ~/voice-translator/scripts/us_setup.sh YOUR-US-NAME.duckdns.org
```
The first run creates `~/translator.env` and stops. Fill in the keys:
```
nano ~/translator.env
```
(Ctrl+O, Enter, Ctrl+X). Use the same Deepgram, Sarvam, Groq, Gemini and HF keys as India. Then run the same `us_setup.sh` command again. It builds the app (10 to 20 minutes the first time), starts Caddy (the https address), and makes both start again after a restart. It ends with `DONE`.

**E. The US page on Vercel.** Add New → Project → pick the same GitHub repository → Root Directory `frontend` → Environment Variables:
`VITE_BOT_URL` = `https://YOUR-US-NAME.duckdns.org` and `VITE_REGION` = `us` → Deploy. Open the page: the footer must say `update JA · US region`.

**F. Tell the US server which page may use it.** On the server: `nano ~/translator.env`, put the US page address (for example `https://voice-translator-us.vercel.app`) in both `PIPECAT_ALLOWED_ORIGINS` and `FRONTEND_URL`, then:
```
bash ~/voice-translator/scripts/oracle_update.sh restart
```

**G. Check.**
```
curl -s https://YOUR-US-NAME.duckdns.org/health
```
must print `{"status":"ok"}`;
```
podman logs translator 2>&1 | grep -E "SERVER ZONE|BACKEND VERSION" | tail -2 | cut -c1-200
```
must show `SERVER ZONE: us`. From your own computer, `curl.exe -m 8 http://SERVER-IP:7860/health` must time out (7860 closed). Then make a real call from the US page and send me the `LATENCY BREAKDOWN` lines.

## Later updates
After every upload to GitHub, on **each** server: `cd ~/voice-translator && git pull && bash scripts/oracle_update.sh`. A page change reaches both Vercel projects by itself.

## Limits (as of this build)
Tested here: the zone setting, the routing rules and the setup script's syntax. **Not tested:** a real US server, real calls from the US, the US latency numbers, the Deepgram US voices.
