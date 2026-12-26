<p align="center">
  <img src="hermes-portal-logo.png" alt="Hermes Portal Logo" width="180">
</p>

<h1 align="center">Hermes Portal GUI</h1>

<p align="center">
  <strong>Modern web frontend for the Hermes Agent</strong><br>
  Wiki · News · Briefing · Tasks · File Explorer · Chat with Monaco Editor · Live Logs · Settings
</p>

<p align="center">
  <a href="https://github.com/jayjojayson/Hermes-Portal/releases"><img src="https://img.shields.io/github/v/release/jayjojayson/Hermes-Portal?label=Release&color=22c55e" alt="Latest Release"></a>
  <a href="https://github.com/jayjojayson/Hermes-Portal/releases"><img src="https://img.shields.io/github/downloads/jayjojayson/Hermes-Portal/total?color=60a5fa&label=Downloads" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jayjojayson/Hermes-Portal?color=f59e0b" alt="License"></a>
  <a href="https://github.com/jayjojayson/Hermes-Portal/discussions"><img src="https://img.shields.io/badge/💬-Discussions-2ea44f" alt="Discussions"></a>
  <a href="README.de.md"><img src="https://img.shields.io/badge/🇩🇪-Deutsch-000?style=flat" alt="Deutsche README"></a>
</p>

<div align="center">

[![Buy Me a Coffee](https://img.shields.io/badge/Ko--fi-Buy%20Me%20a%20Coffee-darkgreen?style=flat&logo=ko-fi&logoColor=white)](https://ko-fi.com/jayjojayson)
[![Support](https://img.shields.io/badge/%20-Support%20Me-darkgreen?style=flat&logo=paypal&logoColor=white)](https://www.paypal.me/quadFlyerFW)
</div>
<p align="center">
If you like the App, I would appreciate a Star rating ⭐ from you. 🤗 
</p>

> 🇩🇪 **Deutsche Anleitung** → [README.de.md](README.de.md)

---

## ✨ What is this?

Hermes Portal connects to your **Hermes Agent** (locally in a VM or
remotely via SSH) and exposes its data and tools through a polished
dark-mode web UI:

- **🏠 Dashboard** — Agent status, open tasks, news headlines, system stats (CPU/RAM/disk; click CPU or RAM for up to 24 hours of history)
- **📚 Wiki** — Markdown editor with toolbar and live preview, copy a whole entry with one click, tags, full-text search, .md import/export
- **📰 News** — RSS aggregator (configurable)
- **☕ Briefing** — Daily auto-generated briefing (weather, GitHub, crypto, transit, …)
- **✅ Tasks** — Task list with assignee (agent + user)
- **🗂️ Kanban** — the Hermes task board: create, assign, comment and follow cards ([more](#️-kanban-page))
- **📂 Explorer** — File browser for your exchange folder: upload files, whole folders (drag & drop) and ZIP/TAR archives (extracted on import), download folders as ZIP
- **💬 Chat** — Work with Hermes like in the desktop app:
  - 🗂️ Sidebar with your **Hermes sessions** (read from `~/.hermes/state.db`), grouped by day — resume, 📌 pin, ✎ rename, 🗑 delete, save as Markdown
  - 🔍 **Search across all messages** (Ctrl/⌘ K) and in the open conversation (Ctrl/⌘ F)
  - 📡 **Live answers:** text and tool calls appear while Hermes is working; approve commands and answer questions with one click ([more](#-live-answers-in-the-chat))
  - ⏳ **Queue:** keep typing while Hermes is working; the message is sent afterwards, or goes into the running reply as a note with "↪". ↑/↓ brings back earlier messages, drafts are kept per session
  - ↔️ Drag the session list and the explorer to the width you like (double-click the line to reset)
  - ⏹ Real stop button (stops the running Hermes process, local and SSH)
  - ⚙️ Tool calls and 💭 reasoning in one expandable line once the answer is done, Markdown replies with copyable code, clickable file paths
  - 📝 Built-in Monaco editor with file tree: create, upload (folders too), rename, delete, download; Ctrl/Cmd+S, conflict detection, image/PDF/audio/video preview
  - 📎 Attachments, including pasted ones, land in the exchange folder on the VM, so Hermes can read them in SSH mode too
  - 🎤 Voice input (live in the browser, otherwise transcribed by Hermes; [needs HTTPS or localhost](#-microphone-in-the-chat)) · 📁 Server-side folder picker (or SMB mount path)
  - 🧠 Shows the active model and how full the context is; switch it like `/model` in Telegram (picker with the same list, per session or `--global`)
  - ⌨️ Slash commands with suggestions: `/new [title]`, `/title`, `/model`, `/reasoning`, `/status`, `/usage`, `/retry`, `/stop`, `/restart`, `/yolo`, `/version`, `/help` (`//text` sends text starting with "/" unchanged)
  - ↑↓ Jump to the start or end of a chat; sessions open at the latest message
  - Optional **Yolo mode** (switch in the chat or in Settings) lets Hermes run commands without asking
- **⚡ Activity** — Live log of all Hermes actions (stays where you scrolled)
- **⚙️ Settings** — Cronjobs, Personality/Memory, Skills, **MCP servers** (e.g. [Home Assistant](#-manage-mcp-servers)), References, Usage stats (day details + 7/30/90-day history), App config (with SSH key wizard), Support
- **🌐 UI in 4 languages** — English (default), German, Spanish, French (community-contributable JSON tables under `_wiki_server/i18n/`)

---

## 🚀 Installation

| If you have… | Use… | Notes |
|--------------|------|-------|
| Docker / Proxmox | **Docker** (recommended) | One command, multi-arch image on GHCR |
| Home Assistant | **HA Add-on** | One-click install, integrates with HA Ingress |
| macOS | **`.dmg`** | Apple Silicon (M1/M2/M3/M4) — see Gatekeeper note below |
| Windows 10/11 | **`.exe` Setup wizard** | Native installer, Edge WebView2 backend |
| Linux desktop | **`.AppImage`** | `chmod +x` and run |
| Anything else (Python 3.11+) | **From source** | `pip install -r _wiki_server/requirements.txt` |

### 📦 Docker (recommended for headless / Proxmox / NAS)

```bash
git clone https://github.com/jayjojayson/Hermes-Portal.git
cd Hermes-Portal
docker compose up -d
# Open http://localhost:8090
```

On first start the container pulls the Monaco editor (~14 MB) automatically.
All settings (SSH credentials, agent host, RSS feeds, …) live in the UI under
**⚙️ Settings → 🛰️ App** — no environment-variable juggling required after the
first start.

### 🏠 Home Assistant Add-on

In HA: **Settings → Add-ons → Add-on Store → ⋮ → Repositories**, add the URL
`https://github.com/jayjojayson/Hermes-Portal`. The add-on appears in the
store, click *Install*. The repo ships a `repository.yaml` + a self-contained
add-on that pulls its sources directly from the matching git tag — no manual
build steps.

### 🍎 macOS (DMG)

Download `Hermes-Portal-macOS.dmg` from the
[Releases](https://github.com/jayjojayson/Hermes-Portal/releases). The app is
ad-hoc signed, not notarized by Apple (that would require a paid Apple
Developer account), so macOS blocks it at first. Strip the quarantine flag once
**before** opening the DMG:

```bash
xattr -dr com.apple.quarantine ~/Downloads/Hermes-Portal-macOS.dmg
```

Then open the DMG and drag `Hermes Portal.app` into *Applications*. Already
copied it? Use *System Settings → Privacy & Security → Open Anyway* instead.
If you installed an earlier version with the PKG, choose *Replace*; your
settings are kept.

The app opens a native window (WKWebView, no Terminal,
no Browser tab) and stores its data under
`~/Library/Application Support/Hermes Portal/`.

### 🪟 Windows (EXE setup)

Download `Hermes-Portal-Setup.exe` from the
[Releases](https://github.com/jayjojayson/Hermes-Portal/releases). Inno Setup
wizard (German + English UI) installs the app to `Program Files\Hermes Portal\`,
adds Start menu entry and an optional desktop shortcut. Windows SmartScreen
may show a "publisher unknown" warning on first launch — click *More info* →
*Run anyway* (we don't have an EV code signing cert; cost ~$300/year, not
worth it for an open-source project).

The app opens a native window via Edge WebView2 (built into Windows 10/11).
Data is stored under `%APPDATA%\Hermes Portal\`.

### 🐧 Linux (AppImage)

```bash
chmod +x Hermes-Portal-Linux.AppImage
./Hermes-Portal-Linux.AppImage
# Opens default browser to http://localhost:8090
# (Native window via pywebview comes in a later release —
#  GTK-WebKit system libs are tricky to bundle in AppImage.)
```

Data goes to `$XDG_DATA_HOME/hermes-portal/` (default `~/.local/share/hermes-portal/`).

### 🛠 From source (any OS with Python 3.11+)

```bash
git clone https://github.com/jayjojayson/Hermes-Portal.git
cd Hermes-Portal
python3 -m venv venv
source venv/bin/activate   # Linux/macOS
# venv\Scripts\activate    # Windows
pip install -r _wiki_server/requirements.txt
python _wiki_server/scripts/fetch_monaco.py
python _wiki_server/wiki_app.py
# → http://localhost:8090
```

Run as a systemd service: see [`docs/systemd.service`](docs/systemd.service).
Run as a macOS launch agent: see [`docs/launchd.plist`](docs/launchd.plist).

---

## ⚙️ First-time configuration

After installing & launching the Portal, open **⚙️ Settings → 🛰️ App** and set:

| Setting | Example | Description |
|---------|---------|-------------|
| `agent_name` | `Wally` | Your agent's name |
| `user_name` | `Jan` | How the agent addresses you |
| `connection_mode` | `ssh` | `local` (same host) or `ssh` (remote) |
| `agent_host` | `192.168.1.42` | IP of the Hermes VM (or use **🔎 Find IP** to scan) |
| `ssh_user` | `root` | SSH user on the agent host |
| `ssh_key_path` | `/data/.ssh/id_ed25519` | Path to the private key on the Portal host |
| `exchange_path` | `/mnt/austausch` | Shared folder on the agent host |
| `hermes_home` | `/root/.hermes` | Hermes config dir |
| `hermes_bin` | `hermes` | Hermes CLI path |

Click **🔌 Test connection** to verify SSH + `hermes --version` both work.

### SSH key — generate or paste existing one

In **Settings → 🛰️ App** the wizard offers two paths:

- **⚙️ Generate** — Portal generates a fresh ed25519 keypair. Public key
  is shown to copy into the agent's `~/.ssh/authorized_keys`.
- **📥 Import existing key** — paste a private key (PEM/OpenSSH) you
  already use on another device. Reuse the same key across Portal
  installations without touching `authorized_keys` again.

### Recommended folder layout on the Hermes agent

```
/mnt/austausch/
├── wiki/
│   ├── scripts/
│   │   └── daily_briefing.py    ← briefing generator
│   └── blog/
│       ├── briefing.html         ← briefing output
│       ├── index.html            ← news overview (agent-generated)
│       └── aufgaben.html         ← task list (Portal-managed)
└── …
```

A ready-to-use `daily_briefing.py` ships with the Portal. Install it with one
click, see [Briefing page](#-briefing-page--your-daily-overview).

### ✅ Tasks page — Hermes does the work

The **Tasks** page in Hermes Portal writes new tasks to
`/<exchange_path>/wiki/blog/aufgaben.md` instantly (no manual sync). To
have Hermes actually **execute** those tasks (instead of just listing
them), set up one cronjob on the agent that scans `aufgaben.md`
regularly. A copy-paste template is available on the Tasks page itself
(click *"⚙️ Make Hermes actually work on these tasks"*); the gist is:

```text
Look at the task list under /mnt/austausch/wiki/blog/aufgaben.md and work
on the tasks assigned to <agent_name> if any are open. Tasks assigned to
<user_name> are handled by the user. Once a task is finished, mark it as
done in aufgaben.md.

IMPORTANT:
- If several tasks are assigned to <agent_name>, work them one after another.
- Work structured: solve one task, mark it as done, only then start the next.
- Tasks are executed without further questions to <user_name>.
```

Recommended frequency: **every 2–4 hours** (`0 */2 * * *`). The Portal
takes care of writing/reading `aufgaben.md`, the cronjob takes care of
making Hermes act on it. New installations get a default `aufgaben.md`
auto-created on first access — nothing to set up on the agent side first.

### 📰 News page — Hermes fetches your RSS feeds

The **News** page in Hermes Portal lists posts that your `blog_generator.py`
on the agent writes into `posts.json`. RSS feed sources live in
**Settings → 🛰️ App → RSS feeds**.

**Setup in 2 steps:**
1. **Settings → 🛰️ App → "🛠 Agent scripts"** — click *Install on agent*
   next to `blog_generator.py`. The Portal copies the bundled script via
   local FS or SFTP. An existing different file is kept as
   `blog_generator.py.bak-<timestamp>`.
2. **Cronjob on the agent** — run the generator 3× per day (morning, noon,
   evening — `0 7,12,19 * * *`). Copy the prompt from the News page
   (*"⚙️ Make Hermes generate the news for you"*):

```text
Run the news generator: python3 /mnt/austausch/wiki/blog/blog_generator.py

The script loads the feeds configured in Hermes Portal, sorts the articles and
writes the report. Just run it and do not change it.

Then report briefly how many articles were included and which feeds returned errors.
```

**How your feeds reach the script (since v1.4.7):** every time you save the
settings, the Portal writes `portal_config.json` next to the script. That
way your feeds also apply when Hermes starts the script from a cronjob. The
file contains no passwords or tokens. RSS and Atom both work.

Two options sit below the feed list: *Filter out political headlines* (German
keyword list, also used by the briefing) and *Translate foreign-language
articles* (sends title and teaser to the MyMemory service). Both are on by default.

If `posts.json` doesn't exist yet (fresh install), the News page shows
a friendly hint instead of an error.

### ☕ Briefing page — your daily overview

`daily_briefing.py` is installed the same way (**Settings → 🛰️ App → 🛠 Agent
scripts**) and needs nothing but Python 3 on the agent. Choose the content in the
briefing settings on the same tab. Sections without a value are left out.

| Setting | Effect |
|---------|--------|
| Weather coordinates, time zone, place | Weather for your location |
| GitHub user, forum RSS, BVG stop | One section each |
| Crypto | CoinGecko IDs, e.g. `bitcoin,ethereum` |
| Precious metals | Gold and silver on/off |
| Home Assistant address | Errors and available updates; needs `HASS_TOKEN` in `~/.hermes/.env` or a Home Assistant connection set up in Hermes |
| Telegram | Sends a short version on cronjob runs; needs `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (or `TELEGRAM_HOME_CHANNEL`) in `~/.hermes/.env`; off by default |

Then add a cronjob, e.g. daily at 7:00 (`0 7 * * *`), that runs
`python3 /mnt/austausch/wiki/scripts/daily_briefing.py`.

If the cronjob uses a script instead of a prompt, Hermes only accepts files from
`~/.hermes/scripts/`. Put a small start script there, e.g. `daily_briefing.sh`:

```bash
#!/usr/bin/env bash
exec python3 /mnt/austausch/wiki/scripts/daily_briefing.py
```

Nothing else belongs in it: `daily_briefing.py` reads the credentials from
`~/.hermes/.env` itself. Do not `echo` them in the start script, because the output of a
cronjob script goes to Hermes and can end up in messages and logs.

### 📡 Live answers in the chat

Since v1.4.9 the answer appears while Hermes writes it. You see every tool call right
away and answer questions directly in the chat:

- **Approve a command:** *Allow once*, *For this session*, *Always allow* or *Deny*.
  Only the choices Hermes itself permits are offered.
- **Question from Hermes:** click a suggestion or write your own answer.

The Portal detects on its own which route to take:

| Hermes version | Route |
|----------------|-------|
| 0.23 and later | connects to the running Hermes gateway (`hermes gateway attach`), in SSH mode through the SSH connection. No port has to be opened. |
| older versions with `tui_gateway` (tested: 0.16 and 0.19) | a separate Hermes process per message |
| all others | as before: the answer appears all at once |

**🔍 Check** under **Settings → 🛰️ App → "Show answers live"** tells you which route is
active. You can also turn live answers off there. If the connection fails, the Portal
automatically uses the previous route for 10 minutes. A message is never run twice. With
older versions, sessions with their own reasoning level (and, depending on the version,
their own model) still use the previous route.

The Portal does not pass on passwords: if Hermes asks for a sudo password or a secret,
it declines and tells you so in the chat.

---

### 🗂️ Kanban page

Shows the task board that ships with Hermes (`hermes kanban`). It is independent of the
"Tasks" page, which still works with `aufgaben.md`.

- Create cards and boards; assign, comment, block, resume, complete, archive and delete cards
- Clean up "Done" with 🧹: everything, or only cards older than 7 or 30 days
- View the result, runs and log of every card
- Refreshes on its own while the page is visible
- Shows on the card why it did not end up in "Done" after a run

**Task completed, but not in "Done"?** A card is only done once the model reports it to Hermes
(tool `kanban_complete`). Some models just answer with text instead. Hermes counts that as a
failure, runs the card again and finally moves it to "Blocked". Check the log in that case and
choose "Mark as done".

**Important:** Hermes works on assigned cards in "Ready" on its own as soon as its gateway
is running. New cards therefore go to "Ideas" first unless you clear the checkbox. "Let
Hermes work out the details" completes the description and releases the card.

If your Hermes version has no Kanban yet, the page says so. You can hide it under
**Settings → 🛰️ App → Menu items visible**.

---

### 🔌 Manage MCP servers

**Settings → 🔌 MCP** maintains the MCP servers of Hermes, i.e. the `mcp_servers` section of
`config.yaml`: add, edit, turn on and off, test, delete.

**Set up Home Assistant**

1. In Home Assistant, add the **Model Context Protocol Server** integration and create a
   long-lived access token in your profile under *Security*.
2. In the Portal choose **🏠 Add Home Assistant**, check the address
   (`http://<home-assistant>:8123/api/mcp`), paste the token, save. The address must be
   reachable from the Hermes host.
3. **🔍 Test** really connects and lists the tools it finds.
4. **🔄 Restart gateway** so that Telegram and other running channels pick up the change.

**How the Portal handles tokens**

- A new token goes into Hermes' `.env`; `config.yaml` only holds a reference (the same
  notation `hermes mcp add` uses).
- Stored secrets never leave the Hermes host. The UI only shows `••••••`; leave it as it is
  to keep the old value.
- Only the affected lines are changed, comments stay. The previous version is kept next to
  it as `config.yaml.portal-bak`. Note: if it held a token in plain text, so does this backup.

> ⚠️ The Portal has no login of its own. Anyone who can open it can also add MCP servers,
> and those with their own command run on the Hermes host. Do not expose it publicly.

---

### 🎤 Microphone in the chat

**Browsers only allow the microphone over HTTPS or on `localhost`.** If you open
Home Assistant or the Portal via an address such as
`http://homeassistant.local:8123` or `http://<ip>:8090`, the browser blocks it,
not the Portal. Allowing it in the site settings is usually not enough.

- **Permanent fix:** open Home Assistant or the Portal through an HTTPS address.
- **Quick test in Chrome/Edge:** open
  `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, enter your address
  (e.g. `http://homeassistant.local:8123`), enable the flag and restart the
  browser. Use this for testing only, it weakens protection for that address.

**Microphone is on, but no text appears?** Live text comes from the browser's
speech recognition. In Chrome that is an online service, and some browsers do not
have it. The chat therefore also records your speech. If no live text arrives,
Hermes transcribes the recording once you stop speaking or click the microphone. This requires speech-to-text
(`stt`) to be set up in Hermes. The line below the input shows whether sound is
arriving and what went wrong.

---

## 🛠 Troubleshooting

| Symptom | Fix |
|---------|-----|
| Portal loads, but no agent connection | Test SSH manually: `ssh -p 22 root@<agent-ip> "echo ok"`. If that fails, the agent host or firewall is blocking. |
| SSH key rejected | On the agent: `chmod 600 ~/.ssh/authorized_keys`, `chmod 700 ~/.ssh`, `chown -R root:root ~/.ssh`. |
| Monaco editor empty in Chat | Re-run `python _wiki_server/scripts/fetch_monaco.py` (only relevant for source installs — Docker/desktop installers bundle it). |
| Wiki pages not showing | Check `exchange_path` in Settings — must point to the actual share. |
| News/RSS feeds not loading | Run `python3 <exchange_path>/wiki/blog/blog_generator.py` on the agent. It lists every feed with its article count or error, and says whether the feeds come from the Portal. |
| News still use the old default feeds | Update the script under **Settings → 🛰️ App → 🛠 Agent scripts** and save the settings once, so that `portal_config.json` exists next to it. |
| Microphone blocked or no text appears | See [Microphone in the chat](#-microphone-in-the-chat). |
| Briefing never updates | Check the cronjob: `hermes cron list` on the agent. |
| Docker container won't start | `docker compose logs` — usually port 8090 conflict or volume permission. |
| macOS: "Damaged" or "can't be opened" | `xattr -dr com.apple.quarantine "/Applications/Hermes Portal.app"`, then start it again. |
| Windows SmartScreen warning | Click *More info* → *Run anyway*. We don't have an EV code-signing cert. |
| HA add-on Find-IP shows container subnet | Portal runs in HA's Docker network — manually enter your LAN subnet (`192.168.x`) in the scan input. |

**Smoke tests after install:**

```bash
curl -s http://localhost:8090/api/refresh
curl -s http://localhost:8090/api/settings/app | python3 -m json.tool
curl -s http://localhost:8090/api/dashboard/status | python3 -m json.tool
```

---

## 🏗 Architecture

```
┌──────────────────────┐        ┌──────────────────────┐
│  Hermes Portal       │  HTTP  │     Browser /        │
│  (Flask + waitress)  │ ◄────► │   native window      │
└──────────┬───────────┘        └──────────────────────┘
           │
           │ local : Path() + subprocess
           │ ssh   : paramiko (SFTP + exec)
           ▼
┌──────────────────────┐
│  Hermes Agent        │
│  /mnt/austausch      │ ← wiki content, briefing, shared folder
│  /root/.hermes       │ ← SOUL.md, USER.md, MEMORY.md, cron, logs
└──────────────────────┘
```

---

## 🤝 Contributing

- **Bug reports** → [Issues](https://github.com/jayjojayson/Hermes-Portal/issues)
- **Questions / show-and-tell** → [Discussions](https://github.com/jayjojayson/Hermes-Portal/discussions)
- **New language** → drop a `<code>.json` into `_wiki_server/i18n/` (see
  existing `en.json` as template) and open a PR — appears automatically in
  the language switcher
- **Tests** → `pip install -r requirements-dev.txt`, then `python -m pytest`. They
  simulate Hermes, so no Hermes installation or network is needed; GitHub runs them on
  every push to `main` and every pull request
- **Code contributions** → fork, branch, PR. See `CONTRIBUTING.md` (TBD).

---

## 🔐 License

Apache License 2.0 — see [LICENSE](LICENSE).

The idea for live answers via the gateway, the Kanban page, MCP management and tests came
from the fork by [BWC4WIFE](https://github.com/BWC4WIFE/Hermes-Portal). Thank you!

---

<p align="center">
  <sub>Made with ☕ and 🤖 · <a href="README.de.md">🇩🇪 Deutsche Version</a></sub>  
  <sub>Used claude to make this·</sub>
</p>
