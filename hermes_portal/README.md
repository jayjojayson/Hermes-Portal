# Hermes Portal — Home Assistant Add-on

## Installation

1. In Home Assistant: **Einstellungen → Add-ons → Add-on Store → ⋮ → Repositories**.
2. URL deines Forks/Repos eintragen, z.B. `https://github.com/USER/hermes-portal`.
3. Add-on **Hermes Portal** auswählen und installieren.
4. Konfiguration setzen (siehe Optionen unten), dann starten.
5. Öffne den Reiter über die Sidebar (Ingress) oder direkt `http://<ha-ip>:8090`.

## Konfiguration

| Option            | Beschreibung                                            | Default          |
|-------------------|---------------------------------------------------------|------------------|
| `agent_name`      | Name deines Hermes-Agents (statt "Wally")               | `Hermes`         |
| `user_name`       | Wie der Agent dich anspricht                            | `Du`             |
| `connection_mode` | `local` (im HA-Host) oder `ssh` (Hermes auf anderem PC) | `ssh`            |
| `agent_host`      | IP/Hostname des Hermes-Agents (bei SSH-Mode)            | `""`             |
| `ssh_user`        | SSH-User auf dem Hermes-Host                            | `root`           |
| `ssh_port`        | SSH-Port                                                | `22`             |
| `ssh_password`    | Optional, falls kein Key verwendet wird                 | `""`             |
| `exchange_path`   | Pfad zum Austausch-Ordner auf dem Hermes-Host           | `/share`         |

Weitere Settings (RSS-Feeds, Persönlichkeit, Pfade) konfigurierst du **nach** dem Start
direkt in der Portal-UI unter `⚙️ Settings → 🛰️ App`.

## SSH-Key statt Passwort

In der Portal-UI unter Settings → App den Pfad `/data/.ssh/id_ed25519` eintragen.
Lege den Key in deinem HA `/addon_configs/<slug>/ssh/` ab, dann ist er im Container unter
`/data/.ssh/` verfügbar (Volume-Mapping ist im `config.yaml` voreingestellt).

## Live-Antworten, Kanban und MCP-Server

- **Chat:** Antworten, Tool-Aufrufe und Rückfragen erscheinen live. Es muss dafür kein Port
  geöffnet werden, im SSH-Modus läuft alles durch die SSH-Verbindung. Ob deine Hermes-Version
  das kann, zeigt `⚙️ Settings → 🛰️ App → Antworten live anzeigen → 🔍 Prüfen`.
- **Kanban:** zeigt das Aufgaben-Board von Hermes. Zugewiesene Karten in „Bereit“ arbeitet
  Hermes selbstständig ab.
- **Home Assistant als MCP-Server:** In Home Assistant die Integration *Model Context Protocol
  Server* hinzufügen und ein langlebiges Zugriffstoken erstellen. Im Portal unter
  `⚙️ Settings → 🔌 MCP` auf **Home Assistant hinzufügen** klicken, die Adresse
  `http://<ha-ip>:8123/api/mcp` und den Token eintragen, speichern und testen.

## Mikrofon im Chat

Browser erlauben das Mikrofon nur über **HTTPS** oder auf `localhost`. Öffnest du Home
Assistant über eine Adresse wie `http://homeassistant.local:8123`, sperrt der Browser das
Mikrofon, nicht das Portal. Eine Freigabe in den Website-Einstellungen reicht dann meist nicht.

- **Dauerhaft:** Home Assistant über eine HTTPS-Adresse öffnen.
- **Zum Testen in Chrome/Edge:** unter `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
  deine Home-Assistant-Adresse eintragen, aktivieren und den Browser neu starten.

Liefert der Browser keinen Live-Text, wandelt Hermes die Aufnahme nach dem Stoppen in Text um.
Dafür muss in Hermes die Spracherkennung (`stt`) eingerichtet sein.
