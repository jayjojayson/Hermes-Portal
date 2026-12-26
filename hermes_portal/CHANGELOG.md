# Hermes Portal — Add-on Changelog

> Home Assistant Supervisor zeigt diese Datei beim Update.
> Vollständige Projekt-History: siehe `CHANGELOG.md` im Repo-Root.

## 1.5.6

- **🎤 Mikrofon:** Die Aufnahme endet von selbst, wenn du aufhörst zu
  sprechen, und der Text erscheint ohne zweiten Klick.
- **📊 Nutzung im Chat:** Die Liste zeigt jetzt den belegten Kontext und das
  Tempo in tok/s.

## 1.5.5

- **🎤 Mikrofon:** Aus Aufnahmen wird mit Hermes ab 1.0 wieder Text.
- **🤖 Modellliste** ist wieder vollständig.

## 1.5.4

- **🗑️ Kanban aufräumen:** Karten löschen, erledigte mit einem Klick oder
  alle auf einmal (auch nur ältere). Archiv einblendbar.
- **↪ Hinweis mitgeben:** Eine Nachricht in die laufende Antwort geben, ohne
  Hermes zu unterbrechen.
- **🔍 Suche in allen Nachrichten,** Sessions anheften, Unterhaltung als
  Markdown speichern, Bildschirmfotos einfügen.
- **📱 Handy:** Der Chat nutzt die ganze Breite, und neben „Stopp“ gibt es
  einen eigenen Senden-Knopf.
- **🧠 Kontext-Anzeige** neben dem Modell.

## 1.5.3

- **🩹 Chat bleibt nicht mehr auf „arbeitet“ stehen,** wenn Hermes längst
  fertig ist, auch nicht nach einem Neustart oder Update des Add-ons.
  Hängende Antworten aus 1.5.2 lösen sich mit dem Update.
- **⏹ „Stopp“ gibt den Chat immer frei,** spätestens nach etwa 20 Sekunden.

## 1.5.2

- **👁 Wiki-Vorschau:** Beim Bearbeiten und Anlegen zeigt „Vorschau“ neben dem
  Text, wie die fertige Seite aussieht.
- **📋 Wiki kopieren:** Ein Klick kopiert den ganzen Beitrag, formatiert oder
  als Markdown, je nach Zielprogramm.
- **📊 Ø tok/s je Modell** unter Verbrauch (Näherungswert), Tabelle in voller
  Breite.
- **🗂️ Kanban zeigt den Grund,** wenn Hermes an einer Karte gearbeitet hat, sie
  aber nicht unter „Erledigt“ steht.

## 1.5.1

- **📈 Verlauf für CPU und RAM:** Klick auf den Wert im Dashboard öffnet ein
  Diagramm (1, 6 oder 24 Stunden). Aufgezeichnet wird ab diesem Update.
- **⚙️ Chat aufgeräumt:** Nach der fertigen Antwort stehen alle Tool-Aufrufe
  in einer Zeile. Anklicken klappt sie wieder auf.
- **🏠 Statusbox gekürzt** auf „Hermes arbeitet“. Der Klick führt dorthin, wo
  Hermes arbeitet.

## 1.5.0

- **↔️ Spalten im Chat ziehen:** Session-Liste und Explorer breiter oder
  schmaler ziehen. Doppelklick auf die Linie setzt die Breite zurück.
- **⏳ Warteschlange:** Weiterschreiben, während Hermes arbeitet. Die
  Nachricht wird danach automatisch gesendet.
- **⌨️ ↑/↓ holt frühere Nachrichten zurück**, Entwürfe bleiben pro Session
  erhalten.
- **🛠 Behoben:** Die fertige Antwort konnte fehlen, bis man die nächste
  Nachricht schickte.

## 1.4.9

- **📡 Live-Antworten im Chat:** Text und Tool-Aufrufe erscheinen, während
  Hermes arbeitet. Freigaben und Rückfragen beantwortest du per Knopf.
  Ältere Hermes-Versionen ohne diese Schnittstelle antworten wie bisher.
- **🗂️ Kanban:** Neue Seite für das Aufgaben-Board von Hermes. Ausblenden
  unter Settings → App.
- **🔌 MCP-Server pflegen:** Settings → MCP, mit Vorlage für Home Assistant.
  Tokens werden nur gespeichert, nie angezeigt.

## 1.4.8

- **🔎 Wiki-Liste sortieren:** Klick auf „Erstellt“, „Aktualisiert“, „Tags“
  oder „Name“.
- **⚡ Yolo-Schalter im Chat:** direkt neben den Anhang-Knöpfen.
- **🧠 Dashboard zeigt „Hermes arbeitet“**, wenn eine Chat-Antwort, ein
  Cronjob oder Telegram gerade läuft.
- **🛠 Behoben:** Im Explorer wurden Dateien mit Apostroph im Namen ohne
  Rückfrage gelöscht. Die Speichern-Leiste ist nur noch eine Zeile hoch.

## 1.4.7

- **🧠 Denkstufe im Chat:** Klick auf den Modell-Chip, dann Aus, Niedrig,
  Mittel, Hoch oder Extra hoch wählen.
- **📰 News und Briefing nutzen deine Feeds** aus dem Portal, auch per
  Cronjob. Bitte beide Skripte unter Settings → App → Agent-Skripte
  aktualisieren. Telegram fürs Briefing dort bei Bedarf einschalten.
- **🎤 Mikrofon:** Klare Meldung, woran es liegt (Browser erlauben es nur
  über HTTPS oder localhost). Ohne Live-Text wandelt Hermes die Aufnahme um.
- **📊 Verbrauch:** Neue Box „Cache-Effizienz“ und ein Token-Verlauf, der
  den Verbrauch je Stunde zeigt.

## 1.4.6

- **📱 Chat auf dem Handy:** Das Eingabefeld ist wieder komplett zu
  sehen, mit Modell, Mikrofon und Anhang. Dazu ein kompakter
  Seitenkopf mit wischbarer Navigation, und die Seitenleisten legen sich
  über den Chat.

## 1.4.5

- **💬 Chat-Antworten gehen nicht mehr verloren:** „Job nicht mehr
  bekannt (Portal neu gestartet?)“ ist behoben. Das Add-on läuft jetzt
  mit einem Prozess, und der Chat holt Antworten notfalls direkt aus
  der Hermes-Datenbank.

## 1.4.4

- **📱 Telegram-Sessions** erscheinen wieder in der normalen Chat-Liste,
  auch nach `/new` oder dem automatischen Reset. Neu: Filter „Direkt /
  Telegram“ und laufende Sessions oben unter „Aktiv“.
- **🧠 OpenRouter und weitere eingerichtete Provider** stehen in der
  Modellauswahl.
- **📂 Explorer zeigt Ordnergrößen** und die Gesamtbelegung des
  Austausch-Ordners samt freiem Speicher.
- **☕ Briefing** ragt bei ausgeklapptem Seitenmenü nicht mehr über den
  Rand.
- **🎨 Einheitliche Überschriften** auf allen Hauptseiten außer Explorer
  und Chat.

## 1.4.3

- **🧠 Modellauswahl im Chat** funktioniert jetzt auch mit älteren
  Hermes-Versionen (Fehler „cannot import name 'list_picker_providers'“).
- Unbekannte Startoptionen älterer Hermes-Versionen werden weggelassen,
  statt die Nachricht abzubrechen.

## 1.4.2

- **🧠 Chat zeigt das aktive Modell** und wechselt es wie `/model` in
  Telegram (nur für die Session oder als Standard).
- **⌨️ Slash-Befehle im Chat**: `/new`, `/title`, `/model`,
  `/reasoning`, `/status`, `/usage`, `/retry`, `/stop`, `/restart`,
  `/yolo`, `/version`, `/help`, mit Vorschlägen beim Tippen.
- **↑↓ Sprung-Buttons im Chat** funktionieren wieder, Sessions öffnen
  beim neuesten Beitrag.
- **📅 Usage mit Verlauf über 7/30/90 Tage**, die Werte für 7 und 30
  Tage stimmen jetzt.
- **⚡ Activity-Log** springt beim Hochscrollen nicht mehr ans Ende.

## 1.4.1

- **💬 Chat zeigt die Hermes-Sessions** in der Seitenleiste (wie die
  Hermes-Desktop-App): fortsetzen, umbenennen, löschen, suchen.
- **⏹ Echter Stopp-Button**, Tool-Aufrufe und Gedankengang als
  aufklappbare Blöcke, Markdown-Antworten mit anklickbaren Dateipfaden.
- **📝 Dateien im Chat bearbeiten**: Dateibaum mit Anlegen, Upload,
  Umbenennen, Löschen; Editor mit Strg/Cmd+S und Konflikterkennung.
- **🗂️ Explorer importiert ganze Ordner und ZIP-/TAR-Archive**,
  Ordner lassen sich als ZIP herunterladen.
- **🧹 Ungenutzter Portal-Scheduler entfernt** — geplante Aufgaben
  laufen wie bisher über Hermes-Cronjobs.
- **🐛 Fehler behoben**: SSH-Blockade während eines Chats,
  Zeitplan-Berechnung, Nutzungsstatistik, Quick-Prompts mit Backslash,
  Wiki-Frontmatter.

## 1.4.0

- **📦 Add-on lädt jetzt pre-built von GHCR** statt lokal zu bauen:
  - Du siehst beim Update einen echten Fortschritt in % (statt nur
    „Lädt…").
  - Jeder Install/Update zählt im GHCR-Package-Counter.
  - Schneller, weil dein HA-Host nicht mehr selbst bauen muss
    (besonders wichtig auf RaspberryPi).
- **🎨 Chat-Scroll-Buttons** sitzen jetzt dichter am Rand und sind
  optisch besser sichtbar (blauer Border + Hintergrund).

## 1.3.9

- **🔽 Scroll-Buttons jetzt wirklich schwebend** (`position: fixed`)
  und bleiben immer im Viewport — egal wie weit man scrollt.
- **↑↓ Klick funktioniert** — vorher No-Op bei Page-Scroll-Layouts;
  jetzt wird sowohl der Messages-Container als auch das window
  gescrollt.

## 1.3.8

- **🔽 Scroll-Buttons (↑/↓) wirklich sichtbar** — Logik vereinfacht:
  Buttons sind immer da sobald eine Session aktiv ist (vorherige
  „nur wenn scrollable"-Regel war zu restriktiv und versteckte sie
  bei langsamem Layout). Endpunkt-Buttons werden gedimmt statt
  ausgeblendet.
- **📝 Monaco-Editor mit Word-Wrap** — lange Markdown-/Code-Zeilen
  brechen jetzt um statt rechts abgeschnitten zu werden.

## 1.3.7

- **🐛 Hotfix für 3 verbleibende Bugs aus v1.3.6:**
  - Scroll-Buttons (↑/↓) jetzt wirklich sichtbar — CSS war komplett gefehlt
  - Erste Session scrollt jetzt zum letzten Beitrag (5-stufiger Retry für Race mit Bild-/Code-Ladens)
  - Logo-404 unter HA-Add-on (3× hardcoded `/static/portal/logo.png` → jetzt via `url_for` mit Ingress-Prefix)

## 1.3.6

- **🐛 Hotfix für 3 Chat-Bugs aus v1.3.5:**
  - Bild- & PDF-Vorschau war leer (fehlende JS-Definitionen — `ReferenceError` schluckte das Rendering)
  - Scroll-Buttons (↑/↓) waren unsichtbar (`.chat-area` ohne `position: relative`)
  - Erste Session scrollte nicht zur neuesten Nachricht (Race mit Layout-Painting beim Auto-Select)

## 1.3.5

- **🖼 Bild- & PDF-Vorschau im Chat** — Klick auf Bild/PDF im Datei-Tree
  zeigt eine echte Vorschau statt leerem Editor (Endpoint
  `/api/chat/shared/raw`). Code/Text öffnen weiter im Monaco-Editor.
- **↑↓ Scroll-Komfort** — Auto-Scroll zur neuesten Nachricht beim
  Öffnen + schwebende „ganz oben / ganz unten"-Buttons.
- **✎ Session umbenennen** — Stift-Button in der Session-Liste.
- **📖 README** zu Slash-Commands klargestellt (werden nativ an den
  Agent gesendet, nicht vom Portal interpretiert).

## 1.3.4

- **📅 Zeitraum-Verbrauch in 2×2** — Woche oben, Monat unten,
  Tokens/Calls je in einer Zeile.
- **🗂 Extra-Wiki-Categories Label gekürzt** — passt jetzt einzeilig
  in die Identity-Zeile.
- **📋 Release-Notes auf Englisch** mit Direkt-Links zu beiden
  Changelogs.

## 1.3.3

- **📊 Usage-Tab Header verdichtet** — drei Karten-Zeilen werden zu einem
  3-Spalten-Grid auf großen Screens; kleinere Karten, dichteres Layout.
- **👤 Identity-Box** neu strukturiert: Personen-Namen (Zeile 1) und
  Kategorie-Labels inkl. `wiki_extra_dirs` (Zeile 2) klar getrennt.
- **🗂 Neue-Seiten-Dropdown** zeigt Extra-Kategorien jetzt zuverlässig
  in allen Render-Pfaden (auch bei Validierungsfehlern).

## 1.3.2

- **📊 Usage-Chart wirklich gefixt** — v1.3.1-Fix hatte das falsche
  Feld benutzt (`d.hourly` statt `d.tokens.hourly`). Bars sind jetzt
  da, Tooltip zeigt Tokens + Model-Calls + HTTP-Requests.
- **📅 Wochen- + Monatsverbrauch** als Karten im Usage-Tab.
- **🗂 Wiki-Multi-Kategorien**: zusätzliche Subordner unter wiki/
  konfigurierbar (Settings → 🛰️ App). 2-Box-Layout bleibt intakt —
  Extras werden zur Konzepte-Box gefaltet und als Chip-Liste mit
  Counts darunter angezeigt.

## 1.3.1

- **📁 References-Save-Fix** — „Datei nicht gefunden" trotz geöffneter
  Datei. Frontend nutzt jetzt den korrekten URL-Key statt nur des
  Dateinamens und encoded Pfad-Segmente einzeln.
- **📊 Usage-Tab Balkendiagramm wie Dashboard** — zeigt Tokens pro
  Stunde (Tooltip nennt zusätzlich Requests), aktuelle Stunde
  hervorgehoben.

## 1.3.0

- **🛠 Mitgelieferte Agent-Skripte** — `blog_generator.py` und
  `daily_briefing.py` werden im Portal mitgeliefert und können per
  One-Click aus Settings → 🛰️ App auf den Hermes-Agent installiert
  werden. Default-Skripte lesen die Portal-Settings über ENV-Variablen
  (RSS-Feeds, Wetter-Koordinaten, Pfade) — Änderungen im Portal
  wirken also automatisch beim nächsten Cronjob-Lauf.
- **🔌 RSS-Feeds aus Settings landen jetzt im News-Generator** via
  ENV-Variable `NEWS_RSS_FEEDS` (vorher nur im Briefing-Script).
- **⏱ Chat-Timeout** konfigurierbar (Default 300 s statt 120 s).
  Klarerer Fehlertext beim Timeout, inkl. Link ins Settings.

## 1.2.2

- **🔗 News-Detail-Links funktionieren wieder** — der Hermes-Agent-Blog-
  Generator legt die Einzel-Tagesberichte unter `BLOG_DIR/posts/` ab.
  Portal sucht jetzt dort + macht einen automatischen Fallback wenn
  eine Datei nicht direkt unter `blog/` liegt.
- **📄 Pagination** auf der News-Übersicht — 9 Beiträge pro Seite mit
  Seitenzahlen, Prev/Next/First/Last-Buttons.
- **⚙️ Neues Settings-Feld** „Blog-Posts-Subordner" im App-Tab
  (Default `posts`, leer für flache Struktur).

## 1.2.1

- **🖼 News-Karten mit Hero-Bildern** — Backend zieht jetzt alle gängigen
  Bild-Felder aus `posts.json` (image/cover/thumb/hero/og_image), löst
  relative Pfade zu `/blog/…` auf und liefert Kategorien + Tags als
  Listen. Karten haben 16:9-Hero, Titel, Summary, Datum + Pills.
- **🔗 Klick auf Karte führt zur Detailseite** — vorher öffnete sich die
  News-Übersicht selbst im neuen Tab. Jetzt: ganze Karte ist Link auf
  die vom Hermes-Agent erzeugte Einzel-Beitrags-HTML
  (`/blog/<slug>.html`), gleiche Tab.

## 1.2.0

- **📰 News-Seite komplett Portal-nativ** (`/news/`) — Karten-Grid aus
  `posts.json`, Cron-Hinweis mit Copy-Paste-Prompt für `blog_generator.py`
  (3× täglich), Liste der konfigurierten RSS-Feeds + Direkt-Link zum
  App-Tab.
- **🔍 Update-Diagnose** im Support-Tab zeigt die rohe API-Antwort,
  hilft bei Verbindungsproblemen.
- **🌐 Hermes-Status-Pill-Bug** gefixt — keine rohen `hermes.status.online`-
  Keys mehr im UI.
- **💬 Chat-Welcome komplett übersetzt** in en/de/es/fr (Intro + 4 Quick-
  Action-Boxen).
- **⏰ Cronjob-Edit zeigt vollen Prompt** (war auf 120 Zeichen gekürzt
  geladen worden).
- **🍎 Mac-Desktop ohne Trace-Logs** — Marker/Trace nur noch mit
  `HP_DEBUG=1` aktivierbar.
- **2–4h-Frequenz-Empfehlung** im Aufgaben-Cron-Hinweis.

## 1.1.9

- **✅ Aufgaben-Seite komplett Portal-nativ** — eigene `/aufgaben/`-Route,
  Add-Form ganz oben mit Bearbeiter-Auswahl + Auto-Sync, Checkbox
  verschiebt zwischen Offen/Erledigt, Löschen pro Zeile, Copy-Paste-
  Vorlage für den Hermes-Cronjob. Hermes-Agent muss keine `aufgaben.html`
  mehr generieren.
- **🌐 Hermes-Status-Pill** (Online/Idle/Offline/Kein Signal) übersetzt.
- **🍎 Mac-Update-Banner-Fix** — `certifi` bündelt jetzt die SSL-CAs,
  damit der HTTPS-Call an api.github.com im PyInstaller-Build nicht mehr
  still scheitert.
- **⏰ Cronjob-Editor**: Prompt-Textarea auf 14 Zeilen vergrößert, Modal
  auf 760 px verbreitert — komplexe Multi-Zeilen-Prompts sind jetzt
  vollständig sichtbar und editierbar.
- **🔘 Wiki-„New entry"-Button** verliert die volle Box-Breite.

## 1.1.8

- **🚀 Update-Banner** auf allen Pages — meldet automatisch, wenn auf GitHub
  eine neuere Version verfügbar ist (HA-User updaten weiterhin über den
  Supervisor; der Banner ist primär für Desktop-/Docker-Installationen,
  zeigt aber auch hier den Hinweis korrekt).
- **🔐 Private-Key anzeigen für Migration** — neuer „Reveal"-Button im
  SSH-Wizard (Settings → 🛰️ App), zum Übernehmen des Portal-Keys auf
  weitere Installationen ohne `authorized_keys` anzufassen.
- **📋 Aufgaben-Page funktioniert direkt** — Default-`aufgaben.md` wird
  beim ersten Aufruf automatisch angelegt; eine native Tasks-Page mit
  „➕ Aufgabe hinzufügen"-Form steht als Fallback bereit, wenn der
  Hermes-Agent noch kein `aufgaben.html` generiert hat.
- **⬅️ Sidebar via Klick-Button öffnen** statt Hover am linken Rand —
  vermeidet Konflikte mit der Home-Assistant-Sidebar im HA-Frontend.
- **💬 Chat-Eingabefeld leert sich nach Send** (vorher blieb der Text drin).
- **🌐 Dashboard- und Sidebar-Empty-States** komplett in en/de/es/fr.
- **🚮 Slash-Command-Dropdown im Chat entfernt** (war nicht funktional).

## 1.1.7

- **📥 SSH-Key importieren statt generieren** — bestehenden Private-Key
  in Settings → 🛰️ App per Copy&Paste einfügen, Portal leitet den
  Public-Key automatisch ab. Praktisch beim Umzug oder Multi-Device-Setup
  — `authorized_keys` auf dem Agent muss nicht angefasst werden.
- **💾 Settings-Save-Bar komplett übersetzt** (vorher partiell deutsch
  hartkodiert).
- **README konsolidiert**: ausführliche Troubleshooting- und
  First-Time-Configuration-Sektionen mit Tabelle für alle App-Settings,
  inkl. macOS-PKG-Quarantäne-Hinweis und HA-Container-Subnetz-Tipp.

## 1.1.6

- **🔎 Find-IP versteht Container** — erkennt HA-Add-on-Subnetz
  (172.x.x.x) und bietet manuelles LAN-Subnetz-Eingabefeld an, weil
  das Portal aus dem Container das User-LAN sonst nicht sieht.
- **📁 Wiki Import/Export-Layout**: Import + Dropdown in einer Zeile,
  Export-Button separat darunter. Dropdown läuft nicht mehr über den
  Box-Rand.

## 1.1.5

- **Slash-Commands gehen wieder nativ an den Agent** — Portal-seitige
  Interceptoren raus, `/usage`/`/new`/`/reset` etc. werden 1:1 zum Agent
  gesendet wie jede andere Chat-Nachricht.
- **🔎 LAN-Discovery für SSH-Host** — neuer „Find IP"-Button in
  Settings → 🛰️ App scant das lokale Netzwerk nach SSH-fähigen Hosts
  und übernimmt die IP per Klick.
- **Wiki Import/Export** auf Desktop in einer Zeile (vorher zwei).
- **Support-Tab vollständig übersetzt** in 4 Sprachen + neuer
  Version-Info-Block mit Update-Hinweis.

## 1.1.4

- **Slash-Commands intelligent gemacht**: `/usage`, `/new`, `/reset`,
  `/stop`, `/help`, `/quit` werden vom Portal direkt behandelt
  (kein LLM-Halluzinieren mehr). Andere Befehle gehen weiter an den Agent.
- **SSH-Wizard komplett übersetzt**: alle Buttons + aufklappbare
  Hilfe-Texte in 4 Sprachen.

## 1.1.3

- **Slash-Commands-Dropdown im Chat** — Hermes-CLI-Befehle (`/new`,
  `/reset`, `/stop`, `/model`, …) als Schnellauswahl rechts neben
  dem Ordner-Picker. Klick sendet den Befehl direkt im Chat.
- **🎤 Mikrofon-Button** mit klar erkennbarem SVG-Icon.
- **🤖 Agent-Avatar** zeigt Roboter-Kopf statt Herz.
- **i18n weiter**: Personality-Tab + Skills-Tab.
- **Bug-Fix Desktop-Bundles**: i18n-Strings (z.B. „Hermes" statt
  „Dashboard.Hermes") werden in PyInstaller-Builds wieder korrekt
  geladen — `i18n/` war nicht im Bundle.

## 1.1.2

- **Mobile-Padding**: Cards/Boxen kleben auf dem Handy nicht mehr am
  Display-Rand (5 px Seitenrand bei `<768px` Viewport).
- **Settings → App-Tab**: Connection-Sektion und Identity-Sektion
  vollständig auf i18n umgestellt.

## 1.1.1

- **Briefing-Seite** rendert jetzt direkt das Agent-HTML (wie News/
  Aufgaben), kein iframe-Border, kein doppelter Wrapper-Header.
- **Floating Action Buttons** auf der Briefing-Seite: ▶ Erzeugen / 🔄 Reload.
- **Chat-Editor-Hintergrund**: jetzt #1a1d24 (matched File-Tree-Spalte).
- **i18n auf 276 Keys × 4 Sprachen**: Explorer, Cronjob-Modal,
  Personality/Skills/References/Usage/Support-Tabs.
- **Briefing-Konfiguration** (GitHub, Wetter, BVG) wieder zugänglich
  in Settings → 🛰️ App.

## 1.1.0

- **Briefing-iframe**: doppelter Header (vom Agent-HTML) wird
  rausgestrippt, Briefing-Überschrift sitzt direkt am Top.
- **Chat-Editor**: vollständiges Monaco-Theme (Dark/Light) passend
  zum Portal-Look — Hintergrund, Gutter, Cursor, Selection.
- **Activity-Seite** übersetzt.
- **Mehr Detail-Strings** in 4 Sprachen.

## 1.0.10

- **Briefing-Seite** sieht im Portal-Style aus (Portal-CSS injiziert,
  hardcoded /blog/... URLs umgeschrieben, iframe-Höhe vergrößert).
- **Chat-Editor** lädt Monaco wieder unter Ingress (loader.js per
  url_for statt JS-Patcher).
- **Sprachwechsel** reloadet die Seite automatisch — keine wilde
  Sprach-Vermischung mehr.
- **🕐 Zeitzonen-Anzeige** der Cronjobs in deiner Browser-TZ (z.B.
  UTC+2 statt rohem UTC). TZ-Hinweis in Settings → Cronjobs sichtbar.
- **Mehr Übersetzungen**: Chat, Briefing-Config, Wiki-Index.

## 1.0.9

- **i18n vollständig** für Dashboard, Settings (alle Sektionen + Hilfe-
  Texte), Blog-Missing-Page. ~600 Übersetzungen in en/de/es/fr.
- Tageszeit-abhängige Greetings („Buenos días" / „Good morning" / …).
- Detail-Templates (Wiki-Index, Chat, Briefing-Settings, Activity,
  Explorer) folgen in den nächsten Patches.

## 1.0.8

- **Briefing-Seite** zeigt wieder den Inhalt (iframe-Ingress-Fix).
- **Chat-Editor** lädt Monaco korrekt unter Ingress (Pfad-Prefix-Fix).
- **🌐 Mehrsprachiges UI** — Sprache wählbar in Settings → 🛰️ App:
  Englisch (Default), Deutsch, Spanisch, Französisch. Inhalte vom
  Agenten (News, Briefing) werden nicht übersetzt.
- **Hilfe-Box** in Settings → App erklärt die empfohlene
  Ordner-Struktur (`/wiki/scripts`, `/wiki/blog`) und das RSS-Feed-
  Verhalten (Portal vs. News-Generator).

## 1.0.7

- Keine HA-spezifischen Änderungen — Release ist primär ein macOS-
  Native-Window-Sprung (kein Browser/Terminal mehr beim Desktop-DMG).
  HA-Container nutzt weiterhin gunicorn ohne pywebview.

## 1.0.6

- **Wiki-Beiträge öffnen** jetzt korrekt (404 in HA behoben — globaler
  Ingress-Prefix-Patcher für `<a>`/`<img>`/`<link>`/`<script>` + dynamische
  DOM-Mutations via MutationObserver).
- **Pfade in Settings → 🛰️ App resetten nicht mehr** — HA-Add-on-Options
  überschreiben jetzt nur noch beim allerersten Container-Start die
  Defaults, UI-Edits sind danach sticky.
- **Aufgaben / News / Briefing** bekommen jetzt unser Portal-Stylesheet
  eingebunden — Cards, Buttons, Farben sehen aus wie der Rest.
- **App-Tab-Logo** wird wieder angezeigt (war derselbe Ingress-Bug).

## 1.0.5

- **Aufgaben / News / Briefing zeigen Layout + Header korrekt** im HA-
  Sidebar-Panel — vom Hermes-Agent generierte HTML-Files werden jetzt
  beim Ausliefern um den Ingress-Prefix ergänzt (CSS, JS, Logo, Links).
- **Settings → 🛰️ App → „📑 Menü-Punkte sichtbar"**: Buttons kürzer
  beschriftet („📰 News anzeigen"), alle 4 passen jetzt nebeneinander.

## 1.0.4

- **SSH-Verbindung robuster** — Banner-Timeout 15→30 s, neuer Single-
  Retry bei `Error reading SSH protocol banner` (typisch für HA-Add-on
  Container-Netzwerke beim ersten Verbinden).

## 1.0.3

- Keine HA-spezifischen Änderungen — Release ist primär ein
  macOS-Desktop-Launch-Fix.

## 1.0.2

- Keine HA-spezifischen Änderungen — Release ist primär ein mac-Sign-Fix.
- **Hinweis zum Panel-Icon:** falls `mdi:robot-happy` nach diesem Update
  immer noch nicht erscheint, einmal Add-on deinstallieren + neu
  installieren (HA-Supervisor cached die Panel-Registration vom
  Install-Zeitpunkt; Add-on-Daten in `/data/` bleiben erhalten).

## 1.0.1

- **Logo im Header** wird wieder angezeigt (Ingress-Prefix-Fix in
  `site-header.js`).
- **Panel-Icon** in der HA-Sidebar von `satellite-uplink` auf
  `robot-happy` (`mdi:robot-happy`).
- **News/Aufgaben/Briefing 404** zeigt jetzt eine erklärende Seite —
  diese Inhalte werden vom Hermes-Agent erzeugt, nicht vom Portal.
- **Update-Check** (Sidebar-Footer) ist hier irrelevant — HA-Supervisor
  zeigt Updates eh selbst an.

## 1.0.0

- **HA-Ingress-Layout-Bug behoben** — Asset-URLs (CSS/JS/Logo) und
  API-Calls werden jetzt automatisch um den Ingress-Prefix ergänzt.
  Header und Styling laden wieder korrekt im HA-Sidebar-Panel.

## 0.9.0

- Container startet wieder: `tini` liegt auf Alpine unter `/sbin/tini`
  (nicht `/usr/bin/tini` wie auf Debian).
- macOS-Sign-Loop 10× schneller (Release-Workflow).

## 0.8.0

- `build.yaml` minimiert: nur noch `build_from:`.
- OCI-Labels via `LABEL`-Direktiven im Dockerfile.

## 0.7.0

- Add-on self-contained: Dockerfile zieht Portal-Sourcen per
  `git clone --branch v${BUILD_VERSION}` aus GitHub. Kein
  `prepare.sh`-Lauf vor dem Build mehr nötig.
- Add-on-Logo + -Icon im Repo-Root des Add-ons.
