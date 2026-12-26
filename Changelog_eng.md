# Changelog

All notable changes to this project are documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) ·
Versioning scheme: [SemVer](https://semver.org/).

> 🇩🇪 **Deutsche Version** → [CHANGELOG.md](CHANGELOG.md)

---

## [Unreleased]

### Added
- _(nothing yet)_

---

## [1.5.6] — 2026-12-26

🎤 **Voice input without a second click, context and tok/s in the usage list.**

### Added
- **Chat / usage:** the list (click the percentage, `/usage` or `/status`) now shows the context
  in use as a percentage and in tokens, plus the speed of the last reply and the average of
  the latest calls in tok/s. Older Hermes versions do not log the wait for the first token;
  the value is marked with "≈" there.
- **Chat / microphone:** pressing Send while recording stops it and sends the recognised text.

### Fixed
- **Chat / microphone:** Chrome sometimes ends its live text after one second without an error.
  The recording then kept running and text only appeared after a second click. It now stops by
  itself once you have been silent for about 2.5 seconds, and Hermes transcribes it. The
  status line counts the seconds.
- **Chat / microphone:** if live text breaks off mid-sentence, the rest is no longer lost.
- **Chat / microphone:** Hermes receives the Portal language as a hint so that short sentences are
  not assigned to the wrong language. A language configured in Hermes takes precedence.

---

## [1.5.5] — 2026-12-25

🎤 **Voice input and the model list work again with Hermes 1.0 and later.**

### Fixed
- **Chat / microphone:** recordings were not turned into text ("No module named
  'tools.transcription_tools'") when the browser itself delivers no live text. Newer Hermes
  versions moved their Python environment, so the Portal used the system Python. It now
  finds the environment Hermes itself uses.
- **Chat / model list:** for the same reason models were missing and the list only came from
  `config.yaml`. MCP and live replies through the local gateway now look there too.
- **After a Hermes update** the Portal looks for the right Python again, without a restart.

### Changed
- **Speech recognition errors** name the actual cause and the Python in use. If the first
  transcription takes too long, the message says that the model may still be downloading.

---

## [1.5.4] — 2026-12-25

🧹 **Kanban: delete cards and clean up "Done". Chat: notes into the running reply, search across all messages, context gauge and full width on phones.**

### Added
- **Kanban / delete:** cards can be deleted for good, in the detail view and directly with ✕
  on finished cards. Files created by Hermes are kept.
- **Kanban / clean up:** 🧹 above "Done" deletes all finished cards or only those older than
  7 or 30 days. The column shows the 10 newest, the rest expands.
- **Kanban / archive:** "Show archive" displays archived cards.
- **Chat / steer:** a waiting message can go into the running reply as a note without
  stopping it. Hermes reads it after the next tool. If there is none, the message is sent
  normally afterwards. Needs live answers.
- **Chat / search:** search now also finds text inside conversations and jumps to it.
  Ctrl/⌘ F searches the open conversation, Ctrl/⌘ K all sessions.
- **Chat / context:** a ring next to the model shows how full the context is.
- **Chat / pin:** important sessions stay at the top of the list.
- **Chat / messages:** copy, edit and resend, ask for the last reply again.
- **Chat / paste:** screenshots and files from the clipboard become attachments.
- **Chat / export:** save a conversation as Markdown, in the ⋯ menu.
- **Chat / overview:** "New reply" on unread sessions, ✅ in the tab title when Hermes
  finishes in the background, "Load older messages" for long conversations.

### Changed
- **Chat / phone:** the chat uses the full width. Sessions and files open with ☰ and 📂 and
  close when you tap beside them.
- **Chat / rendering:** coloured code blocks, readable code in the light theme, images from
  the working folder shown in the reply, titles without Markdown characters.
- **Kanban:** description, result and comments are shown formatted.
- **macOS / installation:** a DMG again instead of a PKG: open it and drag the app to
  "Applications". Settings from a PKG installation are kept.

### Fixed
- **Chat / sending while Hermes is working:** there was only the red button, and it stopped the
  reply. A send button now appears next to it as soon as something is typed.
- **Chat / lists:** in some replies the numbering restarted at 1 for every item. Nested lists,
  indented code blocks, tables without outer pipes and links with parentheses render correctly.
- **Desktop app:** downloads were blocked (explorer, file tree, wiki export).
- **Kanban:** an action during the automatic refresh was not shown.
- **Languages:** about 45 chat texts were German only.
- **Briefing, News, Explorer:** some buttons had no styling; on phones, headings stuck to the
  menu.

### Removed
- Dead code: 135 unused texts per language, the unreachable "New memory" dialog, 59 unused
  CSS rules.

---

## [1.5.3] — 2026-12-23

🩹 **Chat: "is working" no longer stays on after Hermes has finished, and "Stop" always ends it.**

### Fixed
- **Chat / after a portal restart:** if the portal was restarted or updated while Hermes was
  working, the reply could stay on "is working" forever, and "Stop" did not help. Inside a
  container the portal often gets the same process number after a restart, so the old job was
  taken for alive. A regular sign of life now decides. Replies stuck in v1.5.2 clear
  themselves with the update.
- **Chat / missed completion:** when nothing arrives from Hermes for a minute, the portal
  asks. If Hermes says twice that it is no longer working, or the finished reply is in the
  database, the display ends. Long thinking is not cut off.
- **Chat / Stop:** the chat is free again after about 20 seconds at the latest, even if the
  connection to Hermes hangs. "stopping …" stays visible until then; previously the timer
  came back after one second.
- **Chat:** an unexpected error in the portal now ends the reply with a message instead of
  leaving it open.
- **SSH:** dropped connections are now noticed even while the portal is only waiting.

---

## [1.5.2] — 2026-12-23

👁 **Wiki: preview and copy. Usage: Ø tok/s. Kanban: the reason when a card does not end up in "Done".**

### Added
- **Wiki / Preview:** the "Preview" button in the toolbar shows the finished page next to the
  text while you edit or create an entry. It updates as you type; on narrow screens it sits
  below the text.
- **Wiki / Copy:** one click copies the whole entry including its title. Word, mail and
  similar programs receive it formatted, text editors as Markdown. Works without HTTPS too.
- **Usage / Ø tok/s:** new column in "Usage by model", for the day and for the range. It is an
  approximation (≈): response tokens divided by call duration from `agent.log`, including the
  wait for the first token. Older days that only exist as session totals have no timings and
  show "—".
- **Kanban / Reason on the card:** if Hermes worked on a card but did not report it as done,
  put it on hold or aborted, the card now says so, with details in the detail view. Until now
  such a card sat in "Ready" or "Blocked" without explanation, even if the task was completed.

### Changed
- **Usage / Table:** "Usage by model" uses the full width.

### Fixed
- **Kanban:** a card that changed at the very moment of loading showed up to a minute late.
  Cards with a status the Portal does not know yet were missing entirely; they now get their
  own column.
- **Kanban / Mark as done:** newer Hermes versions refused this without a note. The Portal now
  enters "Im Portal als erledigt markiert" (marked as done in the Portal) as the result.
- **Wiki / Edit:** sequences such as `&lt;` were converted when the editor opened and saved in
  that altered form. `</textarea>` in the text cut off the rest.

---

## [1.5.1] — 2026-12-22

📈 **Dashboard: CPU and RAM history. Chat: work steps in a single line.**

### Added
- **Dashboard / CPU and RAM:** click the value to open a chart of the last hour, 6 hours or
  24 hours, with average and peak. The Portal takes one reading per minute for this, even
  when nobody has the dashboard open. Recording begins with the first start of this version
  and survives restarts, except for the last 10 minutes at most. It needs Hermes on Linux;
  `HP_SYSTEM_HISTORY=0` turns it off.

### Changed
- **Chat / tool calls:** once the answer is finished, all tool calls and reasoning sit in one
  line above it, with count and duration. Click the line to see the steps, click a step to
  see its input and result. Anything Hermes wrote in between stays visible. Modelled on the
  Hermes desktop app.
- **Dashboard / status:** the box at the top right only says "Hermes working". What it is
  working on, and for how long, is in the tooltip. The click now always leads somewhere: to
  the chat session, the cronjobs or the live log.
- **README / briefing:** explains when a cronjob needs a start script in
  `~/.hermes/scripts/` and how to write it without credentials.

---

## [1.5.0] — 2026-12-22

↔️ **Chat: resizable columns, message queue, answers no longer go missing.**

### Added
- **Chat / columns:** drag the dividing line of the session list and the explorer to make
  them wider or narrower. The width is remembered, a double-click on the line restores
  the default. With the line focused, ← and → work too.
- **Chat / queue:** Enter now also works while Hermes is working. The message waits above
  the input field and is sent as soon as Hermes is done. Until then you can edit or
  remove it. After "Stop", an error or a switch to another session it stays paused until
  you send it yourself.
- **Chat / earlier messages:** ↑ and ↓ in the empty input field bring back your recent
  messages of this session.
- **Chat / drafts:** unfinished text stays with its session, even after switching or
  reloading the page.

Queue, earlier messages and drafts are modelled on the Hermes desktop app.

### Changed
- **Chat:** if the open session continues elsewhere (Telegram, terminal), the Portal
  reloads the history on its own, after 30 seconds at the latest.

### Fixed
- **Chat:** the finished answer could be missing and only show up above your next message
  once you had sent one. A late, older request overwrote the new history, and the Portal
  did not check again after an answer had ended.
- **Chat:** if sending failed, the text was lost. It is now back in the input field.
- **Chat:** the arrow of the wiki sidebar covered text in the session list.

---

## [1.4.9] — 2026-12-22

📡 **Live answers in the chat, Kanban page, manage MCP servers in the Portal, automated tests.**

The idea for these four items came from the fork by
[BWC4WIFE](https://github.com/BWC4WIFE/Hermes-Portal). Thank you! The code is newly
written and tailored to the current state.

### Added
- **Chat / live answers:** text, reasoning and tool calls appear while Hermes is
  working. If Hermes wants to run a command or needs to know something, the question
  appears in the chat with buttons. Such commands used to be refused. Works locally
  and over SSH without an additional port. The Portal detects what the Hermes version
  supports and otherwise uses the previous route.
- **Settings / App:** "Show answers live" to turn it off, plus "Check", which names the
  route in use.
- **Kanban:** new page for the Hermes task board. Create cards and boards; assign,
  comment, block, resume, complete and archive cards; view result, runs and log. Can be
  hidden from the menu.
- **Settings / MCP:** add, edit, turn on and off, test and delete the MCP servers of
  Hermes, with a template for Home Assistant. Tokens go into Hermes' `.env` and are never
  shown. Comments in `config.yaml` are kept, the previous version is stored next to it as
  `config.yaml.portal-bak`.
- **Tests:** automated tests for chat, Kanban, MCP, translations and packages
  (`python -m pytest`). They run on GitHub on every push to `main` and also check that the
  add-on contains all modules.
- **API:** `/api/chat/live`, `/api/chat/jobs/<id>/answer`, `/api/kanban…`, `/api/mcp…`.

### Changed
- **Chat:** notes from the Portal (for example "answer aborted") stay where they were
  created instead of always moving to the end.
- **Yolo mode:** the hint in the settings now describes what happens without Yolo.

---

## [1.4.8] — 2026-12-22

🔎 **Sortable wiki list, Yolo switch in the chat, dashboard shows running work.**

### Added
- **Wiki / list view:** clicking "Name", "Created", "Updated" or "Tags" sorts
  the table, a second click reverses the order. The choice is remembered.
- **Chat / Yolo mode:** a switch right next to the attachment buttons. It shows
  whether the mode is on and is the same one as in Settings → App, so it
  applies to all portal chats.
- **Dashboard:** the indicator at the top right says "Hermes is working" with
  the source and, for chat replies, the elapsed time. Clicking it then opens
  the chat. It covers the portal chat, cron jobs and messengers such as
  Telegram, as far as Hermes reports them in `jobs.json` and
  `gateway_state.json`. Terminal and desktop app sessions do not appear there.
  The dot in the page header shows it on every page.
- **API:** `/api/hermes/status` returns only the Hermes status.

### Changed
- **Settings / App:** the "Apply changes" bar is now a single line high.
- **Page header:** the status dot used to load the full dashboard data
  including the wiki on every page. It now uses the small status request and
  pauses while the tab is in the background.

### Fixed
- **Explorer and wiki:** with an apostrophe in the name, the confirmation
  before deleting was skipped. In the explorer the file was deleted at once.
- **Wiki:** pages with an empty `tags:` field or a number as title caused a
  server error. Tags given as text (`tags: a, b`) are now read.
- **Sidebar:** titles under "Recent" are escaped correctly, and the dashboard
  is recognised again under Home Assistant.

### Removed
- Unused code: the old skill editor dialog and unused helper functions in the
  portal, configuration and desktop launcher.

---

## [1.4.7] — 2026-12-22

🧠 **Reasoning level in the chat, news and briefing with your feeds, better voice input.**

### Added
- **Chat / model:** clicking the model chip now opens "Model and reasoning
  level": off, low, medium, high or extra high, for this session only or as
  the default for all. The chip shows the level. Per session needs Hermes
  2026.8.3 or later, the default also works with older versions.
- **Usage:** sixth box "Cache efficiency", the share of input tokens served
  from the cache.
- **Chat / voice input:** if the browser delivers no live text, Hermes
  transcribes the recording when you stop (needs speech-to-text, `stt`, in
  Hermes). A status line shows whether sound is arriving.
- **Settings:** new briefing fields for weather place, crypto, precious
  metals, Home Assistant and Telegram, plus switches for the political filter
  and the translation of news.
- **Agent scripts:** a hint when the installed script differs from the bundled
  version. Overwriting keeps the old file as `.bak-<timestamp>`.
- **Docs:** sections on the microphone (HTTPS or localhost required) and the
  briefing.

### Changed
- **News and briefing:** `blog_generator.py` and `daily_briefing.py` are
  rewritten and run without extra packages or code changes. RSS and Atom are
  supported, and broken feeds are reported instead of stopping the run.
- **Telegram** is off by default for the briefing and is enabled in the
  settings. Runs started from the Portal send nothing.
- **Token history today:** one step per hour with value, tooltip and a note
  whether the hours are counted exactly or estimated.

### Fixed
- **News feeds:** scripts started by a cronjob always used the built-in default
  feeds instead of the ones stored in the Portal. The Portal now puts the
  settings next to the scripts as `portal_config.json`.
- **News feeds:** the default feeds "Heise KI" and "Heise Smart Home" returned
  a web page instead of a feed. The addresses are corrected. Old saved
  addresses work too: if a URL points to a web page, the scripts use the feed
  linked there.
- **Chat / microphone:** the error message now names the actual cause, such as
  an HTTP address, a denied permission or a missing device. Aborted speech
  recognition is no longer swallowed, and the language follows the Portal
  language.
- **Chat:** the project folder was shown twice in the input bar.

---

## [1.4.6] — 2026-12-19

📱 **Chat on phones: the input box is fully visible.**

### Fixed
- **Chat / phone:** part of the input box was cut off at the bottom, so
  model, microphone and attachments could not be reached. The chat
  measured the page header only once on load, but on phones the header
  wraps into several lines afterwards. The chat now refits on every size
  change (including the on-screen keyboard, rotation and the Android
  navigation bar).
- **Chat:** with little height the welcome screen scrolls instead of
  pushing the input out of view.
- The open arrow of the panel sidebar no longer appears on screens that
  do not have the sidebar (below 1280 px).

### Changed
- **Phone layout:** compact page header with logo and theme toggle in one
  line and the navigation below as a swipeable row (active entry
  centred).
- **Chat / phone:** session list and file panel start collapsed and
  overlay the chat when opened. Picking a session closes the list. Input,
  tools and placeholder are more compact, and the folder button is
  hidden on narrow screens.

---

## [1.4.5] — 2026-12-19

💬 **Chat replies are no longer lost.**

### Fixed
- **Chat:** "Job nicht mehr bekannt (Portal neu gestartet?)" appeared
  again and again, and the reply only showed up after asking again.
  Cause: the Docker image and the Home Assistant add-on started the
  portal with two gunicorn processes, and the status request often hit
  the process that did not know the running Hermes call. The portal now
  runs one process with 8 threads. In addition, every chat job writes a
  small status file to `data/chat_jobs/`, so status, stop and "already
  running" also work with several processes.
- **Chat:** if the status is lost anyway (e.g. portal restart), the chat
  keeps following the session in the Hermes database and shows the reply
  as soon as it is there, instead of giving up.
- **Chat:** sending in a session that is still answering now attaches to
  that running reply instead of only showing a warning.

---

## [1.4.4] — 2026-12-19

💬 **Telegram sessions always visible, OpenRouter in the model picker,
folder sizes in the Explorer and consistent page headers.**

### Added
- **Chat / sessions:** filter by origin above the session list ("All",
  "💻 Direct", "📱 Telegram" and other messengers if present). The
  choice is remembered.
- **Chat / sessions:** running sessions are listed first under "Aktiv"
  with a green dot (active within the last 15 minutes and not ended).
- **Explorer:** folders show their size. Below the list the portal shows
  how much the exchange folder (e.g. `/mnt/austausch`) uses in total,
  plus the free space of the disk with a usage bar. Sizes are computed
  in the background after the page loads (`du` on the agent host) and
  can be recalculated with ⟳.

### Changed
- **Consistent page headers:** Dashboard, Wiki, News, Briefing, Tasks,
  Activity and Settings share the same heading (size, colour, `{ … }`
  accent, monospace subtitle). Explorer and Chat stay without a heading.

### Fixed
- **Chat / sessions:** Telegram sessions were missing from the normal
  list once Hermes had created a follow-up session after `/new`,
  `/reset` or the automatic daily/idle reset. The portal treated them as
  subagents. It now uses the same rule as Hermes itself: only real
  subagent and delegation runs are hidden.
- **Chat / `/model`:** providers that are set up in Hermes but were
  missing from the list (e.g. OpenRouter as the default provider in
  `config.yaml`, with an API key in `.env`, or as fallback/delegation)
  now appear with their known models.
- **Briefing:** with the side menu expanded, content slid under the
  sidebar or past the edge. Agent-generated pages are now indented next
  to the menu as a whole, and grids and images may shrink.

---

## [1.4.3] — 2026-12-16

🧠 **Model picker in the chat also works with older Hermes versions.**

### Fixed
- **Chat / `/model`:** with Hermes versions before v0.13 (May 2026),
  opening the model picker failed with "cannot import name
  'list_picker_providers'". The Portal now checks what the installed
  version offers, in order: the Telegram picker list, the list of
  configured providers, or for very old versions the known models per
  provider. As a last step it shows the models from `config.yaml` (current
  model and custom endpoints). A note in the dialog says when the list is
  shorter because of an older version.
- **Chat:** if the installed Hermes version does not know a start option
  (e.g. `--reasoning` or a provider for `--provider`), the option is left
  out and the message is still sent, with a short note in the chat.

---

## [1.4.2] — 2026-12-16

🧠 **Chat shows the active model and understands slash commands, Usage
tab with monthly overview, Activity log no longer jumps.**

### Added
- **🧠 Chat: active model visible and switchable** — the model that will
  write the next reply is shown next to the send button. Clicking it opens
  the model picker with the same list as `/model` in Telegram (grouped by
  provider, with search). Like in Telegram the choice applies to the
  current session only, or is saved to Hermes' `config.yaml` with
  "As default".
- **⌨️ Chat: slash commands** — Hermes does not handle slash commands via
  `hermes chat -q`, so the Portal implements them itself: `/new [title]`,
  `/title`, `/model [name] [--global] [--provider p]`, `/reasoning`,
  `/status`, `/usage`, `/retry`, `/stop`, `/restart` (restart the
  gateway), `/yolo`, `/version` and `/help`. Typing `/` shows suggestions.
  `//text` sends text that starts with "/" to Hermes unchanged.
- **📅 Usage: history over 7, 30 or 90 days** — one bar per day, clicking
  opens that day's details, plus usage by model for the whole period. The
  date picker now goes back 90 days.

### Fixed
- **Activity:** scrolling up in the log jumped back to the end every
  2.5 seconds. The log was rebuilt completely on every poll; now only new
  lines are appended and the view stays put unless you are at the bottom.
- **Chat:** the message list had no fixed height and never scrolled by
  itself, so sessions opened at the first instead of the latest message
  and the jump buttons (↑ start / ↓ end) stayed hidden. The buttons now
  sit in the chat column above the input box.
- **Usage:** "7 days" and "30 days" showed the same values and older days
  were empty. Hermes rotates `agent.log` after a few MB and the Portal
  only read its last 10,000 lines. All rotated log files are now read;
  days the log no longer covers come from the per-session token totals in
  `state.db`.

---

## [1.4.1] — 2026-12-16

💬 **Chat now shows the real Hermes sessions + Explorer imports whole
folders and ZIP archives.**

### Added
- **🗂️ Explorer: folder import** — new "Folder" button plus drag & drop
  of whole folders (including subfolders). Large folders upload in
  batches with a progress display.
- **🗜️ Explorer: ZIP/TAR import** — archives (`.zip`, `.tar`,
  `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`) can be extracted straight
  into a folder of the same name. Paths outside the target, symlinks
  and `__MACOSX` clutter are skipped.
- **⬇ Explorer: download a folder as ZIP.**
- **💬 Chat: Hermes sessions in the sidebar** — like the official Hermes
  desktop app. The list is read directly from `~/.hermes/state.db`
  (read-only), grouped by Today / Yesterday / Last 7 days, with search.
  Compressed sessions show as one conversation. Cron, subagent and tool
  sessions are hidden by default ("All sessions" toggle).
- **💬 Chat: resume, rename, delete sessions** — messages are sent with
  `hermes chat --resume` into the selected session. New sessions appear
  in the list right away. "⌘ Resume" copies the matching terminal
  command.
- **⏹ Chat: real stop button** — actually stops the running Hermes
  process (local and over SSH).
- **⚙️ Chat: tool calls and reasoning** are shown as collapsible blocks.
  Replies render as Markdown (code with copy button, tables, lists).
  File paths in replies are clickable and open in the editor.
- **📝 Chat: edit files** — file tree with new file, new folder, upload
  (folders too), rename/move, delete, download and "insert path into
  chat". The editor saves with Ctrl/Cmd+S, detects conflicts, reloads
  files after each agent reply and previews images, PDFs, audio and
  video.
- **📎 Chat: attachments** are now stored in the exchange folder on the
  VM (`chat-uploads/<date>/`) so Hermes can read them in SSH mode too.
- **⚙️ New "Yolo mode" setting** (`chat_yolo`) — lets Hermes run
  commands in the chat without asking. Default: off.

### Changed
- The old portal-own chats (`data/chat.db`) are no longer used. The file
  is left in place and can be deleted.
- Chat timeout can now be set up to 7200 seconds.
- The chat page title uses the configured agent name.

### Removed
- **Portal-own task scheduler** — the background thread that was meant
  to run tasks from `data/tasks.json` as shell commands had never been
  started since v0.5.0. Scheduled tasks run exclusively as Hermes cron
  jobs (`hermes cron`).

### Fixed
- **SSH mode:** a running chat blocked every other file access of the
  portal until the reply was finished.
- **Schedule calculation:** cron expressions were evaluated incorrectly;
  at 11 pm the calculation could fail.
- **Usage stats:** concurrent requests could corrupt `usage.json`.
  Static files and polling are no longer counted.
- **Quick prompts:** titles with a backslash (e.g. Windows paths)
  caused an error.
- **Wiki:** titles with quotes produced invalid YAML, extra frontmatter
  fields were lost on edit. Empty slugs are rejected.
- Removed duplicate methods, unused imports and dead code.

---

## [1.4.0] — 2026-05-31

📦 **HA add-on: pre-built image pull instead of local build →
layer-by-layer progress % + GHCR download counter.**

### Changed
- **🏗 HA add-on no longer builds locally on the user's host** —
  `hermes_portal/config.yaml` gets an `image:` field
  (`ghcr.io/jayjojayson/hermes-portal/hermes-portal-addon`). HA
  Supervisor pulls the pre-built image directly from GHCR instead of
  building it on the HA host (often a Raspberry Pi). Benefits:
  - **📊 Update progress with %** instead of endless "Loading…" —
    Docker pull shows layer-by-layer progress, and our Dockerfile is
    now intentionally split into many small layers (apk → pip →
    monaco → i18n → templates → static → *.py → run.sh).
  - **📈 GHCR package downloads are counted** — every HA install/
    update counts as a pull in the GHCR stats
    (https://github.com/jayjojayson/Hermes-Portal/pkgs/container/hermes-portal%2Fhermes-portal-addon).
  - **⚡ Faster, offloads the HA host** — no more 5-minute build on a
    Raspberry Pi (the Dockerfile previously did `git clone` + pip
    install + Monaco download locally).
- **🐳 Dockerfile refactor** — no more `git clone` (CI checkout
  provides the files directly via multi-layer `COPY`). Build-friendly
  layer structure:
  1. System packages (`apk add`)
  2. Python deps (`pip install -r requirements.txt`)
  3. Monaco editor (`fetch_monaco.py`)
  4. i18n
  5. templates
  6. static
  7. App Python modules
  8. HA entry (`run.sh`)

### Added
- **🔄 New GitHub Actions workflow `.github/workflows/addon.yml`** —
  builds the add-on image multi-arch (amd64 + aarch64) via matrix +
  manifest, pushes to `ghcr.io/.../hermes-portal-addon:VERSION` and
  `:latest`. Triggers on push-to-main (when `hermes_portal/**`,
  `_wiki_server/**` or the workflow file changes) and on tag push
  (`v*.*.*`). GHA cache between builds for speed.
- **🎨 Scroll FAB styling tweaked** (user request v1.3.10):
  `right: 5px; bottom: 30px;` (closer to the edge), buttons with
  blue border (`#325abc`) and background (`#30426f`) — visibly
  brighter than the previous subdued grey buttons.

---

## [1.3.9] — 2026-05-31

🐛 **Hotfix: FAB truly floating (position:fixed) + click works on page-scroll layouts too.**

### Fixed
- **🔽 Scroll buttons actually float now** — previously
  `position: absolute` relative to `.chat-area`, which on
  unconstrained-height chat areas caused the buttons to scroll with
  the content (user had to scroll down to see them, and after
  scrolling up they were gone). Now `position: fixed` relative to
  the viewport → **always at the same place**, bottom right (24 px
  right, 180 px above the window bottom = safely above the input
  section), `z-index: 100` so nothing covers them.
- **↑↓ buttons actually respond to clicks** — previously
  `chatScrollTo()` only called `chat-messages.scrollTo()`. But when
  the whole page scrolls (because `.chat-area` has no fixed height),
  that container-internal scroll was a no-op and nothing happened.
  Now **both** are attempted: first the messages container (if it
  itself is scrollable), then `window.scrollTo()` as a fallback. The
  click works in either layout mode.
- **🎨 FAB opacity state also knows about window scroll** —
  `updateScrollFab()` now checks both `.chat-messages.scrollTop` and
  `window.pageYOffset` to decide whether ↑/↓ should be dimmed.
  Listeners on `window scroll` + `resize` in addition to the
  messages container.

---

## [1.3.8] — 2026-05-30

🐛 **Hotfix: FAB buttons always visible + Monaco word wrap.**

### Fixed
- **🔽 Scroll buttons now actually visible (iteration 3)** — the
  v1.3.7 logic hid the FABs as soon as `scrollHeight - clientHeight
  ≤ 40`, which kept hitting at exactly the wrong moment whenever
  layout was delayed (images still loading, bubbles still rendering)
  → user never saw the buttons. Now: **buttons are always visible as
  long as a session is active**, regardless of current scrollability.
  At unsuitable positions (already at top/bottom) the respective
  button is dimmed via `opacity: 0.35` instead of removed — still
  clickable (no-op at the endpoint). Plus explicit `updateScrollFab()`
  call in `selectChat()` so FABs appear immediately on session
  switch, not just on the first scroll event.
- **📝 MD/code editor no longer cuts off long lines** — Monaco had
  `wordWrap: 'off'` (default); on a narrow editor pane long markdown
  lines were cut off on the right and without a horizontal scrollbar
  the content was unreachable. Now `wordWrap: 'on'` +
  `wrappingIndent: 'same'` — lines wrap automatically, everything
  stays readable.

---

## [1.3.7] — 2026-05-30

🐛 **Hotfix: scroll FAB CSS, first session, HA logo 404.**

### Fixed
- **🔽 Scroll buttons actually visible now** — v1.3.6 only added
  `position: relative` to `.chat-area`, but the actual
  `.chat-scroll-fab` CSS (position, size, colors, shadow) never
  landed in `chat.html` (previous edits silently failed). The FABs
  were rendered completely unstyled in the layout flow, hidden
  behind the input section. Now with proper CSS:
  `position: absolute; right: 18px; bottom: 160px` (above the input
  box) + round buttons with hover effect + `z-index: 30`.
- **📭 First session now scrolls to the latest message** — v1.3.6's
  RAF+250ms chain wasn't enough at the very first auto-select via
  `loadChats()`, because images/code blocks are still loading.
  v1.3.7 fires five staggered jump attempts (0/80/250/600/1200 ms)
  plus a double `requestAnimationFrame`. Each jump is idempotent —
  guaranteed to hit the final height, even when content loads in
  afterwards.
- **🖼 Logo 404 under the HA add-on** — three spots in
  `settings.html` had `<img src="/static/portal/logo.png">`
  hard-coded. Under Home Assistant ingress, the tunnel prefix
  (`/api/hassio_ingress/<TOKEN>/`) is missing, browser got 404. Now
  via `{{ url_for('static', filename='portal/logo.png') }}` — Flask
  builds the correct path including ingress.

---

## [1.3.6] — 2026-05-29

🐛 **Hotfix for three v1.3.5 chat bugs.**

### Fixed
- **🖼 Image & PDF preview was empty** — the helper functions
  `_detectFileKind()` and `_showEditorMode()` were called in v1.3.5
  but their definitions never made it into `chat.html` (tooling
  glitch during the release). Result: silent `ReferenceError` in
  `openEditorForPath`, no image/PDF rendered, title stayed on "⏳".
  Functions are now properly defined, preview works for
  jpg/png/gif/bmp/webp/svg/ico/avif/pdf.
- **🔽 Scroll buttons (↑/↓) were invisible** — the `.chat-scroll-fab`
  container was `position: absolute`, but its ancestor `.chat-area`
  had no `position: relative` → the FABs were positioned against a
  further-outside element (often outside the visible area). Fix:
  `position: relative` on `.chat-area`.
- **📭 First session didn't scroll to the latest message** — on
  initial auto-select via `loadChats()`, `scrollToBottom()` was
  fired after 50 ms, but the just-shown `.chat-messages` container
  wasn't laid out yet at that point → `scrollHeight = 0` → no
  scroll. Fix: double `requestAnimationFrame` tick (after paint)
  plus late fallback tick at 250 ms for images that load in
  afterwards.

---

## [1.3.5] — 2026-05-29

💬 **Chat upgrades: image/PDF preview, scroll comfort, session rename.**

### Added
- **🖼 Image & PDF preview in the chat editor** — clicking an image
  file (jpg/png/gif/bmp/webp/svg) or PDF in the file tree now opens a
  real preview instead of the empty Monaco editor. New backend
  endpoint `GET /api/chat/shared/raw` streams the file with the
  correct MIME type (local via `send_file`, SSH via SFTP in-memory).
  Images render as `<img>`, PDFs as `<embed>`. Read-only — the save
  button is hidden in preview mode. Code/text files still open in the
  editable Monaco.
  - New `read_bytes()` method in both hermes_client backends
    (local + ssh).
- **↑↓ Scroll comfort in chat** — opening a session now scrolls
  directly to the latest message (instead of starting at the top).
  Plus two floating buttons at the bottom right: "↑ to top" and
  "↓ to bottom". They appear only when the history is scrollable and
  hide individually at the respective edge.
- **✎ Rename session** — new pencil button next to the delete × in
  each session row. A click opens a prompt with the current title,
  saves via `POST /api/chat/rename`. Previously the first sentence of
  the first message was always used as the title — now freely
  nameable for clean sorting (auto-title only applies while the
  session is still called "Neuer Chat").

### Documentation
- **📖 README slash command clarification** — the README chat section
  still advertised the slash command dropdown removed in v1.1.8. Now
  correct: slash commands are **not** interpreted by the Portal, but
  sent verbatim to the agent; whether `/reset` & co. work depends on
  whether the agent handles them in `hermes -z` mode (many only in
  the interactive REPL). The ⏹ stop button is the exception — it runs
  Portal-side via an AbortController. For a fresh session, use the
  **+** button in the session sidebar.

---

## [1.3.4] — 2026-05-28

🧹 **Micro polish: range usage in 2×2, shorter Identity label,
English release notes.**

### Changed
- **📅 Range usage in a 2×2 grid** — previously auto-fit (4 cards
  side by side), now fixed at 2 columns: row 1 = Tokens · 7 days +
  Calls · 7 days, row 2 = Tokens · 30 days + Calls · 30 days. Week
  and month now visually belong together cleanly.
- **🗂 Extra wiki categories label shortened** — previously
  "Extra wiki categories (comma-separated subdir names)" wrapped to
  two lines, now single-line "Extra wiki categories" in 4 languages.
  All three Identity row-2 fields now align cleanly without the
  middle one drifting downward.
- **📋 GitHub release notes default to English** with quick links
  to both changelogs (en + de) and both READMEs at the top of the
  body. English is the better default for the international GitHub
  audience.

---

## [1.3.3] — 2026-05-28

🎨 **Settings UX polish: denser usage header, cleaner Identity-box layout,
extra-categories dropdown on all code paths.**

### Changed
- **📊 Usage tab header compacted** — the three separate rows (API
  Requests / Token Usage / Range Usage) now live in a 3-column grid
  with their own sub-headlines. Cards are more compact (95 px min
  instead of 140 px, smaller values, tighter gap). On wide screens all
  12 KPIs fit into one row instead of three. Blocks auto-stack on
  narrow screens.
- **👤 Identity box restructured** — two clearly separated rows:
  row 1 = `Your name` + `Agent name` (person names),
  row 2 = `Category: Entities` + `Category: Concepts` +
  `Extra wiki categories` (all three category labels together).
  The `wiki_extra_dirs` field moves out of the paths block into the
  Identity box where it belongs semantically.

### Fixed
- **🗂 New-page form: extra-categories dropdown** was invisible on POST
  error fallbacks (3 different `render_template` calls in
  `new_page()` didn't pass `extra_categories`). Now uniformly via the
  `_render_new()` helper — the dropdown is guaranteed visible on EVERY
  path (GET, empty title, existing URL, write error).

---

## [1.3.2] — 2026-05-26

📊 **Usage chart actually fixed + weekly/monthly usage + wiki multi-categories.**

### Fixed
- **📊 Usage tab bar chart now actually displays data** —
  v1.3.1 used `d.hourly[hk].total`, but the token hourlies live under
  `d.tokens.hourly[hk].total` (`.count` at top-level `d.hourly` are
  HTTP requests, not tokens). Tooltip now names all three values:
  `XX:XX — Y tokens · Z model calls · W HTTP requests`.

### Added
- **📅 Weekly + monthly usage cards** on the Usage tab — four new
  stat cards (tokens/calls × 7d/30d) aggregated from `agent.log` via
  the new endpoint `GET /api/settings/usage/range?days=N`. Loads
  in parallel to the day detail, cached separately.
- **🗂 Wiki multi-categories** via Settings → 🛰️ App →
  "Additional wiki categories" (comma-separated subdir names,
  e.g. `recipes, projects, todo`). Each folder is indexed, read and
  edited just like `concepts/`. **The 2-box layout of the
  wiki overview stays intact** — extras are counted into the
  "Concepts" box and shown as a small chip list with counts below it.
  The new-page form offers the extras as dropdown options, the
  backend validates against a whitelist (no path traversal).
- **🔧 `_coerce()`** now accepts JSON AND comma-separated strings for
  list fields (was JSON only). Useful for settings text fields the
  user types directly.

---

## [1.3.1] — 2026-05-26

🐛 **References-save bug + Usage tab chart styled like Dashboard.**

### Fixed
- **📁 References save: "File not found"** despite the file being open.
  Frontend was sending only the filename (`growbox-report.py`) in the
  `PUT /api/references/...` URL, but the backend resolver expects the
  `source_type/rel_path` key (`references/growbox-report.py`). Fix:
  - JS now tracks `_currentRefUrlKey` (routing key) alongside
    `_currentRefName` (display). Save/delete use the URL key.
  - URL path segments encoded individually instead of as a whole —
    the Flask route `<path:url_key>` needs slashes unquoted,
    otherwise nothing matches. (Hidden secondary bug that would have
    surfaced once subdirectories were used.)
  - Cache lookup by `url_key` instead of `name` (filenames are not
    unique across `source_types`).
  - Skills tab was unaffected (uses its own `POST` endpoint with
    `url_key` in the JSON body).
- **📊 Usage tab bar chart now matches the Dashboard widget** —
  shows token usage per hour (was request count) with a tooltip that
  names tokens AND requests, current hour fully opaque, the rest
  dimmed. Scales to the day's max value, minimum 2 % height so even
  quiet hours stay visible as a column.

---

## [1.3.0] — 2026-05-26

🛠 **Agent script bundle, RSS bridge, longer chat timeout.**

### Added
- **🛠 Bundled agent scripts (`blog_generator.py` + `daily_briefing.py`)**
  under `_wiki_server/templates/agent_scripts/`. Settings → 🛰️ App
  has a new "Agent scripts (one-click install)" box — clicking
  *Install* copies the script via local FS or SFTP onto the
  Hermes Agent (default paths: `blog/blog_generator.py` and
  `scripts/daily_briefing.py`). Existing scripts are only overwritten
  with explicit confirmation.
- **🔌 ENV bridge Portal → agent scripts** — `cfg.portal_env()` sets
  the following on cronjob invocation:
  - `PORTAL_BLOG_DIR`, `PORTAL_POSTS_SUBDIR`,
    `PORTAL_AGENT_NAME`, `PORTAL_USER_NAME`
  - `NEWS_RSS_FEEDS` (full RSS list as JSON)
  This way the default scripts **automatically** use the RSS feeds
  configured in the Portal — no code tweaks needed.
- **⏱ Chat response timeout configurable** (new settings field
  `chat_timeout_sec` in Settings → 🛰️ App, default 300 s = 5 min,
  max 1800 s). Backend uses the value for `client.hermes(["-z", …])`.
  Plus: on timeout the chat now shows a clear multi-line explanation
  with a direct link into Settings instead of "Try a shorter message"
  (which was misleading — the problem was response time, not message
  length).
- **📖 README update (en + de)** — a "Setup in 2 clicks" section for
  News that explains the new agent-script installation from the
  Settings tab.

### Fixed
- **🌐 Misleading RSS hint** in the App tab corrected. Previously:
  "RSS feeds … NOT automatically passed to your news generator".
  Now: the Portal **does** pass the feeds through — as long as you
  use the bundled `blog_generator.py`.

---

## [1.2.2] — 2026-05-25

📂 **News detail pages via posts/ subdir, pagination, subdir setting.**

### Added
- **📄 Pagination on the news overview** — 9 entries per page,
  prev/next + page numbers centred below, "«" jumps to the first,
  "»" to the last. Soft scroll to top on page change.
  Translated to en/de/es/fr.
- **⚙️ Settings → 🛰️ App → Blog posts subdir** — new field
  `blog_posts_subdir` (default `"posts"`). If your structure is
  flat, leave the string empty.

### Fixed
- **🔗 Click on news card → 404 because of wrong path** — the
  Hermes Agent blog generator places per-day reports under
  `BLOG_DIR/posts/<file>.html`, but the Portal was looking directly
  under `BLOG_DIR/`. As of v1.2.2:
  - `_post_detail_url` builds slug URLs as `/blog/<posts_subdir>/<slug>.html`
    (instead of `/blog/<slug>.html`).
  - The `/blog/<filename>` route falls back to `posts/<filename>` if
    the file isn't at top level — works both locally and over SSH
    (via `client.exists`).
  Existing user setups with the "posts" subdir keep working without
  config changes since that's the default.

---

## [1.2.1] — 2026-05-25

🖼 **News cards with hero images + functional detail links.**

### Fixed
- **📰 News cards have images back** — v1.2.0 rendered a bare text
  grid because the backend was only forwarding
  `title/url/summary/category/source` from `posts.json`. As of v1.2.1
  the backend pulls every common image field (`image`, `cover`,
  `thumb`, `hero`, `og_image`, …), categories as a list, tags, and
  resolves relative paths to `/blog/<asset>`. Cards now show a 16:9
  hero (or a placeholder gradient + 📰 icon if the post has no image).
- **🔗 Card clicks open the daily report detail page** — previously
  the click opened the news overview in a new tab because I had set
  `target="_blank"` on the title link and only used the first random
  URL from `posts.json` (often the external source) as href. Now:
  - The entire card is `<a>` (larger click target)
  - Backend supplies `detail_url` from `path`/`filename`/`slug` and
    resolves to `/blog/<file>.html` (the morning/noon/evening reports
    formatted by the Hermes Agent)
  - No more `target="_blank"` — navigates in the same tab
  - The original source stays as `source_url` separately in the
    payload, in case a "🔗 original article" button is added later

---

## [1.2.0] — 2026-05-25

📰 **Portal-native news page, status-pill fix, chat welcome i18n,
cronjob edit truncation fix, update diagnose in support tab,
clean Mac desktop.**

### Added
- **📰 News page completely Portal-native** (`/news/`) — own template
  replaces the previously Hermes-Agent-generated `/blog/index.html`.
  - Card grid with title, date, category, summary, source.
  - Reload button + live counter.
  - Collapsible cron note below with copy/paste prompt for
    `blog_generator.py` (recommendation: 3× per day morning/noon/evening).
  - List of configured RSS feeds from Settings (direct link to the
    App tab for editing).
  - When `posts.json` is empty, automatic open of the cron note plus
    a friendly hint instead of a 404.
  - Fully translated in en/de/es/fr (15 new i18n keys).
- **🔍 Update check diagnose** in the Support tab — collapsible box
  shows the raw `/api/version/check` JSON including the `error`
  field. Users can see directly whether the API call works or why
  no update banner appears.
- **📖 README block "News page — Hermes fetches your RSS feeds"**
  (en + de) parallel to the existing tasks-cronjob hint.
- **2–4h frequency recommendation** in the cron hint of the tasks page.

### Fixed
- **🌐 Hermes status pill** no longer shows `hermes.status.online` as
  the raw key — the i18n keys had accidentally dropped during refactor.
  Now correctly "Hermes online / idle / offline / no signal" in all
  4 languages.
- **💬 Chat welcome screen fully translated** — intro "I'm %agent% —
  your personal chat …" and all 4 quick-action boxes
  (Explore the Wiki / Recent activity / Offer help / Blank chat)
  now run through `t()`. Quick prompts also localized in
  English/Spanish/French (12 new i18n keys).
- **⏰ Cronjob edit: full prompt visible** — on edit
  `job.command || job.prompt` was loaded, but `command` is truncated
  to 120 characters on the backend for the list display. Frontend
  now uses `job.prompt || job.command` (prompt contains the full text).

### Changed
- **🍎 Clean Mac desktop** — `hermes-portal-started.txt` and
  `hermes-portal-trace.log` are no longer written to the desktop by
  default. Re-enable with `HP_DEBUG=1` env var at startup (for
  future startup-crash diagnostics).
- **📰 Nav link "News"** now points to `/news/` (Portal route)
  instead of `/blog/`. Active state detection recognises both as
  the "news" page.

---

## [1.1.9] — 2026-05-25

🎯 **Portal-native tasks page, Mac update banner fix, status-pill i18n,
cronjob editor with full prompt view.**

### Added
- **✅ Tasks page completely Portal-native** (`/aufgaben/`) — own
  template replaces the previously Hermes-Agent-generated
  `aufgaben.html`. Hermes Agent no longer needs to generate anything,
  the page works directly after installation. Features:
  - Prominently at the top: "➕ Add task" form with title,
    assignee dropdown (Agent vs. User) and optional description.
    Auto-sync straight to `aufgaben.md` — no extra sync button.
  - Lists split into "Open" / "Done"; checkbox click moves the task
    to the other section and updates the status in the markdown file.
  - 🗑 per row cleanly removes the task from `aufgaben.md`.
  - Collapsible box with a copy/paste cron prompt for the Hermes
    Agent (`{path}` / `{agent}` / `{user}` are substituted with the
    real values).
  - Fully translated in en/de/es/fr (14 new i18n keys).
- **🌐 Hermes status pill translated** — "Hermes online / idle /
  offline / no signal" at top right of the dashboard now runs
  through `t()`.
- **📖 README block "Tasks page — Hermes does the work"** (en + de)
  explains the interplay Portal ↔ aufgaben.md ↔ Hermes cronjob and
  ships the pre-built prompt template.

### Fixed
- **🍎 Mac update banner finally appears** — `urllib.request.urlopen`
  in the PyInstaller build had no system CA bundle and silently
  failed on the HTTPS call to api.github.com (which kept
  `update_available=False` and the banner invisible). Fix: `certifi`
  bundle added to requirements + explicitly passed as SSL context.
- **⏰ Cronjob editor shows the full prompt** — textarea enlarged
  from 4 to 14 rows (`min-height: 16rem`), modal width extended to
  760 px, monospace + vertical resize. Multi-line prompts (e.g. the
  tasks cronjob with its "IMPORTANT" list) are now fully readable
  and editable.
- **🔘 Wiki "New entry" button** no longer takes the full box width
  (`align-self: flex-start; width: auto`).

### Removed
- **🚮 Agent-generated aufgaben.html no longer expected** — the
  nav link "Tasks" now points to `/aufgaben/` (Portal-native route);
  legacy `/blog/aufgaben.html` calls are still recognised as the
  "aufgaben" page in the site-header active state, but the page
  itself is rendered by the Portal, not by the agent.

---

## [1.1.8] — 2026-05-24

🎯 **Update banner, tasks out-of-the-box, Windows without terminal,
private-key reveal + smaller UX bug fixes.**

### Added
- **🚀 Update banner everywhere** — floating toast at top right on
  every page when a newer Hermes Portal version is published on
  GitHub (user request: "The Mac app didn't show me the update to
  the new version"). The click link goes to the release page, "✕"
  dismisses for that specific version (localStorage). The backend
  endpoint `/api/version/check` with 1h cache already existed —
  only the UI was missing.
- **🔐 Show private key for migration** — new "Reveal private key"
  button under Settings → 🛰️ App → SSH wizard. Collapsible warning
  panel with confirmation, then a plain-text textarea + copy button.
  Lets you copy the Portal's own SSH key to other devices without
  touching the agent's `authorized_keys`. Endpoint:
  `POST /api/settings/app/ssh/reveal`.
- **📋 Tasks page works immediately** — a default `aufgaben.md` is
  automatically created in `BLOG_DIR/aufgaben.md` if missing
  (template: `_wiki_server/templates/aufgaben_default.md`). If the
  Hermes Agent hasn't generated `aufgaben.html`, the Portal now
  shows its own usable tasks page with the "➕ Add task" form at
  the top — auto-sync to `aufgaben.md`, no separate sync button
  anymore.
- **⬅️ Sidebar opens via a clickable arrow button** — replaces the
  invisible hover strip at the left edge that accidentally opened
  when reaching for HA's own sidebar in the Home Assistant frontend.
  The click button is unambiguous + visually present.

### Fixed
- **💬 Chat input clears after send** — previously the text stayed
  in (cosmetic bug since v1.0).
- **🌐 Dashboard empty states translated** — "No upcoming job",
  "No news available.", "No tasks found.", "No wiki entries yet.",
  "No Hermes log file reachable." + sidebar "nothing yet" + chat
  sessions empty list now run through `t()` and follow the UI
  language (en/de/es/fr).
- **🪟 Windows: no terminal window** anymore on double-click of the
  app (PyInstaller spec: `console=False` now also for `win32`,
  previously only `darwin`).

### Removed
- **🚮 Slash command dropdown in chat** removed (user request: "Since
  the CLI commands in chat don't work, let's remove this feature
  entirely"). The button next to the folder picker is gone, along
  with the dropdown markup + JS. Slash commands can still be typed
  manually and sent natively to the agent — they are no longer
  Portal-side intercepted or offered as a quick selection.

---

## [1.1.7] — 2026-05-24

🔑 **SSH key paste import + Settings save bar i18n + README consolidation.**

### Added
- **📥 Import SSH key instead of generating one** — new button in the
  SSH wizard (Settings → 🛰️ App): paste an existing private key via
  copy/paste, the Portal automatically derives the public key (via
  `cryptography` lib) and stores both under `/data/.ssh/id_ed25519`(.pub).
  Use case: use the same identity on multiple Portal installations
  without having to update `authorized_keys` on the Hermes Agent each
  time.
  - Backend endpoint: `POST /api/settings/app/ssh/import`
    (body: `{private_key, public_key?, overwrite, comment}`)
  - Validates BEGIN/END PEM markers, returns 409 if the key exists
    and `overwrite=false`.
  - UI: collapsible box with two textareas + overwrite checkbox,
    translated in 4 languages.

### Fixed
- **💾 Settings save bar fully translated** — the floating box at the
  bottom of the Settings page showed "Unsaved changes / Click 'Save'
  or Ctrl/Cmd+S" hard-coded in German, even when the UI was English.
  All strings (title, hint, "Saved" confirmation, test connection
  button) now run through `t()`.
- **🌐 i18n: 9 new keys** for SSH import in en/de/es/fr.

### Documentation
- **README merge**: `Installproces.md` folded into `README.md`
  (English, default) and `README.de.md` — full troubleshooting table
  (Portal/SSH/Monaco/Wiki/Docker/macOS PKG/Windows SmartScreen/HA
  container) plus a first-time configuration table with all
  App settings. Includes architecture ASCII diagram. Standalone
  file deleted.

---

## [1.1.6] — 2026-05-25

🎯 **Mac app finally launches!** Plus a Find-IP improvement for HA
containers and wiki layout polish.

### Fixed
- **🍎 macOS PKG: Python framework path corrected** — the bootloader
  looks for Python under `Contents/Frameworks/Python` (macOS
  convention), but we had it under `Contents/MacOS/_internal/Python`.
  That caused the `[PYI-15449:ERROR] Failed to load Python shared
  library` crash on launch. Fix: PyInstaller's `BUNDLE` step in
  `hermes_portal.spec` now builds the `.app` itself with the correct
  macOS structure (including Resources↔Versions symlinks). The
  workflow step "manually assemble .app from dist" goes away.
- **📁 Wiki import/export layout** — import button + category
  dropdown on row 1, export button standalone on row 2 (previously
  all on one row + the dropdown overflowed the box edge). The dropdown
  now scales to the container width with `max-width: 100%`.

### Changed
- **🔎 Find IP understands containers** — automatically detects when
  the Portal runs inside a Docker/HA add-on subnet (172.16-31.x.x)
  and therefore can't see the user's LAN. Shows a clear warning +
  offers a manual subnet input field ("e.g. 192.168.178"). Explains
  the problem in 4 languages.

### Notes — Slash commands
The user reports: `/new` starts a new session, but `/usage` and
`/reset` produce hallucinated LLM answers. That's **agent-side**: the
Hermes CLI treats some slash commands as special instructions (e.g.
`/new` triggers a session reset in the wrapper), others it passes
through as a normal prompt to the LLM. The Portal sends ALL slash
commands unchanged to the agent — answer quality depends on the
agent setup. Workaround: ask the agent maintainer to handle
`/usage` / `/reset` etc. also in `-z` mode (instead of REPL only).

### Notes — Mac diagnose success
The `~/Desktop/hermes-portal-trace.log` from v1.1.5 pinpointed the
cause neatly: the bootloader error was clearly in the first phase
(before Python init), exactly what we suspected. BUNDLE in the spec
file is the exact repair PyInstaller offers for that.

---

## [1.1.5] — 2026-05-25

Slash command revert + LAN discovery + wiki IO layout + Support tab i18n
+ aggressive Mac trace logging.

### Changed
- **Slash commands go natively to the Hermes Agent.** Portal-side
  interceptors from v1.1.4 are entirely gone. `/new`, `/reset`,
  `/usage`, `/help` etc. are now sent to the agent unchanged like any
  other chat message — the agent responds accordingly. If the answer
  seems hallucinated, blame it on the agent's invocation pattern
  (`hermes -z` vs. REPL mode), not the Portal.
- **Wiki import/export**: import button + category dropdown + export
  button on desktop in **one row** (previously two). Wraps only
  below 520 px (phone portrait).

### Added
- **🔎 "Find IP" button** in Settings → 🛰️ App → Connection. Scans
  the local `/24` subnet for SSH-capable hosts (port 22 open), shows
  the hits with hostname (reverse DNS), click transfers the IP into
  the agent host field. New endpoint `/api/settings/app/discover`.
- **Support tab fully i18n'd** in 4 languages: section titles
  (Support / GitHub & Community / Version), intro text, all
  card descriptions.
- **📦 Version info section in the Support tab** with update check
  (same API as the sidebar footer badge). Shows current version + an
  ⬆ link to the release page when an update is available.
- **🔍 Step-by-step Mac trace logging** in `entry_pyinstaller.py`:
  every startup step is written to `~/Desktop/hermes-portal-trace.log`.
  On a crash, the last line shows WHERE exactly it died — bootloader,
  imports, server thread, pywebview init, or only at the
  `webview.start()` call.

### Deferred
- **🗂 Additional wiki categories** (request from this round) —
  goes into v1.2.0: needs refactoring `/entity/<id>` and
  `/concept/<id>` to a generic `/category/<key>/<id>` route plus a
  UI to add/manage them in Settings → App → Identity.
- **News/Briefing/Tasks page subtitle**: that's **agent-generated
  content** from your blog HTML (`/blog/index.html` etc.). The Portal
  only strips the header and injects its CSS, the body content
  (title + subtitle) comes 1:1 from your `daily_news.py` / blog
  generator. Translation belongs there, not in the Portal.

### Notes — Mac PKG diagnostics
With the new trace file we're closing in on the silent app death.
After install + launch attempt, please check
`~/Desktop/hermes-portal-trace.log` and send the content — then I'll
see exactly whether it's `pywebview.start()`, a library loading
error, or earlier.

---

## [1.1.4] — 2026-05-25

Slash commands made smart, SSH wizard fully translated,
Mac pywebview crash now has a browser fallback.

### Fixed
- **Slash commands were being hallucinated by the LLM** — the Hermes
  CLI only handles slash commands in REPL mode. When we shell with
  `hermes -z "/usage"`, the model sees the text as a normal prompt
  and answers creatively ("Hold on, I don't have a tool for stats
  handy right now…"). Fix: Portal-side slash handlers in
  `chat.html` — the most important commands are caught locally:
  - `/usage`, `/insights` → link to Settings → 📊 Usage
  - `/new`, `/reset` → starts a new chat session
  - `/stop` → triggers the stop button (or hint if nothing's running)
  - `/help` → shows the list of all available slash commands inline
  - `/quit` → hint that the server keeps running
  Other commands (`/model`, `/tools`, …) still go as text to the
  agent.

- **macOS pywebview no longer dies silently** — `webview.start()` is
  wrapped in try/except. On a WKWebView init error or other runtime
  crashes it falls back to browser mode instead of silently quitting
  the app. The user sees in the terminal log what happened.

### Changed
- **SSH wizard fully translated** (Settings → 🛰️ App):
  - "Copy public key" / "Regenerate" / "Copy prompt" / "Copied!"
  - Collapsible help texts "Manually: how to install the key…" +
    "Automatically: prompt to the Hermes Agent…"
  - 5 manual steps, all sub-strings
  - 4 languages × 17 new keys = 68 new translations
- **i18n tables now 308 keys × 4 languages** (from 280 in v1.1.3)

### Notes — Mac crash diagnose
If the PKG-installed app produces `~/Library/Logs/DiagnosticReports/`
crash reports, please send me the content of a `hermes-portal*.ips`.
With the new browser fallback at least it should now become visible
what's going wrong — Console.app → Process: hermes-portal shows the
stderr output.

---

## [1.1.3] — 2026-05-25

Mega update: macOS PKG, slash commands dropdown, robot avatar, new
default English README, full i18n bug fix for Windows.

### Fixed
- **🔴 "Dashboard.Hermes" bug on Windows/Mac bundles** — the `i18n/`
  folder was not bundled in the PyInstaller spec → `t()` returned the
  raw key instead of the translation. Now added to `datas`. Affected
  all bundled desktop apps since v1.0.9.

### Changed
- **🍎 macOS distribution: DMG → PKG installer**. With `pkgbuild` +
  `productbuild` we build a native macOS installer wizard that
  automatically copies the app to `/Applications/`. No more
  xattr-DMG-mount dance — the user clicks through and is done.
- **📖 Bilingual README** — English `README.md` is now the default
  (more visible on GitHub for international users), German guide
  under `README.de.md`. Both link to each other via a badge at the
  top.

### Added
- **⚡ Slash commands dropdown in chat** — new button next to the
  exchange folder picker. A click opens a curated list of the most
  important Hermes CLI commands:
  - **Session flow**: `/new`, `/reset`, `/resume`, `/retry`, `/undo`,
    `/title`, `/compress`, `/branch`, `/fork`
  - **Background & goals**: `/background`, `/queue`, `/steer`, `/goal`, `/stop`
  - **Models, tools, skills**: `/model`, `/tools`, `/toolsets`,
    `/skills`, `/cron`, `/reload-mcp`, `/reload`, `/update`
  - **Info & help**: `/usage`, `/insights`, `/help`, `/quit`

  Commands without arguments are sent directly; commands with
  arguments (`/model …`) land in the textfield for completion.
- **🎤 Microphone button** is now a clearly recognisable SVG mic icon
  instead of an emoji.
- **🤖 Agent avatar in chat** shows a robot head instead of a 💜 heart.
- **i18n further completed**: Personality tab (intro text + memory
  files section), Skills tab (section title + search box placeholder),
  slash button label, all 4 languages.

### Notes — ideas landing in v1.2.0+
- **Wiki semantic search** (embeddings + vector DB) — bigger
  investment
- **OpenAPI/Swagger docs** for the 60+ endpoints
- **Update manager** (`git pull` + restart from the Portal UI)
- **Auto wiki mentions in chat** (`@page-name` → link)
- **Chat summary** (summarize long conversations via LLM call)
- **Windows SmartScreen warning** — would require an EV code signing
  cert (≈ 300 USD/year), disproportionate for an open-source project
- **Briefcase migration** as an alternative to PyInstaller (plan
  v1.2.0)

---

## [1.1.2] — 2026-05-24

UX polish and more translations.

### Added
- **Mobile padding**: cards/boxes on narrow viewports (`<768 px`)
  no longer stick to the display edge — `5 px` side padding on
  `.container` / `main`. Tablets in landscape and desktop unchanged.

### Changed
- **Settings → App tab** further moved to `t()`:
  - Connection section (mode dropdown options, all field labels)
  - Identity section (user name, agent name, wiki categories)
  - Save/Test buttons (all "💾 Save" → `{{ t('common.save') }}`)
  - Status banner loading text
- **Cronjobs section title**: now uses `t('cron.title')` +
  `t('cron.subtitle')` as a small subtitle.

### Notes
- JSON tables are now built out to ~200 keys per language
  (linter/community-driven additions). The remaining templates
  (Skills tab, References tab, Cron modal, Explorer toolbar) follow
  incrementally — keys are partially there already, only the
  `{{ t() }}` wiring in the template is missing.

---

## [1.1.1] — 2026-05-24

Three UX corrections from the v1.1.0 feedback plus i18n boost to
276 keys × 4 languages (~1,100 translations total).

### Fixed
- **Briefing page really like News/Tasks now** — previously the
  briefing sat in an iframe with a card border, with
  "☕ Briefing · Mode: ssh · …" above it. Now `/briefing/` renders
  via `_serve_blog_file` directly to the agent HTML, with the Portal
  header at the top, then immediately the briefing headline
  (`📰 Daily Briefing — May XX, 2026`) — no extra wrapper, no iframe.
- **Chat editor background**: in v1.1.0 I had set the same colour
  value as before (`#0f1115`) → visually no difference. Now `#1a1d24`
  (= `--bg-secondary`, matches the file tree column to the right
  next to it) → editor + tree feel like one connected block. Plus
  a deeper theme palette (indent guides, scrollbar active colour).

### Added
- **Floating action buttons on the briefing page** (bottom right):
  "▶ Generate briefing now" (triggers `POST /api/briefing/run` +
  auto-reload on success) and "🔄 Refresh". Replace the toolbar
  buttons that go away with the old briefing.html.
- **Briefing configuration** (GitHub user, weather lat/lon/TZ,
  BVG stop, forum RSS) as a new section in **Settings → 🛰️ App** —
  previously only reachable via the old briefing.html. Values are
  passed as ENV vars (`BRIEFING_*`) to the briefing script.
- **i18n tables strongly expanded** to 276 keys × 4 languages:
  - **Explorer**: toolbar (Upload/Mkdir/Refresh/Up), table columns
    (Name/Size/Modified/Actions), Mkdir prompt, upload states.
  - **Cronjob modal**: all fields (Name/Command/Prompt/Schedule),
    all preset buttons (Hourly/Daily/Weekly/Monthly/Custom), status
    labels, action buttons (Run/Pause/Resume/Delete).
  - **Personality/Skills/References/Usage/Support tabs**: section
    titles, intros, empty-state texts, file labels.

### Notes
- **Mac DMG remains dead for now**: user reports that NOT EVEN the
  startup marker lands on the desktop → Python doesn't start, the
  PyInstaller bootloader dies before any user code. Diagnosis from
  afar without a macOS build machine is a dead end. **Workaround
  for Mac users**: use the Docker variant until v1.2.0, everything
  works there. Plan v1.2.0 → switch from PyInstaller to
  **Briefcase** (Python's official cross-platform packager with
  separate code paths per OS — avoids the PyInstaller bootloader
  dead end).
- **Templates still hard-coded German**: some detail strings in
  the wiki edit mode, tags page, search result page. Whoever needs
  it can simply add the JSON keys — the infrastructure is in place.

---

## [1.1.0] — 2026-05-24

First minor release since 1.0. Briefing layout polish, editor theme,
more translations and polish of the desktop pywebview integration.

### Fixed
- **Briefing iframe showed a duplicate header** — the agent-delivered
  HTML contains its own `<div id="site-header">` + `site-header.js`,
  which got re-rendered in the iframe → a second nav bar. Stripping
  in `api_briefing_render`: site-header placeholder, site-header.js
  script tags and all `<header>` elements are removed before the
  Portal stylesheet is injected. Plus `body > *:first-child {margin-top:0}`
  so the briefing headline sits directly at the top.
- **Chat editor visually aligned with the Portal** — the Monaco theme
  `hermes-dark` now has a full colour palette (background, line
  numbers, active line, cursor, selection, gutter, widgets,
  scrollbar). Plus a new `hermes-light` theme that activates in light
  mode. Colours are derived from `--bg-primary` / `--bg-secondary`
  of the Portal CSS variables.

### Added
- **More translations**: activity page (title, toolbar buttons, empty
  logfile hint).
- **pywebview integration more robust** in `entry_pyinstaller.py`:
  - Window title contains the version (`Hermes Portal v1.1.0`)
  - `background_color="#0f1115"` → no white "server-starting" phase
  - Platform-specific GUI backend explicitly set:
    `cocoa` on macOS (= native WKWebView via PyObjC),
    `edgechromium` on Windows (= Edge WebView2, OS default),
    Linux: pywebview picks itself (GTK or QT depending on installation)

### Changed
- **macOS DMG build status**: With the v1.0.7 fixes (`console=False`,
  codesign integration in the spec, `sign_macos_app.py`) PLUS this
  cocoa GUI pinning, the app should now finally start. If not: please
  check the `~/Desktop/hermes-portal-started.txt` marker file, then
  debug targeted.

### Notes — Relationship to nesquena/hermes-webui
The user pointed at <https://github.com/nesquena/hermes-webui> and
asked how SSH automatically works there. **Important to know**:
That's a COMPLETELY DIFFERENT "Hermes". `hermes-webui` is a web
frontend for **Snips/Hermes-MQTT** — a voice assistant protocol. The
components communicate via a local MQTT broker, which is why no SSH
is needed. Our **Hermes Agent** is a CLI tool that manages files and
cronjobs on a separate machine — SSH is the correct transport choice
here, because there is no MQTT daemon for it. The closest analogy
would be Portainer (Docker web UI) ↔ Docker engine.

What we could take from the comparison:
- **mDNS discovery** on the LAN (Hermes Agent broadcasts its IP)
- **One-click SSH setup wizard** (already in Settings → 🛰️ App,
  but could be smoother)
- **Auto detection** via a shared mount path (already implemented
  via `exchange_path`)

### Notes — translation completeness
~80% of the visible UI strings are now in 4 languages. Not yet:
cronjob modal (internal fields), Explorer toolbar, some detail
strings in the chat empty state, Settings Personality/Skills/References
tabs. Continuing incrementally; adding JSON keys, switching templates
is mechanical — community PRs welcome.

---

## [1.0.10] — 2026-05-24

Four concrete HA fixes (briefing style, chat editor, i18n mix-up,
time zones) plus more template translations.

### Fixed
- **Briefing iframe in HA**: agent-delivered HTML had hard-coded
  `/blog/style.css` and `/blog/site-header.js` — they ran without
  ingress prefix against the HA origin → 404. `api_briefing_render`
  now rewrites all absolute `/` URLs and additionally injects our
  Portal stylesheet so cards/colours look consistent with the rest
  of the UI. Plus: iframe height to `calc(100vh - 220px)`, internal
  scrollbar almost always gone.
- **Chat editor empty, `loader.js 404`**: Monaco loader script tag
  in `chat.html` used a hard-coded `/static/...` path. The DOM
  patcher in `base.html` rewrites dynamically, but for `<script>`
  tags too late — the browser had already fired the 404. Fix:
  `{{ url_for() }}` server-side so the path is correct ALREADY at
  render time.
- **Language mix after language switch**: after saving in Settings
  → 🌐 Language, the page now automatically reloads
  (`location.reload()`) so the new i18n bundle takes effect
  everywhere immediately. Previously you had to manually switch
  pages, and some i18n'd templates still showed the old language →
  felt like a wild mix.
- **Settings Cronjobs showed UTC as local**: the old code stripped
  `+00:00` from the ISO timestamp and treated the rest as local —
  so `16:00 UTC` was displayed as "16:00 local" instead of correctly
  "18:00" (UTC+2). Fix: new helper `window.formatLocalTime()`, which
  assumes missing TZ as UTC (Hermes convention) and cleanly converts
  to the browser TZ.

### Added
- **🕐 Time zone helpers in `base.html`**:
  - `window.formatLocalTime(iso)` — UTC ISO → user browser local
    string in the active UI language
  - `window.userTimezone()` — e.g. `"Europe/Berlin"`
  - `window.userTzOffset()` — e.g. `"UTC+02:00"`
- **TZ hint in Settings → Cronjobs toolbar**: subtly shows the
  browser time zone (e.g. "🕐 UTC+02:00 · Europe/Berlin") with a
  tooltip that explains: cron patterns are interpreted by the agent
  in its time zone (UTC), the columns "Next/Last run" in your
  browser TZ.
- **Dashboard cronjob tile**: the tooltip on the time pill now
  shows the absolute local time in addition to the relative one
  ("in 2h 15min").

### Changed
- **More templates switched to `t()`**:
  - **Chat** (`chat.html`): session list, search, empty state
    greeting, input field placeholder, all toolbar buttons
    (🎤/📎/📁/📂), send button labels.
  - **Briefing** (`briefing.html`): header, "Generate now"/"Refresh"
    buttons, config block titles, GitHub/weather/time zone fields.
  - **Wiki index** (`index.html`): wiki search box, import/export
    card.

### Notes
- **Recommendation regarding time zone solution**: browser TZ is a
  95% solution without any configuration. If someone runs the Portal
  container in a different TZ than their browser (rare, e.g. calling
  the HA host time from a smartphone), a TZ override could be added
  in Settings later. Currently: not necessary, the browser knows its
  TZ reliably.

---

## [1.0.9] — 2026-05-23

i18n full-build release. Translation tables expanded to ~150 keys
per language (× 4 languages = ~600 translations), Dashboard +
Settings + Blog-Missing page fully moved to the `t()` helper.

### Added
- **Complete translations** for all 4 languages (en/de/es/fr)
  including:
  - **Dashboard**: greetings (time-of-day-dependent), Hermes card,
    system card (CPU/RAM/Disk/Logfile), quick prompt, cronjobs box,
    token usage, news, wiki recent, activity preview.
  - **Settings → 🛰️ App**: all sections (Language, Visibility,
    Identity, Connection, Paths), all field labels, all help texts
    (folder structure explanation, briefing template tip, RSS
    behaviour).
  - **Settings tabs**: Cronjobs, Personality & Memory, Skills,
    References, Usage, App, Support.
  - **Blog-Missing page**: fully translated (title, body, causes,
    hide hint).
  - **Common strings**: Save/Cancel/Delete/Edit/New/Reload/Search/…
    plus "Loading…", "No data", "Never", "Today" etc.
- **Greeting logic** in `dashboard.html` now uses `window.t()` with
  fallback on time-of-day-specific keys
  (`greeting.morning/afternoon/evening/night`).

### Changed
- **JSON tables** in `_wiki_server/i18n/{en,de,es,fr}.json` boosted
  from ~30 to ~150 keys. Each new key not yet translated in a
  language automatically falls back to the English value (and then
  the key name). That way the UI stays usable while community
  translations come in later.

### Notes
- **Templates not yet fully switched**: index.html (Wiki),
  chat.html (inner UI), briefing.html (Settings block), activity.html,
  explorer.html — they partially still use hard-coded German strings.
  But the JSON keys are already there → community PRs to switch are
  welcome, no code change needed, just
  `<text>` → `{{ t('xyz') }}`.
- **Switch language**: Settings → 🛰️ App → 🌐 Language. After save
  the page reloads automatically and the new language takes effect.

---

## [1.0.8] — 2026-05-23

Two HA bug fixes (briefing iframe, chat editor) + big step towards
multilingual. Makes the Portal finally usable for non-German users.

### Added
- **🌐 Multilingual UI** — language selectable in Settings →
  🛰️ App → "Sprache · Language · Idioma · Langue".
  - **English (default), German, Spanish, French** — new installs
    now start in English (because most users understand it),
    existing users keep their previous language.
  - Translations live as flat JSON tables in `_wiki_server/i18n/`
    — community contributions via PR welcome (new language = new
    `<code>.json` file, automatically appears in the switcher).
  - Currently translated: nav labels, settings tab titles, standard
    buttons (Save/Cancel/…). The remaining strings follow piece by
    piece.
  - JS side via `window.t('nav.dashboard')` helper + `window.HP_I18N`
    lookup table in `base.html`.
- **`_wiki_server/i18n.py`** — lightweight translation module (no
  Babel/gettext overhead), fallback order: `lang → en → key`.
- **`_wiki_server/templates/briefing_default.html`** — example
  template for your own briefing HTML. Users can copy this to their
  agent as a starting point and base their `daily_briefing.py` on it.
- **Help box "Recommended folder structure"** in Settings →
  🛰️ App → Paths section. Explains the
  `<exchange>/wiki/{scripts,blog}/` structure, refers to
  `briefing_default.html`, clarifies RSS feed behaviour (Portal feed
  ≠ news generator feed of the agent).

### Fixed
- **Briefing page showed 404** in HA —
  `<iframe src="/api/briefing/render">` was hard-coded, the v1.0.6
  patcher had not included `<iframe>` in its selector list. Now the
  template uses `url_for(...)`, plus the patcher knows
  `iframe`/`source` as additional selectors.
- **Chat editor stayed empty** with `TypeError: Cannot read
  properties of null (reading 'then')` — the Monaco AMD loader had
  a hard-coded path `paths: { vs: '/static/vendor/monaco/vs' }`, so
  under ingress it loaded all modules against the HA origin → 404
  → `monaco.editor` undefined → `MONACO_READY` stayed `null`.
  Now: `paths: { vs: window.hpUrl(...) }`.

### Notes
- **macOS DMG**: excluded from the test loop — for v1.1.0 we're
  switching entirely to a native pywebview window architecture, the
  browser-plus-terminal hybrid build from v1.0.x becomes obsolete.
- **RSS feeds in Settings ≠ news generator feeds**: the help box
  now documents this explicitly. The Portal stores the feed list in
  `config.json`, but only passes `briefing_forum_rss` as an ENV var
  to your briefing script. For news generation you still need to
  manually maintain your agent-side `daily_news.py`.

---

## [1.0.7] — 2026-05-23

Real native desktop app experience on macOS and Windows — no more
browser tab, no terminal window. Plus PyInstaller bootloader fix for
macOS Finder launch.

### Changed
- **`console=False` for the macOS build** in `hermes_portal.spec`.
  The PyInstaller bootloader silently crashed on Finder double-click
  in the v1.0.3–v1.0.6 builds — most likely cause: `console=True`
  expects a controlling terminal, which a Finder-started .app
  doesn't have. **The mac crash should finally be gone with this.**
- **`entry_pyinstaller.py` now opens a native window via
  `pywebview`** instead of opening the default browser. On macOS
  pywebview uses WKWebView (= Safari engine), on Windows the built-in
  Edge WebView2 — both are part of the operating system, **no extra
  install for the end user**.
- **Server runs in a background thread** instead of blocking; the
  native window shows the UI only after a successful port connect,
  so no more white "server-not-ready" flash.

### Added
- **Browser fallback** when pywebview is missing in the bundle
  (Linux AppImage continues to launch in a browser — GTK/QT WebKit
  libs are not reliably bundled in AppImage, may come in v1.1.x via
  Tauri refactor).

### Notes
- **macOS**: no terminal windows anymore, no browser tabs.
  Double-click → window with Hermes Portal opens directly.
- **Windows**: WebView2 runtime is pre-installed on Windows 10/11,
  should run without extra setup. If not: the setup wizard installs
  WebView2 automatically.
- **Linux**: AppImage still opens in the default browser. Pure native
  via Tauri is a candidate for v1.1.0.

---

## [1.0.6] — 2026-05-23

Three important bug fixes for HA add-on mode. Native-window refactor
(pywebview) moves to v1.1.0.

### Fixed
- **Wiki posts gave 404 in HA** — the wiki index displayed entries,
  but every click on a post landed on "404 Not Found". Cause:
  templates like `index.html` use hard-coded `href="/entity/…"`
  without `url_for()` → no ingress prefix → HA route doesn't find
  the URL. Fix: global JS patcher in `base.html` now rewrites every
  `<a href="/…">`, `<img src="/…">`, `<link href="/…">` and
  `<script src="/…">` on DOM ready + via `MutationObserver` also
  for dynamically loaded content. Instead of touching 100+ templates.
- **Paths in Settings → 🛰️ App reset after reload** — saved values
  were overwritten on every page load from `HP_*` env variables
  (HA add-on options) because `_apply_env` always ran. Now: env
  vars are only **initial seeds on the very first container start**,
  later UI changes are sticky. **Migration**: if the old config.json
  already contains wrong paths, set the correct values once in the
  UI and save.
- **Tasks / News / Briefing layout still bare** — the blog HTMLs
  delivered by the Hermes Agent did have correct ingress URLs in
  v1.0.5, but our `portal/style.css` was not included.
  `_serve_blog_file` now injects the CSS with a cache buster so
  cards, buttons and colours look consistent.

### Notes
- **Logo on App tab + Personality link**: was the same ingress bug
  (`<img src="/static/portal/logo.png">` without prefix). The
  extended `img[src^="/"]` rewriter above fixes it automatically —
  no template touch needed.
- **macOS DMG "App doesn't start / nothing happens"**: for diagnosis,
  please check `~/Desktop/hermes-portal-started.txt` after launch —
  if the file is there, Python started (crash afterwards); if not,
  the PyInstaller bootloader killed itself. The real solution
  (native window instead of browser, no terminal) comes in **v1.1.0**.

---

## [1.0.5] — 2026-05-23

HA blog layout fix + UI polish + deeper macOS crash diagnostics +
PyInstaller codesign integration.

### Fixed
- **Tasks / News / Briefing pages in HA had no layout** — same
  pattern as the original ingress header bug, just at a different
  spot: `_serve_blog_file` passes HTML files generated by the Hermes
  Agent through, which in turn contain hard-coded `/static/...`-
  and `/blog/...`-URLs. These URLs are now appended with the ingress
  prefix at the end of HTML processing via regex. Additionally,
  `window.HP_INGRESS_PATH` + a mini-`fetch` patcher lands in every
  blog HTML.

### Changed
- **Toggle button text** in Settings → 🛰️ App → "📑 Menu items
  visible" shortened: "📰 Show news" instead of "📰 Show news in
  menu", grid to `minmax(160px, 1fr)` → all 4 buttons now fit next
  to each other (on phone they automatically drop to a 2× 2 layout).
- **PyInstaller codesign integrated** — the spec file now sets
  `codesign_identity='-'` on macOS so that PyInstaller signs every
  Mach-O ad-hoc itself during the build (in the correct order,
  inner-most first). Our `sign_macos_app.py` script runs afterwards
  as a safety net.

### Added
- **Startup marker for Mac crash diagnose** — `entry_pyinstaller.py`
  writes as the FIRST thing (before every complex import) a file
  `~/Desktop/hermes-portal-started.txt` with PID, Python version,
  CWD, HOME, `_MEIPASS` etc. This allows diagnosis:
  - **File exists + app still doesn't start** → crash AFTER Python
    start, look in `~/Desktop/Hermes-Portal-Crash.log`
  - **File doesn't exist** → crash IN the PyInstaller bootloader
    (before Python). Look in `~/Library/Logs/DiagnosticReports/`
    for a macOS kernel crash report with "hermes-portal".

---

## [1.0.4] — 2026-05-23

Diagnostic and robustness release. macOS crash remains hard to
reproduce — therefore more logging that _definitely_ lands somewhere.
Plus SSH banner timeout increased for HA container setups and the
nav toggle set completed.

### Added
- **Nav toggles completed** — Settings → 🛰️ App → "📑 Menu items
  visible" now offers **all** four optional main entries:
  📚 Wiki, 📰 News, ☕ Briefing, ✅ Tasks. Full control for users
  who only use partial functions (e.g. only chat + dashboard).
  - New config keys `show_wiki` and `show_aufgaben` (defaults
    `true`).
  - The filter takes effect via `window.HP_NAV_HIDE` in `base.html`
    and `navItems()` in `site-header.js` — header **and** sidebar
    hide the entry synchronously.

### Changed
- **SSH banner timeout** in `hermes_client.py` from 15 s (paramiko
  default) to 30 s, plus `auth_timeout=15`. Plus **single retry**
  on `banner`/`transport`/`eof` errors (container networks like
  HA add-on show sporadic flaky banner exchanges on first connect).
  Auth errors still fail through immediately.
- **Crash log fallback chain** in `entry_pyinstaller.py`:
  1. `~/Desktop/Hermes-Portal-Crash.log` (visible!)
  2. `~/Library/Application Support/Hermes Portal/crash.log`
  3. `$TMPDIR/hermes-portal-crash.log`
  4. `$CWD/hermes-portal-crash.log`
  No matter where it sticks — the traceback will land somewhere.
- **Crash output also on `stderr`** with `flush=True` and a clear
  marker line (`=== HERMES PORTAL CRASH ===`). Whoever launches the
  app from the terminal sees the error live.

### Notes
- **macOS debug guide:** if the app still quits immediately on
  double-click without a crash log on the desktop, the error is
  _below_ Python (PyInstaller bootloader, Gatekeeper library
  validation). Diagnose: start directly from the terminal:
  ```
  "/Applications/Hermes Portal.app/Contents/MacOS/hermes-portal"
  ```

---

## [1.0.3] — 2026-05-22

Desktop launch fix. v1.0.2 solved the sign bug, now the .app started
silently and closed itself again.

### Fixed
- **macOS app starts again.** `entry_pyinstaller.py` tried to create
  the data directory in `[bundle]/Contents/MacOS/hermes-portal-data/`
  — `/Applications/` is not writable for normal users
  → `PermissionError` → uncaught exception → the app dies within
  milliseconds. Now platform-conventional user data paths:
  - **macOS:**   `~/Library/Application Support/Hermes Portal/`
  - **Windows:** `%APPDATA%\Hermes Portal\`
  - **Linux:**   `$XDG_DATA_HOME/hermes-portal/` (fallback
    `~/.local/share/…`)

### Added
- **Crash handler in `entry_pyinstaller.py`** — tracebacks land in
  `<data-dir>/crash.log`. On macOS additionally a native dialog with
  "An error occurred on startup…" via `osascript`, so that
  double-clicked .app bundles no longer die silently.
- **Startup log** now shows the active data directory in the
  terminal (for power users who launch the binary from the shell).

### Notes
- **Data migration:** if you previously launched the portable
  variant from `Downloads/`, your data lives there in
  `hermes-portal-data/`. The .app variant now uses
  `~/Library/Application Support/Hermes Portal/` — copy the folder
  contents over manually if needed.

---

## [1.0.2] — 2026-05-22

Bug fix for the bug fix: the macOS sign loop from v1.0.1 had a bug
itself and de facto signed NOTHING.

### Fixed
- **macOS DMG "damaged" — final fix.** The `awk` in v1.0.1 for path
  extraction from the `file` output cut fundamentally wrong (removed
  the last word instead of just the type description), so that
  `codesign` was called with fantasy paths and **not a single
  Mach-O file was actually signed**. The Python framework therefore
  stayed unsigned → Apple Silicon Gatekeeper hard rejected. Completely
  rewritten in Python (`_wiki_server/scripts/sign_macos_app.py`)
  with readable code and verifiable counts in the build log.

### Changed
- **`_wiki_server/scripts/sign_macos_app.py`** as a maintainable
  tool in the repo instead of a fragile bash pipe in the workflow.
  Finds all Mach-O files via `file` magic check, sorts by path depth
  (innermost first), signs ad-hoc, prints statistics.

### Notes
- **HA panel icon `mdi:robot-happy`** often isn't visible directly
  after an update — the HA supervisor caches the panel registration
  from install time. Workaround: **uninstall and reinstall** the
  add-on once (or `ha core restart`). The add-on data in `/data/`
  is preserved.

---

## [1.0.1] — 2026-05-22

Hotfix wave after the first productive 1.0 installations.

### Added
- **Update check via GitHub Releases API** (`/api/version/check`).
  Returns `{current, latest, update_available, url}`, in-memory
  cache 60 min, robust against offline/rate limit. The sidebar
  shows a small yellow "⬆ vX.Y.Z" badge next to the version number
  when a newer release is available — click opens the GitHub release
  page. Main benefit for desktop installers (AppImage/.dmg/.exe),
  where there is otherwise no hint of new versions. The HA add-on
  remains untouched (HA supervisor delivers the hint itself).
- **Friendly fallback page** for `/blog/index.html`,
  `/blog/aufgaben.html`, `/blog/briefing.html` when the file
  doesn't (yet) exist: new template `blog_missing.html` explains
  that news/tasks/briefing are produced by the Hermes Agent, lists
  typical causes and links to Settings + Briefing "Generate now".

### Changed
- **HA add-on panel icon** from `mdi:satellite-uplink` to
  `mdi:robot-happy`.
- **macOS DMG workaround** in the README + release body corrected:
  xattr must be run **before** copying into Applications (either
  on the DMG file in the Downloads folder or on the mounted volume)
  — the previously documented `/Applications/Hermes Portal.app`
  path doesn't exist because Finder rejects the app already before
  copying.

### Fixed
- **HA header logo missing** in the sidebar panel: two spots in
  `site-header.js` (header brand + footer logo) still used the
  hard-coded `/static/portal/logo.png` without ingress prefix. Both
  replaced with `withPrefix(...)`.
- **News/Tasks/Briefing 404** is now an explanatory page instead
  of bare "Not Found" — previously you thought the add-on was broken.
- **macOS DMG "damaged"** on every install: PyInstaller bundles
  Mach-O files without extension (e.g. `_internal/Python` framework),
  our old sign loop only filtered `*.dylib`/`*.so` → the Python
  framework stayed unsigned → Apple Silicon Gatekeeper hard rejected.
  The new sign loop identifies Mach-O files via `file` magic check
  (all ~30 s through) and signs inner-most first so that nested
  bundles are assembled correctly.

---

## [1.0.0] — 2026-05-22

First 1.0 release. Marks the point at which all platform paths
(desktop installers, Docker, Home Assistant add-on) are usable
end-to-end.

### Added
- **HA ingress support** in `_wiki_server/wiki_app.py` as WSGI
  middleware (`_IngressMiddleware`): reads the `X-Ingress-Path`
  header from the HA supervisor and maps it to WSGI's `SCRIPT_NAME`.
  This makes Flask's `url_for(...)` automatically generate correctly
  prefixed URLs for static assets and endpoints.
- **`window.HP_INGRESS_PATH`** in `base.html` from
  `request.script_root`. Plus a global patcher: wraps `window.fetch`
  and rewrites `<form action="/…">`, so that the 46 hard-coded
  `/api/…` calls in the frontend work under ingress without
  individual adjustments.
- **`hermes_portal/CHANGELOG.md`** — the HA supervisor shows this
  file in the add-on update dialog (previously: "No changelog found").

### Changed
- **macOS Intel build removed from the release workflow**: `macos-13`
  runners have been heavily rationed since Q2 2026 (waiting hours,
  often timeouts). The only macOS asset is now
  `Hermes-Portal-macOS.dmg` (Apple Silicon, arm64). Intel Mac users
  can clone the repo locally and run `pyinstaller` themselves or
  use the Docker variant.
- **`pyproject.toml`** development status from Beta (4) to
  Production/Stable (5).
- **`base.html`** static asset URLs to
  `url_for('static', filename=…)` instead of hard-coded `/static/…`
  paths (CSS, logo, favicon, site-header.js).

### Fixed
- **HA add-on: broken layout in the sidebar panel** — the browser
  fetched CSS, JS and logos against the HA origin instead of the
  ingress URL → 404, bare HTML page, no header. Fixed via the
  ingress middleware + URL prefix in `base.html` + prefix application
  in `site-header.js` (nav links + status polling).

Hotfix release. v0.8.0 could be built in the HA supervisor, but the
container didn't start — and the macOS Intel build hung 20+ minutes
on the sign loop.

### Fixed
- **HA add-on starts again** — `tini` lives on Alpine under
  `/sbin/tini`, not `/usr/bin/tini` as on Debian. The container
  failed with `exec: "/usr/bin/tini": stat … no such file or
  directory`. Path corrected in `hermes_portal/Dockerfile`.
- **macOS sign loop 10× faster** — the old code called for *every*
  file in the bundle (~500–2000 files) first `file`, then `codesign`,
  each as its own process. Now:
  - Filter by extension (`*.dylib`, `*.so`) instead of `file` magic
    check,
  - Batch mode (`-exec … {} +`) instead of individual execution
    (`\;`),
  - The macos-13 runner is no longer the bottleneck in the release
    workflow.

---

## [0.8.0] — 2026-05-22

Release streamlining and macOS hardening.

### Added
- **Two separate macOS DMGs** instead of a universal file:
  - `Hermes-Portal-macOS-AppleSilicon.dmg` (arm64, native build on
    `macos-14`).
  - `Hermes-Portal-macOS-Intel.dmg` (x86_64, native build on
    `macos-13`).
- **Ad-hoc code signature** for the macOS app (identity `-`): all
  nested Mach-O binaries are signed, then the bundle as a whole.
  Afterwards xattrs are fully stripped.
- **Quarantine workaround** documented in the release body and the
  README (`xattr -dr com.apple.quarantine …`) — required because
  without a paid Apple Developer account, no notarization is
  possible.

### Changed
- **GitHub release now contains only native installers as of v0.8.0**
  (`.dmg` × 2, `.exe`, `.AppImage`). The portable archives
  (`.zip` / `.tar.gz`) are dropped — anyone who needs the raw build
  folder builds with `pyinstaller` themselves (the spec lives
  unchanged in the repo).
- **HA add-on `build.yaml`** reduced to the essentials: only
  `build_from:` with the HA base images for `amd64` + `aarch64`.
  The deprecated `labels:` and `args:` fields are gone — labels now
  live as `LABEL` directives directly in `hermes_portal/Dockerfile`.

### Fixed
- **macOS "App is damaged" error** when opening the downloaded DMG:
  cause was the missing code signature + Chrome quarantine flag.
  With ad-hoc sign + xattr strip + documented user workaround the
  app is now bootable.
- **macOS sign build error** "bundle format unrecognized …
  flask-X.Y.Z.dist-info": `codesign --deep` tries to sign every
  subfolder as a nested bundle and fails on Python metadata
  folders. Fix: sign all Mach-O files (binary, `.dylib`, `.so`)
  individually, the bundle as a whole **without** `--deep`.
- **HA add-on build error** "base name ($BUILD_FROM) should not be
  blank": caused by completely removing `build.yaml`. The HA
  supervisor only supplies `BUILD_FROM` as a build arg when
  `build.yaml` with `build_from:` is present. File back, in
  minimal form.

---

## [0.7.0] — 2026-05-22

Hotfix and distribution release. Makes the Home Assistant add-on
installable and delivers real native installers for all desktop
platforms.

### Added
- **Native installers** in the release workflow:
  - **macOS** → `Hermes-Portal-macOS.dmg` (`.app` bundle with
    `.icns` icon, packed in a DMG via `hdiutil`).
  - **Windows** → `Hermes-Portal-Setup.exe` (Inno Setup 6, with
    Start menu entry, optional desktop icon, uninstaller, German
    translation).
  - **Linux** → `Hermes-Portal-Linux.AppImage` (self-contained,
    `chmod +x` suffices to launch).
- **Portable archives** (`.zip` / `.tar.gz`) remain in addition for
  power users — both variants land on the release as well.
- **HA add-on logo + icon**: `hermes_portal/logo.png` (250×250) and
  `hermes_portal/icon.png` (128×128) → HA now shows the Hermes
  caduceus in the add-on store instead of the default placeholder.

### Changed
- **HA add-on Dockerfile** completely rebuilt: pulls the Portal
  sources self-contained at build time via
  `git clone --branch v${BUILD_VERSION}` from GitHub, instead of
  expecting pre-generated `rootfs/app/` artefacts.
  - `hermes_portal/prepare.sh` is therefore obsolete and removed.
  - `hermes_portal/rootfs/` removed, `run.sh` now lives directly
    in the add-on root.
  - `.gitignore` entries for `rootfs/app/` and
    `rootfs/requirements.txt` tidied.

### Fixed
- **HA add-on build error** "failed to compute cache key …
  '/rootfs/app': not found" — the build now works 1:1 on the HA
  supervisor without `prepare.sh` having to be executed locally
  first.

---

## [0.6.0] — 2026-05-22

First maintenance release after the public launch. License change,
new UI toggles and project-wide changelog documentation.

### Added
- **CHANGELOG.md** in Keep a Changelog format — from now on all
  releases are documented here.
- **Nav toggles** in the Settings → App tab — a new section
  "📑 Menu items visible" with checkboxes for **News** and
  **Briefing**. Whoever doesn't use these features can hide them
  from the header and sidebar.
  - New config keys `show_news` / `show_briefing` (default `true`),
    both in `config.py` and in `config.defaults.json`.
  - Frontend filter via `window.HP_NAV_HIDE` in `base.html`,
    `site-header.js` renders header **and** sidebar dynamically.
- **Docker workflow** (`.github/workflows/docker.yml`) — rolling
  multi-arch build on every `main` push that touches Docker-relevant
  files. Tags: `:main` (HEAD) + `:sha-<short>` (rollback anchor).
- **`repository.yaml`** in the repo root + add-on folder moved to
  `hermes_portal/` → the repo can now be added directly as a Home
  Assistant add-on source.

### Changed
- **License** changed to **Apache License 2.0** (previously mixed
  between MIT locally and CC BY-NC-SA 3.0 on GitHub). All references
  consistently updated: `LICENSE`, `README.md`, `pyproject.toml`
  (classifier), `.github/workflows/release.yml` (OCI label),
  `hermes_portal/build.yaml` (OCI label).
- **HA add-on path**: `homeassistant/hermes_portal/` →
  `hermes_portal/` (the HA supervisor only scans the repo root
  for add-on folders).
- **HA add-on version** in `hermes_portal/config.yaml` from `0.1.0`
  synchronized to `0.6.0`.

### Fixed
- **Type import order** in `_wiki_server/wiki_app.py`:
  `from typing import Optional` moved to the start of the file
  (previously line 3292 → CI smoke import error on an annotation
  at line 3120).
- **Windows Unicode crash** in `_wiki_server/scripts/fetch_monaco.py`:
  stdout/stderr explicitly reconfigured to UTF-8 so the PyInstaller
  build on `windows-latest` doesn't fail on `cp1252` encoding of
  Unicode arrows/checkmarks.
- **PyInstaller icon conversion**: `pillow` added as a build dep
  so the PNG logo is automatically converted to `.ico` on Windows
  (previously: `ValueError: Received icon image … which is not in
  the correct format`).

---

## [0.5.0] — 2026-05-22

First public release. The Hermes Portal is operational as a complete
web frontend for the [Hermes Agent](https://github.com/jayjojayson/Hermes-Portal)
— locally in the Hermes VM, as a Docker container or as a Home
Assistant add-on.

### Added

#### Architecture
- **`hermes_client.py`** — abstraction layer over `local` and `ssh`
  backends (paramiko, thread-safe via RLock). All FS operations and
  CLI calls go through the same client.
- **`config.py`** — central configuration via `data/config.json`
  with override via environment variables (`HP_*`).
- **Dynamic path refresh** — `exchange_path` / `hermes_home` /
  `wiki_subpath` can be changed live in the UI, no app restart.
- **Versioning** — `_wiki_server/__version__.py` as a single source
  of truth, displayed in the sidebar footer as a clickable release
  link.

#### Pages & features
- **🏠 Dashboard** — agent status (live dot polls every 30 s),
  system stats (CPU/RAM/Disk from the Hermes host), next cronjobs
  (with "overdue" display on TZ-aware time calculation), task
  overview, briefing snippet, news headlines, token usage (mini
  chart), last 5 wiki posts with deep link.
- **📚 Wiki** — Markdown editor with a toolbar (H1–H4, bold,
  italic, code, list, numbered list, link), wikilink resolver,
  tags, full-text search, import/export (`.md` upload + ZIP
  download), configurable category labels.
- **📰 News** — RSS aggregator over configurable feeds, the static
  blog HTML is enriched server-side with Portal branding (logo,
  footer, brand-aware `<title>`).
- **☕ Briefing** — own page with iframe preview, "Generate now"
  button, collapsible settings (GitHub user, weather coordinates,
  BVG stop, RSS, paths).
- **✅ Tasks** — read/write of `aufgaben.md`, the assignee dropdown
  uses the configured names (instead of hard-coded Wally/Jan).
- **📂 Explorer** — file browser with textually safe path resolution
  (traversal protection), upload, mkdir, delete, download (with
  SSH stream).
- **💬 Chat** — sessions sidebar (left, collapsible), chat area
  (centre), code editor column (Monaco, opens on click of a file),
  file tree column (right, collapsible). The splitter between chat
  and editor uses flex ratios (no layout break on file tree toggle).
- **💬 Chat toolbar** — 🎤 voice input (Web Speech API, German),
  📎 file attachment, 📁 server-side folder picker (with SMB/mount
  guide in the modal), 📂 quick button for the configured exchange
  folder, send/stop toggle (`/stop` to Hermes + AbortController).
- **⚡ Activity** — live tail of the Hermes log, mtime-based
  versioning for polling.
- **⚙️ Settings** — six tabs:
  - **⏰ Cronjobs** — list + create/edit/pause/run/delete via
    `hermes cron`
  - **🧠 Personality & Memory** — SOUL.md / USER.md / MEMORY.md /
    config.yaml, plus a reference to the identity settings in the
    App tab
  - **🛠️ Skills** — flat list of all skills (Hermes + built-in +
    custom)
  - **📚 References** — all skill references + Hermes scripts
    editable
  - **📊 Usage** — KPI cards, SVG line chart token progress
    (total/input/output), mini bars for requests, day switch
    (prev/next/date picker)
  - **🛰️ App** — identity (agent/user/category labels),
    connection (local/ssh, SSH wizard with key generation +
    Hermes setup prompt), paths, RSS feeds, sticky save bar
  - **❤️ Support** — PayPal, Ko-fi, GitHub project/discussions/issues
- **🎨 Branding** — own Hermes caduceus logo
  (`hermes-portal-logo.png`) everywhere (header, tab buttons,
  section titles, footer, favicon), dynamic via `window.HP_BRAND`
  + Portal name.

#### Distribution
- **Dockerfile** (multi-stage, multi-arch via Buildx) +
  `docker-compose.yml`.
- **Home Assistant add-on** — `homeassistant/hermes_portal/` with
  `config.yaml`, `Dockerfile`, `build.yaml`, `prepare.sh`, its own
  README.
- **GitHub release workflow** (`.github/workflows/release.yml`) —
  on tag `v*.*.*`: parallel PyInstaller builds on Mac/Linux/Windows,
  multi-arch Docker push to GHCR, GitHub release with all artefacts
  + notes.
- **CI workflow** (`.github/workflows/ci.yml`) — on every PR:
  bytecode compile, route smoke (≥70 routes expected), Docker build.
- **`scripts/fetch_monaco.py`** — downloads Monaco editor (~14 MB)
  once into `static/vendor/monaco/` for offline usage in the chat
  editor.
- **`entry_pyinstaller.py`** + `hermes_portal.spec` — standalone
  bundle with Waitress WSGI server + automatic browser launch.
- **`docs/systemd.service`** — sample unit file for Linux deployment.
- **`pyproject.toml`** — clean project metadata.

### Security
- **Path traversal protection** in the Explorer (textual
  normalization instead of `Path.resolve()`, blocks `..` and `\x00`).
- **paramiko lock** — all SFTP/exec operations serialized, since
  Flask's multi-threading otherwise caused SFTP deadlocks.
- **TZ-aware time calculation** — `client.time_offset_seconds()`
  determines the VM clock once per minute and corrects comparisons
  with naive timestamps from `jobs.json` / logs.
- **Connection cleanup** — `reset_client()` cleanly closes old SSH
  connections on every settings save.

### Fixed
- **Header live dot** now reflects the real Hermes status instead
  of always pulsing green (Online/Idle/Offline/Unknown).
- **Cache busting** — `?v=<hash>` suffix for `style.css` and
  `site-header.js`, automatic on every asset change.
- **Blog pages** pull the Portal CSS via style injection so logo,
  footer and live dot look consistent.
- **Briefing page** is served via iframe + `/api/briefing/render`
  → also works in SSH mode with remote paths.

---

[Unreleased]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.3.3...HEAD
[1.3.3]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.3.2...v1.3.3
[1.3.2]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.9...v1.2.0
[1.1.9]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.8...v1.1.9
[1.1.8]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.7...v1.1.8
[1.1.7]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.6...v1.1.7
[1.1.6]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.5...v1.1.6
[1.1.5]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.4...v1.1.5
[1.1.4]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.3...v1.1.4
[1.1.3]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.10...v1.1.0
[1.0.10]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.9...v1.0.10
[1.0.9]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.8...v1.0.9
[1.0.8]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.7...v1.0.8
[1.0.7]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.6...v1.0.7
[1.0.6]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.5...v1.0.6
[1.0.5]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.4...v1.0.5
[1.0.4]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/jayjojayson/Hermes-Portal/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/jayjojayson/Hermes-Portal/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/jayjojayson/Hermes-Portal/releases/tag/v0.5.0
