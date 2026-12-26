<p align="center">
  <img src="hermes-portal-logo.png" alt="Hermes Portal Logo" width="180">
</p>

<h1 align="center">Hermes Portal GUI</h1>

<p align="center">
  <strong>Modernes Web-Frontend für den Hermes-Agent</strong><br>
  Wiki · News · Briefing · Aufgaben · Datei-Explorer · Code-Editor-Chat · Live-Logs · Settings
</p>

<p align="center">
  <a href="https://github.com/jayjojayson/Hermes-Portal/releases"><img src="https://img.shields.io/github/v/release/jayjojayson/Hermes-Portal?label=Release&color=22c55e" alt="Latest Release"></a>
  <a href="https://github.com/jayjojayson/Hermes-Portal/releases"><img src="https://img.shields.io/github/downloads/jayjojayson/Hermes-Portal/total?color=60a5fa&label=Downloads" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jayjojayson/Hermes-Portal?color=f59e0b" alt="License"></a>
  <a href="https://github.com/jayjojayson/Hermes-Portal/discussions"><img src="https://img.shields.io/badge/💬-Discussions-2ea44f" alt="Discussions"></a>
  <a href="README.md"><img src="https://img.shields.io/badge/🇬🇧-English-000?style=flat" alt="English README"></a>
</p>

<div align="center">
  
[![Buy Me a Coffee](https://img.shields.io/badge/Ko--fi-Buy%20Me%20a%20Coffee-darkgreen?style=flat&logo=ko-fi&logoColor=white)](https://ko-fi.com/jayjojayson)
[![Support](https://img.shields.io/badge/%20-Support%20Me-darkgreen?style=flat&logo=paypal&logoColor=white)](https://www.paypal.me/quadFlyerFW)
</div>

<p align="center">
Wenn euch die App gefällt würde ich mich über einen Stern ⭐ von euch freuen. 🤗 
</p>

> 🇬🇧 **English readme** → [README.md](README.md)


---

## ✨ Was ist das?

Hermes Portal verbindet sich mit deinem **Hermes-Agent** (lokal in einer VM oder
remote via SSH) und stellt seine Daten und Werkzeuge in einer Dark-Mode-Web-UI
zur Verfügung:

- **🏠 Dashboard** — Agent-Status, offene Aufgaben, News-Schlagzeilen, System-Stats (CPU/RAM/Disk; Klick auf CPU oder RAM zeigt den Verlauf bis 24 Stunden)
- **📚 Wiki** — Markdown-Editor mit Toolbar und Live-Vorschau, ganzer Beitrag per Klick kopierbar, Tags, Volltextsuche, .md-Import/-Export
- **📰 News** — RSS-Aggregator (konfigurierbar)
- **☕ Briefing** — täglich generiertes Briefing (Wetter, GitHub, Krypto, …)
- **✅ Aufgaben** — Aufgabenliste mit Bearbeiter (Agent + User)
- **🗂️ Kanban** — das Aufgaben-Board von Hermes: Karten anlegen, zuweisen, kommentieren und verfolgen ([mehr](#️-kanban-seite))
- **📂 Explorer** — Datei-Browser für deinen Austausch-Ordner: Dateien, ganze Ordner (Drag & Drop) und ZIP-/TAR-Archive hochladen (werden beim Import entpackt), Ordner als ZIP herunterladen
- **💬 Chat** — Arbeiten mit Hermes wie in der Desktop-App:
  - 🗂️ Seitenleiste mit deinen **Hermes-Sessions** (aus `~/.hermes/state.db`), nach Tagen gruppiert — fortsetzen, 📌 anheften, ✎ umbenennen, 🗑 löschen, als Markdown speichern
  - 🔍 **Suche in allen Nachrichten** (Strg/⌘ K) und in der offenen Unterhaltung (Strg/⌘ F)
  - 📡 **Live-Antworten:** Text und Tool-Aufrufe erscheinen, während Hermes arbeitet; Freigaben und Rückfragen beantwortest du mit einem Klick ([mehr](#-live-antworten-im-chat))
  - ⏳ **Warteschlange:** Weiterschreiben, während Hermes arbeitet; die Nachricht wird danach gesendet oder mit „↪ Jetzt mitgeben“ als Hinweis in die laufende Antwort gegeben. ↑/↓ holt frühere Nachrichten zurück, Entwürfe bleiben pro Session erhalten
  - ↔️ Session-Liste und Explorer in der Breite ziehbar (Doppelklick auf die Linie setzt zurück)
  - ⏹ Echter Stopp-Button (beendet den laufenden Hermes-Prozess, lokal und per SSH)
  - ⚙️ Tool-Aufrufe und 💭 Gedankengang nach der Antwort in einer aufklappbaren Zeile, Markdown-Antworten mit kopierbarem Code, anklickbare Dateipfade
  - 📝 Eingebauter Monaco-Editor mit Dateibaum: anlegen, hochladen (auch Ordner), umbenennen, löschen, herunterladen; Strg/Cmd+S, Konflikterkennung, Vorschau für Bilder/PDF/Audio/Video
  - 📎 Anhänge, auch per Einfügen aus der Zwischenablage, landen im Austauschordner auf der VM, damit Hermes sie auch im SSH-Modus lesen kann
  - 🎤 Spracheingabe (live im Browser, sonst schreibt Hermes mit; [braucht HTTPS oder localhost](#-mikrofon-im-chat)) · 📁 Server-side Folder-Picker (oder SMB-Pfad)
  - 🧠 Zeigt das aktive Modell und wie voll der Kontext ist; wechseln wie `/model` in Telegram (Auswahl mit derselben Liste, pro Session oder `--global`)
  - ⌨️ Slash-Befehle mit Vorschlägen: `/new [titel]`, `/title`, `/model`, `/reasoning`, `/status`, `/usage`, `/retry`, `/stop`, `/restart`, `/yolo`, `/version`, `/help` (`//text` schickt Text mit „/“ unverändert)
  - ↑↓ Zum Anfang oder Ende eines Chats springen; Sessions öffnen beim neuesten Beitrag
  - Optionaler **Yolo-Modus** (Schalter im Chat oder in den Settings) lässt Hermes Befehle ohne Rückfrage ausführen
- **⚡ Aktivität** — Live-Log aller Hermes-Aktionen (bleibt stehen, wo du hingescrollt hast)
- **⚙️ Settings** — Cronjobs, Personality/Memory, Skills, **MCP-Server** (z. B. [Home Assistant](#-mcp-server-verwalten)), References, Usage-Stats (Tagesdetails + Verlauf über 7/30/90 Tage), App-Config (mit SSH-Key-Wizard), Support

---

## 🚀 Installation

> Es gibt viele Mglichkeiten das Hermes Portal zu nutzen, du kannst es direkt vom Hermes Agenten in seiner VM installieren lassen, oder als App in Home Assistant einbinden, als Docker lokal oder in proxmox laufen lassen oder direkt als App für dein OS (mac, linux, win) installieren und nutzen.

> Hermes Agent installiert für dich oder du machst es manuell.

### 📦 Docker (empfohlen, alle Plattformen)

```bash
# 1) Repo klonen
git clone https://github.com/jayjojayson/Hermes-Portal.git
cd Hermes-Portal

# 2) Container starten
docker compose up -d

# 3) Browser öffnen
open http://localhost:8090       # macOS
xdg-open http://localhost:8090   # Linux
start http://localhost:8090      # Windows (PowerShell)
```

Beim ersten Start lädt Docker den Monaco-Editor (~14 MB) automatisch mit
herunter. Bei `docker compose up` ohne `-d` siehst du den Live-Log.

**Konfiguration:** alles in der UI unter **⚙️ Settings → 🛰️ App** —
SSH-Verbindung zur Hermes-VM, Agent-Name, Pfade, RSS-Feeds.

---

### 🏠 — Home Assistant Add-on

<details>
<summary><strong>🔌 Hermes Portal — Home Assistant Add-on</strong></summary>

Installation  
In Home Assistant: Einstellungen → Add-ons → Add-on Store → ⋮ → Repositories.  
URL eintragen: `https://github.com/jayjojayson/Hermes-Portal`  

(Das Repo ist seit v0.7.0 ein voll installierbares HA-Add-on: `repository.yaml`  
+ `hermes_portal/` im Root, das Add-on baut sich beim Install self-contained  
direkt aus dem Git-Tag — kein `prepare.sh` mehr nötig.)  

Add-on **Hermes Portal** auswählen und installieren.  
Konfiguration setzen (siehe Optionen unten), dann starten.  

Öffne den Reiter über die Sidebar (Ingress) oder direkt:  

`http://<ha-ip>:8090`

---

### Konfiguration

| Option | Beschreibung | Default |
|---|---|---|
| `agent_name` | Name deines Hermes-Agents (statt "Wally") | `Hermes` |
| `user_name` | Wie der Agent dich anspricht | `Du` |
| `connection_mode` | `local` (im HA-Host) oder `ssh` (Hermes auf anderem PC) | `ssh` |
| `agent_host` | IP/Hostname des Hermes-Agents (bei SSH-Mode) | `""` |
| `ssh_user` | SSH-User auf dem Hermes-Host | `root` |
| `ssh_port` | SSH-Port | `22` |
| `ssh_password` | Optional, falls kein Key verwendet wird | `""` |
| `exchange_path` | Pfad zum Austausch-Ordner auf dem Hermes-Host | `/share` |

Weitere Settings (RSS-Feeds, Persönlichkeit, Pfade) konfigurierst du nach dem Start direkt in der Portal-UI unter ⚙️ Settings → 🛰️ App.  

---

### SSH-Key statt Passwort

In der Portal-UI unter `Settings → App` den Pfad  
`/data/.ssh/id_ed25519` eintragen.  

Lege den Key in deinem HA unter  
`/addon_configs/<slug>/ssh/` ab, dann ist er im Container unter  
`/data/.ssh/` verfügbar.  

(Volume-Mapping ist im `config.yaml` voreingestellt.)

</details>

---

### 🍎 macOS (natives Binary, kein Docker)

<details>
<summary><strong>Schritt-für-Schritt-Anleitung</strong> (5 Minuten)</summary>

```bash
# 1) Voraussetzungen prüfen (Python 3.11+)
python3 --version

# 2) Repo klonen
git clone https://github.com/jayjojayson/Hermes-Portal.git
cd Hermes-Portal

# 3) Virtual Env anlegen + Dependencies installieren
python3 -m venv venv
source venv/bin/activate
pip install -r _wiki_server/requirements.txt

# 4) Monaco-Editor (für Chat-Code-Editor) einmalig holen
python _wiki_server/scripts/fetch_monaco.py

# 5) Starten
python _wiki_server/wiki_app.py
# → Browser öffnet sich nicht automatisch. Manuell: http://127.0.0.1:8090
```

**Als Hintergrund-Dienst (mit launchd):** siehe [`docs/launchd.plist`](docs/launchd.plist).

</details>

<details>
<summary><strong>Alternative: fertiges .dmg-Installer-Image</strong> (kein Python nötig)</summary>

Aus den [Releases](https://github.com/jayjojayson/Hermes-Portal/releases)
`Hermes-Portal-macOS.dmg` laden (Apple Silicon, M1/M2/M3/M4 — Intel-Macs
ab v1.0.0 nicht mehr im Release, dort Repo klonen + `pyinstaller` selbst).
DMG öffnen → `Hermes Portal.app` in den Programme-Ordner ziehen.

**Wichtig — Erster Start (Gatekeeper-Workaround):**
Die App ist ad-hoc-signiert, **nicht** von Apple notarisiert (das würde
einen kostenpflichtigen Apple-Developer-Account voraussetzen). Beim
Doppelklick blockiert macOS sie daher zunächst.
Workaround **vor** dem Öffnen: Quarantine-Flag an der DMG
entfernen:

```bash
xattr -dr com.apple.quarantine ~/Downloads/Hermes-Portal-macOS.dmg
```

Anschließend DMG öffnen und `Hermes Portal.app` auf „Programme“ ziehen. Schon
kopiert? Dann stattdessen *Systemeinstellungen → Datenschutz & Sicherheit →
Dennoch öffnen*. Wer eine frühere Version per PKG installiert hat, wählt
„Ersetzen“; die Einstellungen bleiben erhalten.

</details>

---

### 🐧 Linux (Debian/Ubuntu/Fedora)

<details>
<summary><strong>Schritt-für-Schritt-Anleitung</strong> (5 Minuten)</summary>

```bash
# 1) Voraussetzungen
sudo apt update && sudo apt install -y python3 python3-venv python3-pip git

# 2) Repo klonen
git clone https://github.com/jayjojayson/Hermes-Portal.git /opt/hermes-portal
cd /opt/hermes-portal

# 3) Virtual Env + Dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r _wiki_server/requirements.txt
python _wiki_server/scripts/fetch_monaco.py

# 4) Starten
python _wiki_server/wiki_app.py
# → http://localhost:8090
```

**Als systemd-Service** (automatischer Start nach Reboot):

```bash
sudo cp docs/systemd.service /etc/systemd/system/hermes-portal.service
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-portal
```

</details>

<details>
<summary><strong>Alternative: AppImage</strong> (kein Python, kein Install)</summary>

Lade die neueste `Hermes-Portal-Linux.AppImage` aus den
[Releases](https://github.com/jayjojayson/Hermes-Portal/releases) und starte
sie direkt:

```bash
chmod +x Hermes-Portal-Linux.AppImage
./Hermes-Portal-Linux.AppImage
```

Portable Variante (entpacktes Bundle): `Hermes-Portal-Linux.tar.gz`
herunterladen, entpacken, `./hermes-portal/hermes-portal` starten.

</details>

---

### 🪟 Windows

<details>
<summary><strong>Schritt-für-Schritt-Anleitung mit Python</strong> (10 Minuten)</summary>

```powershell
# 1) Python 3.11+ installieren von https://www.python.org/downloads/
#    WICHTIG: "Add Python to PATH" anhaken!

# 2) Repo klonen (Git for Windows: https://gitforwindows.org/)
git clone https://github.com/jayjojayson/Hermes-Portal.git
cd Hermes-Portal

# 3) Virtual Env + Dependencies
python -m venv venv
venv\Scripts\activate
pip install -r _wiki_server\requirements.txt
python _wiki_server\scripts\fetch_monaco.py

# 4) Starten
python _wiki_server\wiki_app.py
# → http://127.0.0.1:8090
```

</details>

<details>
<summary><strong>Alternative: fertiger Installer (.exe)</strong> (kein Python nötig)</summary>

Lade die neueste `Hermes-Portal-Setup.exe` aus den
[Releases](https://github.com/jayjojayson/Hermes-Portal/releases) und führe
den Setup-Wizard aus (Inno Setup, deutsch). Legt Start-Menü-Eintrag und
optional Desktop-Verknüpfung an, Uninstaller über Apps & Features.
Firewall fragt einmal nach Netzwerk-Zugriff → erlauben.

Portable Variante: `Hermes-Portal-Windows.zip` herunterladen, entpacken,
`hermes-portal.exe` direkt starten.

</details>

---

## 🤖 Hermes-Agent-Setup-Prompts

Damit du Hermes nicht jeden Befehl manuell eintippen musst, hier fertige Prompts
zum Einfügen in den Hermes-Chat oder per `hermes -z "<prompt>"`.

<details>
<summary><strong>🔌 SSH-Einrichtung auf der Hermes-VM (automatisch)</strong></summary>

Der gleiche Prompt steckt in der App-Tab → SSH-Wizard → „🤖 Automatisch"-Akkordeon
und wird dort dynamisch mit deinem Pubkey, SSH-User und Port befüllt. Manuell:

```
Hallo Hermes! Richte bitte SSH-Zugriff für das Hermes Portal ein.

Ziel: Das Portal (läuft als Docker auf einem anderen Gerät im LAN) soll dich
via SSH erreichen.

1) Stelle sicher, dass ein SSH-Server läuft:
   • Prüfe ob `sshd` installiert ist: `which sshd` oder `systemctl status ssh`.
   • Falls nicht installiert: `apt install -y openssh-server`
   • Aktiviere und starte: `systemctl enable --now ssh`.

2) Lege den Public-Key für User `root` an:
   • `mkdir -p ~root/.ssh && chmod 700 ~root/.ssh`
   • Hänge folgenden Public-Key an `~root/.ssh/authorized_keys` an
     (Mode 600 setzen): <DEIN_PUBKEY_HIER>
   • `chown -R root:root ~root/.ssh`

3) Stelle sicher, dass SSH-Port 22 nach außen erreichbar ist:
   • `ufw allow 22/tcp` oder firewalld/nftables entsprechend.

4) Teste lokal: `ssh -p 22 root@localhost "echo ok"`.

Melde dich bei Problemen mit OS/Distro, Port, Firewall-Status.
```

</details>

<details>
<summary><strong>📁 SMB-Share von macOS / Windows zur Hermes-VM</strong></summary>

```
Hallo Hermes! Mounte bitte einen SMB-Share von meinem Computer auf dieser VM,
damit ich darin gemeinsam mit dir arbeiten kann.

Mein Setup:
- Mein Computer: <HOST_OR_IP> (im selben LAN)
- Freigegebener Share: <SHARE_NAME>
- Username: <USERNAME>

Bitte:
1) `apt install -y cifs-utils` (oder Distro-Äquivalent)
2) Mountpunkt anlegen: `mkdir -p /mnt/macshare`
3) Credentials-File `/root/.smbcreds` mit username/password anlegen (chmod 600)
4) In /etc/fstab eintragen:
   //<HOST_OR_IP>/<SHARE_NAME> /mnt/macshare cifs credentials=/root/.smbcreds,uid=0,gid=0,iocharset=utf8 0 0
5) `mount -a` und Erfolg melden.

Wenn fertig, kann ich im Hermes-Portal als „Shared Folder" `/mnt/macshare` eintragen.
```

</details>

<details>
<summary><strong>📥 Hermes Portal in eigener VM installieren</strong></summary>

```
Hallo Hermes! Installiere bitte das Hermes Portal lokal auf dir selbst, damit
ich es ohne SSH-Setup nutzen kann.

1) `git clone https://github.com/jayjojayson/Hermes-Portal.git /opt/hermes-portal`
2) `cd /opt/hermes-portal/_wiki_server`
3) `python3 -m venv venv && venv/bin/pip install -r requirements.txt`
4) `venv/bin/python scripts/fetch_monaco.py` (einmalig Monaco holen)
5) systemd-Service einrichten:
   `cp ../docs/systemd.service /etc/systemd/system/hermes-portal.service`
   `systemctl daemon-reload && systemctl enable --now hermes-portal`
6) Firewall: `ufw allow 8090/tcp`
7) Melde dich mit deinem LAN-Hostname + Port, ich öffne dann im Browser
   `http://<host>:8090`.
```

</details>

---

## ⚙️ Konfiguration

Alle Einstellungen liegen in `data/config.json`. Erst-Inbetriebnahme erzeugt
sie aus `_wiki_server/config.defaults.json`. **Du musst nichts manuell anlegen** —
die UI macht das.

### Wichtigste Settings (Settings → 🛰️ App)

| Key                | Beschreibung                                           | Default            |
|--------------------|--------------------------------------------------------|--------------------|
| `agent_name`       | Name deines Agenten (statt „Hermes")                   | `Hermes`           |
| `user_name`        | Wie der Agent dich anspricht                           | `Du`               |
| `connection_mode`  | `local` (gleiche Maschine) oder `ssh` (Remote-Hermes)  | `local`            |
| `agent_host`       | IP/Hostname der Hermes-VM (bei SSH-Mode)               | `127.0.0.1`        |
| `ssh_user`         | SSH-Benutzer                                           | `root`             |
| `ssh_key_path`     | Pfad zum privaten Key (bevorzugt vor Passwort)         | (leer)             |
| `exchange_path`    | Austausch-Ordner auf dem Hermes-Host                   | `/mnt/austausch`   |
| `hermes_home`      | Hermes-Konfig-Verzeichnis                              | `/root/.hermes`    |
| `hermes_bin`       | Pfad/Name der hermes-CLI                               | `hermes`           |
| `chat_live`        | Antworten im Chat live anzeigen                        | `true`             |
| `show_kanban`      | Kanban-Seite im Menü zeigen                            | `true`             |
| `rss_feeds`        | Liste `{name, url}` für News und Briefing (RSS/Atom)   | Heise-Defaults     |
| `news_filter_politics` | Politische Schlagzeilen aussortieren               | `true`             |
| `news_translate`   | Fremdsprachige Meldungen übersetzen (MyMemory)         | `true`             |
| `category_entity_label`  | Label für Wiki-Kategorie 1                       | `Entitäten`        |
| `category_concept_label` | Label für Wiki-Kategorie 2                       | `Konzepte`         |

Jedes Setting auch via **Environment-Variable** überschreibbar:
`HP_AGENT_NAME=Athena`, `HP_AGENT_HOST=192.168.1.42` etc.

---



## 🏗️ Architektur

```
┌──────────────────────┐        ┌──────────────────────┐
│  Hermes Portal       │  HTTP  │     Browser          │
│  (Flask + Gunicorn)  │ ◄────► │  (Dashboard, …)      │
└──────────┬───────────┘        └──────────────────────┘
           │
           │ local : Path() + subprocess
           │ ssh   : paramiko (SFTP + exec) — thread-safe gelockt
           ▼
┌──────────────────────┐
│  Hermes-Agent        │
│  /mnt/austausch      │  Wiki-Inhalte, Briefing-Output, Shared-Folder
│  /root/.hermes       │  SOUL.md, USER.md, MEMORY.md, cron/jobs.json, logs/
└──────────────────────┘
```

Alle Pfadzugriffe und CLI-Calls gehen durch
[`hermes_client.py`](_wiki_server/hermes_client.py). Im `local`-Mode ist das ein
direkter `Path()`+`subprocess`-Aufruf, im `ssh`-Mode läuft alles über paramiko
(SFTP für Dateien, SSH-Exec für Befehle) — mit Lock pro Operation, damit Flasks
threaded-Mode den SFTP-Channel nicht zerschießt.

| Modul | Aufgabe |
|-------|---------|
| [`hermes_chat.py`](_wiki_server/hermes_chat.py) | Sessions, Antwort-Jobs, Modelle |
| [`hermes_live.py`](_wiki_server/hermes_live.py) | Live-Antworten über das Hermes-Gateway |
| [`hermes_kanban.py`](_wiki_server/hermes_kanban.py) | Kanban über `hermes kanban … --json` |
| [`hermes_mcp.py`](_wiki_server/hermes_mcp.py) | MCP-Server in `config.yaml` und `.env` |

Neue Module müssen auch in [`hermes_portal/Dockerfile`](hermes_portal/Dockerfile) stehen, weil
das Add-on sie einzeln kopiert. Ein Test prüft das.

---

## 🛠️ Entwicklung

```bash
cd _wiki_server
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python scripts/fetch_monaco.py

# Mit eigenen Defaults starten
HP_AGENT_NAME=TestAgent HP_EXCHANGE_PATH=/tmp/exchange \
    venv/bin/python wiki_app.py
```

### Automatische Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Die Tests spielen Hermes nach und brauchen weder eine Hermes-Installation noch Netzwerk.
Auf GitHub laufen sie bei jedem Push auf `main` und bei jedem Pull Request.

### Smoke-Tests

```bash
curl -s http://localhost:8090/api/refresh
curl -s http://localhost:8090/api/settings/app | python3 -m json.tool
curl -s http://localhost:8090/api/dashboard/status | python3 -m json.tool
```

### Vollständige Routen-Liste

<details>
<summary><strong>116 HTTP-Routen</strong> (klick zum Ausklappen)</summary>

| Methode | Pfad |
|---------|------|
| GET | `/` |
| GET | `/activity/` |
| GET | `/api/activity/log` |
| GET | `/api/agent-scripts` |
| GET | `/api/agent-scripts/<key>/content` |
| POST | `/api/agent-scripts/<key>/install` |
| GET, POST | `/api/aufgaben` |
| GET | `/api/briefing/config` |
| POST | `/api/briefing/config` |
| GET | `/api/briefing/info` |
| GET | `/api/briefing/render` |
| POST | `/api/briefing/run` |
| POST | `/api/chat/command` |
| GET | `/api/chat/jobs` |
| GET | `/api/chat/jobs/<job_id>` |
| POST | `/api/chat/jobs/<job_id>/answer` |
| POST | `/api/chat/jobs/<job_id>/steer` |
| POST | `/api/chat/jobs/<job_id>/stop` |
| GET | `/api/chat/live` |
| GET | `/api/chat/model` |
| POST | `/api/chat/model` |
| GET | `/api/chat/models` |
| GET | `/api/chat/picker/browse` |
| GET | `/api/chat/reasoning` |
| POST | `/api/chat/reasoning` |
| POST | `/api/chat/send` |
| GET | `/api/chat/search` |
| GET | `/api/chat/sessions` |
| POST | `/api/chat/sessions/<session_id>/delete` |
| GET | `/api/chat/sessions/<session_id>/export` |
| GET | `/api/chat/sessions/<session_id>/messages` |
| POST | `/api/chat/sessions/<session_id>/pin` |
| POST | `/api/chat/sessions/<session_id>/rename` |
| POST | `/api/chat/sessions/<session_id>/settings` |
| GET | `/api/chat/shared/browse` |
| POST | `/api/chat/shared/delete` |
| POST | `/api/chat/shared/folder` |
| POST | `/api/chat/shared/folder/exchange` |
| POST | `/api/chat/shared/mkdir` |
| GET | `/api/chat/shared/raw` |
| GET | `/api/chat/shared/read` |
| POST | `/api/chat/shared/rename` |
| GET | `/api/chat/shared/stat` |
| POST | `/api/chat/shared/upload` |
| POST | `/api/chat/shared/write` |
| POST | `/api/chat/transcribe` |
| POST | `/api/chat/upload` |
| GET | `/api/dashboard/status` |
| GET | `/api/hermes/status` |
| GET | `/api/kanban` |
| GET | `/api/kanban/assignees` |
| POST | `/api/kanban/boards` |
| POST | `/api/kanban/clear` |
| POST | `/api/kanban/tasks` |
| GET | `/api/kanban/tasks/<task_id>` |
| POST | `/api/kanban/tasks/<task_id>/<what>` |
| GET | `/api/kanban/tasks/<task_id>/log` |
| GET, POST | `/api/mcp` |
| POST | `/api/mcp/<path:name>/<what>` |
| GET | `/api/news` |
| GET | `/api/pages` |
| POST | `/api/quick-prompt` |
| GET | `/api/references` |
| DELETE | `/api/references/<path:url_key>` |
| GET, PUT | `/api/references/<path:url_key>` |
| GET | `/api/refresh` |
| GET | `/api/settings/app` |
| POST | `/api/settings/app` |
| POST | `/api/settings/app/discover` |
| POST | `/api/settings/app/ssh/generate` |
| POST | `/api/settings/app/ssh/import` |
| POST | `/api/settings/app/ssh/reveal` |
| GET | `/api/settings/app/ssh/status` |
| POST | `/api/settings/app/test` |
| GET | `/api/settings/memories` |
| POST | `/api/settings/memories/<file_key>` |
| DELETE, PUT | `/api/settings/memories/<file_key>/<int:entry_index>` |
| GET, POST | `/api/settings/memory` |
| DELETE | `/api/settings/skill-content` |
| GET | `/api/settings/skill-content` |
| POST | `/api/settings/skill-content` |
| GET | `/api/settings/skills` |
| GET, POST | `/api/settings/tasks` |
| DELETE, PUT | `/api/settings/tasks/<task_id>` |
| POST | `/api/settings/tasks/<task_id>/run` |
| GET | `/api/settings/usage` |
| GET | `/api/settings/usage/range` |
| GET | `/api/system-status` |
| GET | `/api/uploads` |
| DELETE | `/api/uploads/<filename>` |
| GET | `/api/version/check` |
| GET | `/api/wiki/export` |
| POST | `/api/wiki/import` |
| POST | `/api/wiki/preview` |
| GET | `/aufgaben` |
| GET | `/aufgaben/` |
| GET | `/blog/` |
| GET | `/blog/<path:filename>` |
| GET | `/briefing/` |
| GET | `/chat/` |
| GET | `/concept/<page_id>` |
| GET, POST | `/delete/<section>/<page_id>` |
| GET, POST | `/edit/<section>/<page_id>` |
| GET | `/entity/<page_id>` |
| GET | `/explorer/` |
| GET | `/explorer/<path:subpath>` |
| POST | `/explorer/delete` |
| POST | `/explorer/mkdir` |
| POST | `/explorer/upload` |
| GET | `/explorer/zip` |
| GET | `/favicon.ico` |
| GET | `/kanban/` |
| GET, POST | `/new` |
| GET | `/news` |
| GET | `/news/` |
| GET | `/search` |
| GET | `/settings/` |
| GET | `/static/uploads/<filename>` |
| GET | `/tags` |
| POST | `/upload/image` |
| GET | `/wiki` |
| GET | `/wiki/` |

</details>

---

## ✅ Aufgaben-Seite — Hermes erledigt die Arbeit

Die **Aufgaben**-Seite im Portal schreibt neue Tasks sofort in
`/<exchange_path>/wiki/blog/aufgaben.md` (kein manueller Sync nötig).
Damit Hermes diese Aufgaben auch **ausführt** (nicht nur listet),
legst du auf dem Agent einen Cronjob an, der `aufgaben.md` regelmäßig
scannt. Eine Copy-Paste-Vorlage findest du direkt auf der Aufgaben-Seite
(*„⚙️ Damit Hermes die Aufgaben auch ausführt …"* aufklappen); im
Kern sieht der Prompt so aus:

```text
Schaue dir die Aufgabenliste unter /mnt/austausch/wiki/blog/aufgaben.md an
und arbeite die angelegten Aufgaben für den Bearbeiter <agent_name> ab,
wenn welche für dich eingetragen sind. Aufgaben die mit Bearbeiter
<user_name> markiert sind, erledigt der User selber. Sobald die Aufgabe
abgeschlossen wurde, markierst du in der aufgaben.md die Aufgabe als
erledigt.

WICHTIG:
- Wenn mehrere Aufgaben für <agent_name> aufgelistet sind, werden sie
  einzeln und nacheinander abgearbeitet.
- Strukturiert: eine Aufgabe lösen, als erledigt markieren, dann erst
  mit der nächsten beginnen.
- Aufgaben werden ohne Rückfragen an <user_name> durchgeführt.
```

Empfohlene Frequenz: **alle 2–4 Stunden** (`0 */2 * * *`). Das Portal
kümmert sich um Lesen/Schreiben der `aufgaben.md`, der Cronjob sorgt
dafür, dass Hermes danach handelt. Neue Installationen bekommen beim
ersten Aufruf automatisch eine Default-`aufgaben.md` angelegt — auf der
Agent-Seite muss nichts vorbereitet werden.

## 📰 News-Seite — Hermes holt deine RSS-Feeds

Die **News**-Seite im Portal zeigt Beiträge, die dein `blog_generator.py`
auf dem Agent in `posts.json` schreibt. RSS-Quellen werden in
**Settings → 🛰️ App → RSS feeds** verwaltet.

**Setup in 2 Schritten:**
1. **Settings → 🛰️ App → „🛠 Agent-Skripte"** — Klick auf
   *„Auf Agent installieren"* neben `blog_generator.py`. Das Portal
   kopiert das mitgelieferte Skript lokal oder per SFTP. Eine vorhandene,
   abweichende Datei bleibt als `blog_generator.py.bak-<Zeitstempel>` erhalten.
2. **Cronjob auf dem Agent** — den Generator 3× täglich starten (morgens,
   mittags, abends — `0 7,12,19 * * *`). Den Prompt gibt es auf der News-Seite
   (*„⚙️ Damit Hermes die News auch generiert …"*):

```text
Führe den News-Generator aus: python3 /mnt/austausch/wiki/blog/blog_generator.py

Das Skript lädt die im Hermes Portal hinterlegten Feeds, sortiert die Meldungen
und schreibt den Bericht. Führe es nur aus und ändere nichts daran.

Gib danach kurz aus, wie viele Meldungen aufgenommen wurden und welche Feeds
Fehler gemeldet haben.
```

**So kommen deine Feeds im Skript an (ab v1.4.7):** Bei jedem Speichern der
Einstellungen legt das Portal eine `portal_config.json` neben das Skript.
Damit gelten deine Feeds auch, wenn Hermes das Skript per Cronjob startet. Die
Datei enthält keine Passwörter oder Tokens. RSS und Atom funktionieren beide.

Unter der Feed-Liste gibt es zwei Schalter: *Politische Schlagzeilen aussortieren*
(gilt auch fürs Briefing) und *Fremdsprachige Meldungen übersetzen* (Titel und
Kurztext gehen dafür an den Dienst MyMemory). Beide sind ab Werk an.

Wenn `posts.json` noch nicht existiert (frische Installation), zeigt die
News-Seite einen freundlichen Hinweis statt eines Fehlers.

## ☕ Briefing-Seite — dein Tagesüberblick

`daily_briefing.py` wird genauso installiert (**Settings → 🛰️ App → 🛠
Agent-Skripte**) und braucht auf dem Agent nur Python 3. Die Inhalte wählst du
im selben Tab in den Briefing-Einstellungen. Abschnitte ohne Wert entfallen.

| Einstellung | Wirkung |
|-------------|---------|
| Wetter-Koordinaten, Zeitzone, Ort | Wetter für deinen Standort |
| GitHub-User, Forum-RSS, BVG-Haltestelle | Je ein eigener Abschnitt |
| Krypto | CoinGecko-IDs, z. B. `bitcoin,ethereum` |
| Edelmetalle | Gold und Silber an/aus |
| Home-Assistant-Adresse | Fehler und verfügbare Updates; braucht `HASS_TOKEN` in `~/.hermes/.env` oder eine in Hermes eingerichtete Home-Assistant-Verbindung |
| Telegram | Schickt bei Cronjob-Läufen eine Kurzfassung; braucht `TELEGRAM_BOT_TOKEN` und `TELEGRAM_CHAT_ID` (oder `TELEGRAM_HOME_CHANNEL`) in `~/.hermes/.env`; ab Werk aus |

Danach einen Cronjob anlegen, z. B. täglich um 7 Uhr (`0 7 * * *`), der
`python3 /mnt/austausch/wiki/scripts/daily_briefing.py` startet.

Trägst du im Cronjob statt eines Prompts ein Skript ein, lässt Hermes nur Dateien aus
`~/.hermes/scripts/` zu. Lege dort dann ein kleines Startskript ab, z. B.
`daily_briefing.sh`:

```bash
#!/usr/bin/env bash
exec python3 /mnt/austausch/wiki/scripts/daily_briefing.py
```

Mehr gehört nicht hinein: Die Zugangsdaten liest `daily_briefing.py` selbst aus
`~/.hermes/.env`. Gib sie im Startskript nicht mit `echo` aus, denn die Ausgabe eines
Cronjob-Skripts geht an Hermes und kann in Nachrichten und Protokollen landen.

## 📡 Live-Antworten im Chat

Seit v1.4.9 erscheint die Antwort, während Hermes sie schreibt. Du siehst jeden
Tool-Aufruf sofort und beantwortest Rückfragen direkt im Chat:

- **Befehl freigeben:** *Einmal erlauben*, *Für diese Session*, *Immer erlauben* oder
  *Ablehnen*. Angeboten wird nur, was Hermes selbst zulässt.
- **Frage von Hermes:** Vorschlag anklicken oder eigene Antwort schreiben.

Welchen Weg das Portal nimmt, erkennt es selbst:

| Hermes-Version | Weg |
|----------------|-----|
| ab 0.23 | Verbindung zum laufenden Hermes-Gateway (`hermes gateway attach`), im SSH-Modus durch die SSH-Verbindung. Es muss kein Port geöffnet werden. |
| ältere Versionen mit `tui_gateway` (geprüft: 0.16 und 0.19) | eigener Hermes-Prozess pro Nachricht |
| alle anderen | wie bisher: Die Antwort erscheint am Stück |

Unter **Settings → 🛰️ App → „Antworten live anzeigen“** zeigt **🔍 Prüfen**, welcher Weg
bei dir aktiv ist. Dort lässt sich Live auch abschalten. Klappt die Verbindung nicht,
nutzt das Portal für 10 Minuten automatisch den alten Weg. Eine Nachricht wird dabei
nie doppelt ausgeführt. Bei älteren Versionen laufen Sessions mit eigener Denkstufe
(und je nach Version mit eigenem Modell) weiterhin über den alten Weg.

Passwörter gibt das Portal nicht weiter: Fragt Hermes nach einem sudo-Passwort oder
Geheimnis, lehnt es ab und sagt dir das im Chat.

---

## 🗂️ Kanban-Seite

Zeigt das Aufgaben-Board, das Hermes selbst mitbringt (`hermes kanban`). Es ist
unabhängig von der Seite „Aufgaben“, die weiter mit `aufgaben.md` arbeitet.

- Karten und Boards anlegen, Karten zuweisen, kommentieren, anhalten, fortsetzen,
  erledigen, archivieren und löschen
- „Erledigt“ mit 🧹 aufräumen: alles oder nur Karten, die älter als 7 oder 30 Tage sind
- Ergebnis, Läufe und Protokoll jeder Karte ansehen
- Aktualisiert sich von selbst, solange die Seite sichtbar ist
- Zeigt auf der Karte, warum sie nach einem Lauf nicht unter „Erledigt“ steht

**Aufgabe erfüllt, aber nicht unter „Erledigt“?** Erledigt ist eine Karte erst, wenn das
Modell sie bei Hermes abmeldet (Werkzeug `kanban_complete`). Manche Modelle antworten
stattdessen nur mit Text. Hermes wertet das als Fehlschlag, startet die Karte noch einmal
und stellt sie schließlich unter „Blockiert“. Prüfe dann das Protokoll und wähle „Als
erledigt markieren“.

**Wichtig:** Eine zugewiesene Karte in „Bereit“ arbeitet Hermes selbstständig ab,
sobald sein Gateway läuft. Neue Karten landen deshalb zuerst unter „Ideen“, wenn du
den Haken nicht entfernst. „Von Hermes ausarbeiten lassen“ ergänzt die Beschreibung
und gibt die Karte frei.

Kennt deine Hermes-Version noch kein Kanban, sagt die Seite das. Ausblenden kannst du
sie unter **Settings → 🛰️ App → Menü-Punkte sichtbar**.

---

## 🔌 MCP-Server verwalten

Unter **Settings → 🔌 MCP** pflegst du die MCP-Server von Hermes, also den Abschnitt
`mcp_servers` in `config.yaml`: anlegen, bearbeiten, an- und ausschalten, testen, löschen.

**Home Assistant einrichten**

1. In Home Assistant die Integration **Model Context Protocol Server** hinzufügen und in
   deinem Profil unter *Sicherheit* ein langlebiges Zugriffstoken erstellen.
2. Im Portal **🏠 Home Assistant hinzufügen** wählen, Adresse prüfen
   (`http://<home-assistant>:8123/api/mcp`), Token einfügen, speichern.
   Die Adresse muss vom Hermes-Host aus erreichbar sein.
3. **🔍 Testen** verbindet sich wirklich und listet die gefundenen Tools auf.
4. **🔄 Gateway neu starten**, damit auch Telegram und andere laufende Kanäle die
   Änderung übernehmen.

**So geht das Portal mit Tokens um**

- Ein neuer Token kommt in die `.env` von Hermes, in `config.yaml` steht nur ein Verweis
  (dieselbe Schreibweise wie bei `hermes mcp add`).
- Gespeicherte Geheimnisse verlassen den Hermes-Host nicht. Die Oberfläche zeigt nur `••••••`;
  lässt du das stehen, bleibt der alte Wert erhalten.
- Geändert werden nur die betroffenen Zeilen, Kommentare bleiben. Die vorige Fassung liegt
  daneben als `config.yaml.portal-bak`. Achtung: Stand dort ein Token im Klartext, steht er
  auch in dieser Sicherung.

> ⚠️ Das Portal hat keine eigene Anmeldung. Wer es öffnen kann, kann auch MCP-Server
> eintragen, und solche mit eigenem Befehl laufen auf dem Hermes-Host. Mach es nicht
> öffentlich erreichbar.

---

## 🎤 Mikrofon im Chat

**Browser erlauben das Mikrofon nur über HTTPS oder auf `localhost`.** Öffnest du
Home Assistant oder das Portal über eine Adresse wie
`http://homeassistant.local:8123` oder `http://<ip>:8090`, sperrt der Browser das
Mikrofon, nicht das Portal. Eine Freigabe in den Website-Einstellungen reicht
dann meist nicht.

- **Dauerhaft:** Home Assistant oder das Portal über eine HTTPS-Adresse öffnen.
- **Schnell zum Testen in Chrome/Edge:** unter
  `chrome://flags/#unsafely-treat-insecure-origin-as-secure` deine Adresse
  eintragen (z. B. `http://homeassistant.local:8123`), aktivieren und den Browser
  neu starten. Nur zum Testen gedacht, der Schutz für diese Adresse sinkt.

**Mikrofon ist an, aber es erscheint kein Text?** Den Live-Text liefert die
Spracherkennung des Browsers. In Chrome ist das ein Online-Dienst, manche Browser
haben sie gar nicht. Der Chat nimmt deshalb parallel auf. Kommt kein Live-Text,
wandelt Hermes die Aufnahme in Text um, sobald du aufhörst zu sprechen oder auf
das Mikrofon klickst. Dafür muss in Hermes die Spracherkennung (`stt`)
eingerichtet sein. Die Zeile unter der Eingabe zeigt, ob Ton ankommt und woran es
sonst liegt.

---

## 🛠️ Troubleshooting

| Symptom | Lösung |
|---------|--------|
| Portal lädt, aber keine Agent-Verbindung | SSH manuell testen: `ssh -p 22 root@<agent-ip> "echo ok"`. Klappt das nicht, blockt Firewall oder sshd läuft nicht. |
| SSH-Key wird abgelehnt | Auf dem Agent: `chmod 600 ~/.ssh/authorized_keys`, `chmod 700 ~/.ssh`, `chown -R root:root ~/.ssh`. |
| Monaco-Editor leer im Chat | `python _wiki_server/scripts/fetch_monaco.py` erneut ausführen (nur bei Source-Install — Docker/Desktop bündeln Monaco bereits). |
| Wiki-Seiten erscheinen nicht | `exchange_path` in Settings prüfen — muss auf den richtigen Share zeigen. |
| News/RSS lädt nicht | Auf dem Agent `python3 <exchange_path>/wiki/blog/blog_generator.py` starten. Das Skript nennt jeden Feed mit Anzahl oder Fehler und ob die Feeds aus dem Portal kommen. |
| News nutzen noch die alten Standard-Feeds | Skript unter **Settings → 🛰️ App → 🛠 Agent-Skripte** aktualisieren und die Einstellungen einmal speichern, damit `portal_config.json` daneben liegt. |
| Mikrofon gesperrt oder kein Text erscheint | Siehe [Mikrofon im Chat](#-mikrofon-im-chat). |
| Chat-Antworten erscheinen nicht live | **Settings → 🛰️ App → „Antworten live anzeigen“ → 🔍 Prüfen** nennt den Grund. Siehe [Live-Antworten](#-live-antworten-im-chat). |
| MCP-Test meldet „All connection attempts failed“ | Die Adresse ist vom Hermes-Host aus nicht erreichbar. `homeassistant.local` lässt sich dort oft nicht auflösen, dann die IP eintragen. |
| MCP-Test meldet „401 Unauthorized“ | Token falsch oder abgelaufen: Server bearbeiten und neuen Token eintragen. |
| Briefing aktualisiert sich nicht | `hermes cron list` auf dem Agent prüfen. |
| Docker-Container startet nicht | `docker compose logs` — meist Port-8090-Konflikt oder Volume-Permissions. |
| macOS: „Beschädigt" oder „kann nicht geöffnet werden" | `xattr -dr com.apple.quarantine "/Applications/Hermes Portal.app"`, danach neu starten. |
| Windows SmartScreen-Warnung | *Weitere Informationen* → *Trotzdem ausführen*. Wir haben kein EV-Code-Signing-Cert. |
| HA-Add-on Find-IP zeigt Container-Subnetz | Portal läuft im HA-Docker-Netz — manuelles LAN-Subnetz (`192.168.x`) im Scan-Feld eingeben. |
| Mac-App startet nicht (1 s offen, dann zu) | `cat ~/Desktop/hermes-portal-trace.log` zeigt, an welcher Stelle es klemmt. |

**Smoke-Tests nach Installation:**

```bash
curl -s http://localhost:8090/api/refresh
curl -s http://localhost:8090/api/settings/app | python3 -m json.tool
curl -s http://localhost:8090/api/dashboard/status | python3 -m json.tool
```

---

## ❤️ Support

Wenn dir das Projekt gefällt:

- 💙 [PayPal](https://www.paypal.me/quadFlyerFW)
- ☕ [Ko-fi](https://ko-fi.com/jayjojayson)
- ⭐ Star dem [Repository](https://github.com/jayjojayson/Hermes-Portal)
- 💬 [Discussions](https://github.com/jayjojayson/Hermes-Portal/discussions) für Fragen + Ideen
- 🐞 [Issues](https://github.com/jayjojayson/Hermes-Portal/issues) für Bug-Reports

---

## 📄 Lizenz

[Apache License 2.0](LICENSE) — frei für privaten und kommerziellen Gebrauch,
inkl. expliziter Patent-Grant. Beim Weitergeben muss eine Kopie der Lizenz
beiliegen; modifizierte Dateien sollen entsprechend gekennzeichnet werden.

Die Anregung zu Live-Antworten über das Gateway, Kanban-Seite, MCP-Verwaltung und Tests kam
aus dem Fork von [BWC4WIFE](https://github.com/BWC4WIFE/Hermes-Portal). Danke dafür!
