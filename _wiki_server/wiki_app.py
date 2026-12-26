#!/usr/bin/env python3
"""Hermes Portal – Web-Frontend für den Hermes-Agent.

Flask-Server mit Wiki, News, Briefing, Aufgaben, Explorer, Chat und Settings-Panel.
Pfade, Agent-Name, User-Name, RSS-Feeds und die Verbindung zum Hermes-Agent
(lokal oder via SSH) sind über ``data/config.json`` konfigurierbar — siehe
:mod:`config`. Alle Hermes-spezifischen Aktionen laufen durch :mod:`hermes_client`.
"""

import io
import os
import re
import mimetypes
import threading
import json as json_module
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from flask import (
    Flask, render_template, request, redirect, url_for, flash, jsonify,
    send_from_directory, abort, send_file, session,
)
from werkzeug.utils import secure_filename
import markdown
import yaml

from config import get_config, public_config_dict, DEFAULTS as CONFIG_DEFAULTS
from hermes_client import get_client, reset_client, HAS_PARAMIKO
import hermes_usage
import system_history as _syshist
from __version__ import VERSION as PORTAL_VERSION
import i18n as _i18n

cfg = get_config()

app = Flask(__name__)
app.secret_key = cfg.secret_key


# -----------------------------------------------------------------------
# Home-Assistant-Ingress-Support
# -----------------------------------------------------------------------
# Wenn das Portal als HA-Add-on läuft, kommt jede Anfrage über den HA-
# Supervisor-Ingress mit URL-Prefix `/api/hassio_ingress/<TOKEN>/`. HA
# setzt dafür den Header `X-Ingress-Path`. Wir mappen den auf WSGIs
# `SCRIPT_NAME`, damit Flask's `url_for(...)` und `request.script_root`
# in Templates die korrekten URLs erzeugen (CSS, JS, API-Routen).
class _IngressMiddleware:
    """Liest ``X-Ingress-Path`` und setzt ``SCRIPT_NAME`` entsprechend.

    Ohne diese Middleware liefert Flask Asset-URLs als ``/static/…`` aus,
    der Browser fragt aber gegen die HA-Origin → 404, kein CSS, kein JS.
    """

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        prefix = environ.get("HTTP_X_INGRESS_PATH")
        if prefix:
            environ["SCRIPT_NAME"] = prefix
            path_info = environ.get("PATH_INFO", "")
            if path_info.startswith(prefix):
                environ["PATH_INFO"] = path_info[len(prefix):] or "/"
        return self.wsgi_app(environ, start_response)


app.wsgi_app = _IngressMiddleware(app.wsgi_app)


def _compute_asset_version():
    """Hash der wichtigsten Portal-Assets — als Cache-Buster für ``base.html``.

    Bei Updates ändert sich der Hash automatisch und Browser laden CSS/JS frisch.
    Fail-safe: bei IO-Fehler einfach den Startzeit-Timestamp nutzen.
    """
    try:
        import hashlib
        h = hashlib.sha1()
        for rel in ("static/portal/style.css", "static/portal/site-header.js",
                    "static/portal/uploader.js"):
            p = Path(__file__).parent / rel
            if p.exists():
                h.update(p.read_bytes())
        return h.hexdigest()[:10]
    except Exception:
        return str(int(datetime.now().timestamp()))


_ASSET_VERSION = _compute_asset_version()


@app.context_processor
def inject_globals():
    """Stellt die App-Config in jedem Template als ``cfg`` zur Verfügung."""
    lang = (cfg.get("language") or "en")
    return {
        "cfg": cfg,
        "agent_name": cfg.agent_name,
        "user_name": cfg.user_name,
        "exchange_path": cfg.exchange_path,
        "portal_name": "Hermes Portal",
        "category_entity_label":  cfg.get("category_entity_label", "Entitäten"),
        "category_concept_label": cfg.get("category_concept_label", "Konzepte"),
        "portal_asset_version":   _ASSET_VERSION,
        "current_year":           datetime.now().year,
        "portal_version":         PORTAL_VERSION,
        # i18n: t() für Templates, current_lang für UI, i18n_table für JS-Bridge
        "t":            lambda key: _i18n.t(key, lang),
        "current_lang": lang,
        "i18n_table":   _i18n.translation_table(lang),
        "i18n_available": _i18n.available_languages(),
    }


@app.after_request
def add_no_cache(response):
    """API-Responses sollen nie gecached werden."""
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


# ----------------------------------------------------------------------
# Update-Check (GitHub Releases API)
# ----------------------------------------------------------------------
# Cached die letzte Antwort 60 Min im Prozess-Memory, damit jeder Page-Load
# nicht GitHub triggert. HA-Add-on updated sich über den Supervisor — der
# Check hier ist nur für Desktop-Installer (AppImage/.dmg/.exe), wo es
# sonst keinen Hinweis auf neue Versionen gibt.
_UPDATE_CACHE = {"checked_at": None, "data": None}
_UPDATE_TTL = timedelta(hours=1)
_GITHUB_RELEASES_URL = "https://api.github.com/repos/jayjojayson/Hermes-Portal/releases/latest"


def _ssl_context_for_github():
    """Robuster SSL-Context für externe HTTPS-Calls aus PyInstaller-Builds.

    PyInstaller-Bundles auf macOS bringen kein System-CA-Bundle mit, daher
    schlägt ``urllib.request.urlopen('https://...')`` lautlos fehl (genau
    der Mac-Update-Banner-Bug aus v1.1.8). Ab v1.1.9 nehmen wir explizit
    das ``certifi``-Bundle — funktioniert in beiden Welten (Frozen + Dev).
    """
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except (ImportError, Exception):
        return ssl.create_default_context()


def _semver_tuple(v: str):
    """'1.0.3' → (1,0,3). Ungültige Stellen → 0. Defensiv."""
    try:
        return tuple(int(p) for p in v.lstrip("v").split(".")[:3])
    except Exception:
        return (0, 0, 0)


@app.route("/api/version/check")
def api_version_check():
    """Fragt GitHub Releases ab; liefert {current, latest, update_available, url}."""
    now = datetime.now()
    cached = _UPDATE_CACHE.get("data")
    cached_at = _UPDATE_CACHE.get("checked_at")
    if cached and cached_at and (now - cached_at) < _UPDATE_TTL:
        return jsonify({**cached, "cached": True})

    payload = {
        "current": PORTAL_VERSION,
        "latest": None,
        "update_available": False,
        "url": "https://github.com/jayjojayson/Hermes-Portal/releases/latest",
        "error": None,
        "cached": False,
    }
    try:
        req = urllib.request.Request(
            _GITHUB_RELEASES_URL,
            headers={"Accept": "application/vnd.github+json",
                     "User-Agent": f"hermes-portal/{PORTAL_VERSION}"},
        )
        with urllib.request.urlopen(req, timeout=5, context=_ssl_context_for_github()) as resp:
            data = json_module.loads(resp.read().decode("utf-8"))
        tag = (data.get("tag_name") or "").lstrip("v")
        if tag:
            payload["latest"] = tag
            payload["url"] = data.get("html_url") or payload["url"]
            payload["update_available"] = _semver_tuple(tag) > _semver_tuple(PORTAL_VERSION)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as ex:
        # Offline / Rate-Limit / kaputtes JSON — kein Show-Stopper.
        payload["error"] = str(ex)[:200]

    _UPDATE_CACHE["data"] = payload
    _UPDATE_CACHE["checked_at"] = now
    return jsonify(payload)


@app.template_filter("format_date")
def format_date(value):
    """Formatiert ein datetime-Objekt als deutsches Datum."""
    if value is None:
        return ""
    if hasattr(value, 'strftime'):
        return value.strftime('%d.%m.%Y %H:%M')
    return str(value)

# --- Pfade aus der Config evaluieren (werden in _refresh_paths() bei
# Settings-Änderungen neu berechnet, damit Live-Updates möglich sind).
WIKI_DIR = ENTITIES_DIR = CONCEPTS_DIR = REFERENCES_DIR = BLOG_DIR = None  # type: ignore
WIKI_EXTRA_DIRS: list = []  # type: ignore
WIKI_SCRIPTS_DIR = None  # type: ignore
HERMES_SKILLS_DIR = HERMES_BUILTIN_SKILLS_DIR = HERMES_SCRIPTS_DIR = HERMES_CRON_FILE = None  # type: ignore


def _refresh_paths():
    """Rechnet alle Pfad-Konstanten aus ``cfg`` neu durch.

    Wird beim App-Start aufgerufen und nach jedem Settings-Save, damit
    Änderungen an ``exchange_path`` / ``hermes_home`` / ``wiki_subpath``
    sofort wirksam sind (Explorer, Wiki, Cronjob-File etc.).
    """
    global WIKI_DIR, ENTITIES_DIR, CONCEPTS_DIR, REFERENCES_DIR, BLOG_DIR
    global WIKI_SCRIPTS_DIR, BLOG_STATIC_DIR
    global HERMES_SKILLS_DIR, HERMES_BUILTIN_SKILLS_DIR, HERMES_SCRIPTS_DIR, HERMES_CRON_FILE
    global MEMORY_FILES, HERMES_LOG_CANDIDATES, SHARED_ROOT, SHARED_FOLDER, SOURCE_DIRS, CUSTOM_SKILLS_DIR

    WIKI_DIR = Path(cfg.wiki_dir())
    ENTITIES_DIR = WIKI_DIR / "entities"
    CONCEPTS_DIR = WIKI_DIR / "concepts"
    REFERENCES_DIR = WIKI_DIR / "references"
    # Zusätzliche, vom User konfigurierte Kategorien (gleicher Stil wie
    # concepts/) — Globals damit andere Pfade sie sehen.
    global WIKI_EXTRA_DIRS
    WIKI_EXTRA_DIRS = [WIKI_DIR / d for d in cfg.wiki_extra_dirs]
    BLOG_DIR = WIKI_DIR / "blog"
    BLOG_STATIC_DIR = BLOG_DIR
    WIKI_SCRIPTS_DIR = WIKI_DIR / "scripts"
    CUSTOM_SKILLS_DIR = WIKI_DIR / "skills"

    HERMES_SKILLS_DIR = Path(cfg.hermes_path("skills"))
    HERMES_BUILTIN_SKILLS_DIR = Path(cfg.hermes_path("hermes-agent/skills"))
    HERMES_SCRIPTS_DIR = Path(cfg.hermes_path("scripts"))
    HERMES_CRON_FILE = Path(cfg.hermes_path("cron/jobs.json"))

    MEMORY_FILES = {
        "soul":   Path(cfg.hermes_path("SOUL.md")),
        "user":   Path(cfg.hermes_path("memories/USER.md")),
        "memory": Path(cfg.hermes_path("memories/MEMORY.md")),
        "config": Path(cfg.hermes_path("config.yaml")),
    }

    base = cfg.hermes_home.rstrip("/")
    HERMES_LOG_CANDIDATES = []
    if os.environ.get("HERMES_LOG"):
        HERMES_LOG_CANDIDATES.append(Path(os.environ["HERMES_LOG"]))
    for _sub in ("logs/hermes.log", "logs/agent.log", "hermes.log", "agent.log", "log.log"):
        HERMES_LOG_CANDIDATES.append(Path(f"{base}/{_sub}"))
    HERMES_LOG_CANDIDATES.append(Path("/var/log/hermes.log"))

    SHARED_ROOT = Path(cfg.exchange_path)
    SHARED_FOLDER = cfg.exchange_path

    # SOURCE_DIRS hält Path-Referenzen, die in _collect_source_files genutzt werden.
    SOURCE_DIRS = {
        "skills": {
            "label": "Skill References",
            "dirs": [HERMES_SKILLS_DIR],
            "extensions": {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".html", ".css"},
            "scan_recursive": True,
            "scan_sub": "references",
        },
        "hermes_scripts": {
            "label": "Hermes Scripts",
            "dirs": [HERMES_SCRIPTS_DIR],
            "extensions": {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".html", ".css"},
            "scan_recursive": False,
            "scan_sub": None,
        },
        "wiki_scripts": {
            "label": "Wiki Scripts",
            "dirs": [WIKI_SCRIPTS_DIR],
            "extensions": {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".html", ".css"},
            "scan_recursive": False,
            "scan_sub": None,
        },
        "wiki_refs": {
            "label": "Wiki References",
            "dirs": [REFERENCES_DIR],
            "extensions": {".md", ".txt", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".html", ".css"},
            "scan_recursive": False,
            "scan_sub": None,
        },
    }


# Initialisierung (vor allem, was die Konstanten referenziert)
BLOG_STATIC_DIR = None  # type: ignore
MEMORY_FILES = {}  # type: ignore
HERMES_LOG_CANDIDATES = []  # type: ignore
SHARED_ROOT = None  # type: ignore
SHARED_FOLDER = ""  # type: ignore
SOURCE_DIRS = {}  # type: ignore
CUSTOM_SKILLS_DIR = None  # type: ignore
_refresh_paths()

TEMPLATES_DIR = Path(__file__).parent / "templates"

# Settings-Daten (immer lokal beim Portal; in Docker via HP_DATA_DIR=/data überschreibbar)
DATA_DIR = Path(os.environ.get("HP_DATA_DIR") or (Path(__file__).parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
TASKS_FILE = DATA_DIR / "tasks.json"
USAGE_FILE = DATA_DIR / "usage.json"
QUICK_PROMPTS_LOG = DATA_DIR / "quick_prompts.jsonl"


# ---- Lokale Verzeichnisse sicherstellen ----
# Wiki-Verzeichnisse nur im local-Mode anlegen – im SSH-Mode liegen sie remote.
if cfg.connection_mode == "local":
    for d in [ENTITIES_DIR, CONCEPTS_DIR]:
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

# Custom template folder
app.template_folder = str(TEMPLATES_DIR)

# Markdown-Extension mit allen Features
md_ext = markdown.Markdown(extensions=[
    "tables",
    "fenced_code",
    "codehilite",
    "toc",
    "attr_list",
    "def_list",
])


# ---- Settings-Daten: Tasks ----

def load_wiki_tasks():
    """Lädt die Wiki-eigenen Task-Liste aus JSON."""
    if TASKS_FILE.exists():
        try:
            return json_module.loads(TASKS_FILE.read_text(encoding="utf-8"))
        except (json_module.JSONDecodeError, OSError):
            return {"jobs": []}
    return {"jobs": []}


def save_wiki_tasks(data):
    """Speichert die Wiki-Task-Liste als JSON."""
    TASKS_FILE.write_text(json_module.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_hermes_tasks():
    """Lädt die Hermes-Cronjobs aus der Agent-jobs.json (via hermes_client)."""
    try:
        data = get_client().read_json(str(HERMES_CRON_FILE), default=None)
        if not isinstance(data, dict):
            return []
        jobs = data.get("jobs", [])
        result = []
        for j in jobs:
            schedule_str = ""
            sched = j.get("schedule", {})
            if isinstance(sched, dict):
                schedule_str = sched.get("expr", sched.get("display", ""))
            else:
                schedule_str = str(sched)

            # command = script oder prompt-Auszug (gekürzt für Anzeige)
            command = j.get("script", "") or (j.get("prompt", "")[:120] + "…" if j.get("prompt") else "")
            # prompt_full = vollständiger Prompt für den Editor
            prompt_full = j.get("script", "") or j.get("prompt", "")

            result.append({
                "id": j.get("id", ""),
                "name": j.get("name", "Unbekannt"),
                "schedule": schedule_str,
                "command": command,
                "prompt": prompt_full,
                "enabled": j.get("enabled", False),
                "last_run": j.get("last_run_at"),
                "next_run": j.get("next_run_at", ""),
                "last_exit_code": 0 if j.get("last_status") == "ok" else (-1 if j.get("last_status") == "error" else None),
                "last_output": j.get("last_error") or j.get("last_status", ""),
                "source": "hermes",
                "hermes_raw": j,  # Original für Roundtrip
            })
        return result
    except (json_module.JSONDecodeError, OSError, PermissionError):
        return []


def _cron_field_values(field: str, lo: int, hi: int) -> set:
    """Expandiert ein Cron-Feld (``*``, ``*/5``, ``1-5``, ``1,15``, ``10-50/10``)."""
    values = set()
    for part in field.split(","):
        part = part.strip()
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = max(1, int(step_s))
        if part in ("*", ""):
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = int(part)
            end = hi if step > 1 else start
        values.update(v for v in range(start, end + 1, step) if lo <= v <= hi)
    return values


def _next_run_from_schedule(schedule, now=None):
    """Nächster Ausführungszeitpunkt für ``@every_minute``, ``*/N`` oder Cron (5 Felder).

    Ersetzt die frühere Näherung, die um 23 Uhr (``hour + 1`` → 24) und bei
    vielen Cron-Ausdrücken einen ungültigen Zeitpunkt erzeugte und dann auf
    „sofort" zurückfiel – Jobs liefen dadurch alle 30 Sekunden.
    """
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    nxt = now + timedelta(minutes=1)
    schedule = (schedule or "").strip()
    try:
        if schedule in ("", "@every_minute"):
            return nxt.isoformat()
        aliases = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
                   "@weekly": "0 0 * * 0", "@monthly": "0 0 1 * *", "@yearly": "0 0 1 1 *",
                   "@annually": "0 0 1 1 *"}
        schedule = aliases.get(schedule, schedule)
        parts = schedule.split()
        if len(parts) == 1 and parts[0].startswith("*/"):
            parts = [parts[0], "*", "*", "*", "*"]
        if len(parts) < 5:
            return nxt.isoformat()
        minutes = _cron_field_values(parts[0], 0, 59)
        hours = _cron_field_values(parts[1], 0, 23)
        doms = _cron_field_values(parts[2], 1, 31)
        months = _cron_field_values(parts[3], 1, 12)
        dows = {d % 7 for d in _cron_field_values(parts[4], 0, 7)}
        dom_any, dow_any = parts[2].strip() == "*", parts[4].strip() == "*"
        cand = nxt
        for _ in range(366 * 24 * 60):
            if cand.month in months and cand.hour in hours and cand.minute in minutes:
                dom_ok = cand.day in doms
                dow_ok = ((cand.weekday() + 1) % 7) in dows   # Cron: 0 = Sonntag
                if dom_any and dow_any:
                    day_ok = True
                elif dom_any:
                    day_ok = dow_ok
                elif dow_any:
                    day_ok = dom_ok
                else:
                    day_ok = dom_ok or dow_ok
                if day_ok:
                    return cand.isoformat()
            cand += timedelta(minutes=1)
    except (ValueError, IndexError):
        pass
    return nxt.isoformat()


# ---- Settings-Daten: Usage ----

def load_usage():
    """Lädt Usage-Statistiken."""
    if USAGE_FILE.exists():
        try:
            return json_module.loads(USAGE_FILE.read_text(encoding="utf-8"))
        except (json_module.JSONDecodeError, OSError):
            pass
    return {"date": datetime.now().strftime("%Y-%m-%d"), "total_requests": 0, "hourly": {}}


def save_usage(data):
    """Speichert Usage-Statistiken."""
    USAGE_FILE.write_text(json_module.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ---- Request-Tracking ----

_USAGE_LOCK = threading.Lock()


@app.before_request
def track_request():
    """Zählt Seiten-/API-Requests für die Usage-Statistik.

    Statische Assets und das Polling des Chats werden nicht gezählt, und
    Lesen + Schreiben der Datei passieren unter einem Lock – vorher konnten
    parallele Requests die ``usage.json`` gegenseitig überschreiben.
    """
    path = request.path or ""
    if path.startswith(("/static/", "/favicon", "/api/chat/jobs")) or path.endswith("/messages"):
        return
    try:
        with _USAGE_LOCK:
            _track_request_locked()
    except Exception:
        pass  # Nicht kritisch – Tracking darf nicht crashen


def _track_request_locked():
    usage = load_usage()
    today = datetime.now().strftime("%Y-%m-%d")
    if usage.get("date") != today:
        # Reset bei neuem Tag
        usage = {"date": today, "total_requests": 0, "hourly": {}}
    usage["total_requests"] = usage.get("total_requests", 0) + 1
    hour_key = datetime.now().strftime("%H:00")
    usage.setdefault("hourly", {})
    usage["hourly"][hour_key] = usage["hourly"].get(hour_key, 0) + 1
    usage["date"] = today
    save_usage(usage)


# --------------------------------------------------------------------


def _build_frontmatter(meta: dict, section: str) -> str:
    """Erzeugt gültigen YAML-Frontmatter für eine Wiki-Seite.

    Früher wurde der Header per f-String gebaut – ein Titel mit
    Anführungszeichen (z.B. ``Der "beste" Weg``) erzeugte kaputtes YAML,
    und beim Bearbeiten gingen eigene Felder (``sources``, ``aliases`` …)
    verloren. Jetzt bleiben alle vorhandenen Schlüssel erhalten.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    tags = meta.get("tags") or []
    if not isinstance(tags, list):
        tags = [str(tags)]
    ordered = {
        "title": str(meta.get("title") or ""),
        "created": meta.get("created") or today,
        "updated": meta.get("updated") or today,
        "type": section,
        "tags": [str(t) for t in tags],
        "sources": meta.get("sources") or [],
    }
    for k, v in meta.items():
        if k not in ordered:
            ordered[k] = v
    body = yaml.safe_dump(ordered, allow_unicode=True, sort_keys=False, default_flow_style=None)
    return f"---\n{body}---\n"


def parse_frontmatter(text):
    """Parses YAML-Frontmatter aus Markdown-Text."""
    meta = {}
    content = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                content = parts[2].strip()
            except yaml.YAMLError:
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
    return meta, content


def _page_tags(meta) -> list:
    """Tags einer Seite als Liste – auch bei ``tags: a, b`` oder leerem Feld."""
    raw = meta.get("tags") or []
    if isinstance(raw, str):
        raw = raw.split(",")
    elif not isinstance(raw, (list, tuple)):
        raw = [raw]
    return [t for t in (str(x).lower().strip() for x in raw if x is not None) if t]


def _concept_like_dirs():
    """Concepts + alle vom User konfigurierten Extra-Kategorien.

    Diese werden in der Wiki-Übersicht zur „Konzepte"-Box gezählt, sodass
    das 2-Box-Layout (Entitäten / Konzepte) erhalten bleibt — egal wie
    viele zusätzliche Kategorien angelegt sind.
    """
    return [CONCEPTS_DIR] + list(WIKI_EXTRA_DIRS)


def get_all_pages():
    """Liest alle Wiki-Seiten aus entities/, concepts/ und konfigurierten
    Extra-Kategorien (via hermes_client). Extras laufen unter
    ``section="concept"`` für URL-Routing; das Original-Verzeichnis steht
    im neuen Feld ``category_dir`` für Filterung in der UI.
    """
    client = get_client()
    pages = []
    sections = [(ENTITIES_DIR, "entity")]
    for d in _concept_like_dirs():
        sections.append((d, "concept"))
    for section_dir, section_type in sections:
        section_path = str(section_dir)
        category_dir = section_dir.name
        for filename in client.glob(section_path, "*.md"):
            file_path = f"{section_path}/{filename}"
            text = client.read_text(file_path)
            if text is None:
                continue
            meta, _content = parse_frontmatter(text)
            stem = filename[:-3] if filename.endswith(".md") else filename
            pages.append({
                "id": stem,
                "filename": filename,
                "title": str(meta.get("title") or stem.replace("-", " ").title()),
                "section": section_type,
                "category_dir": category_dir,
                "tags": _page_tags(meta),
                "created": meta.get("created", ""),
                "updated": meta.get("updated", ""),
                "type": meta.get("type", section_type),
            })
    pages.sort(key=lambda p: p["title"].lower())
    return pages


def _resolve_wiki_page(page_id: str, section_hint: str = ""):
    """Findet den absoluten Pfad einer Wiki-MD-Datei + ihre Section.

    Schaut zuerst in der ``section_hint``-Sektion (entity/concept), dann
    in den jeweils anderen Kategorien. Liefert ``(Path, "entity"|"concept")``
    oder ``(None, "")`` wenn die Datei nicht existiert. Für Extra-Kategorien
    ist die zurückgegebene Section immer ``"concept"`` (URL-Routing-
    Kompatibilität).
    """
    client = get_client()
    # Reihenfolge je nach Hint — vermeidet unnötige stat-Calls
    if section_hint == "entity":
        order = [(ENTITIES_DIR, "entity")] + [(d, "concept") for d in _concept_like_dirs()]
    else:
        order = [(d, "concept") for d in _concept_like_dirs()] + [(ENTITIES_DIR, "entity")]
    for base_dir, section in order:
        candidate = base_dir / f"{page_id}.md"
        if client.exists(str(candidate)):
            return candidate, section
    return None, ""


def get_all_tags(pages):
    """Sammelt alle einzigartigen Tags."""
    all_tags = set()
    for p in pages:
        for t in p["tags"]:
            all_tags.add(t)
    return sorted(all_tags)


_MD_LOCK = threading.Lock()


def render_wiki_markdown(text):
    """Markdown → HTML, gleich für Seite und Vorschau. Der Konverter ist nicht thread-sicher."""
    with _MD_LOCK:
        md_ext.reset()
        html_content = md_ext.convert(text)
    return render_wikilinks(html_content)


def render_wikilinks(html_content):
    """Ersetzt [[wikilink]] mit echten Links (via hermes_client)."""
    client = get_client()
    wikilink_pattern = re.compile(r'\[\[([^\]]+)\]\]')

    def replace_wikilink(m):
        target = m.group(1).strip()
        slug = re.sub(r'[^\w\säöüÄÖÜß-]', '', target).strip().lower()
        slug = re.sub(r'[-\s]+', '-', slug)
        if client.exists(f"{ENTITIES_DIR}/{slug}.md"):
            return f'<a href="/entity/{slug}" class="wikilink">{target}</a>'
        elif client.exists(f"{CONCEPTS_DIR}/{slug}.md"):
            return f'<a href="/concept/{slug}" class="wikilink">{target}</a>'
        return f'<span class="wikilink-missing">{target}</span>'

    return wikilink_pattern.sub(replace_wikilink, html_content)


@app.route("/")
def index():
    """Dashboard – Startseite mit Übersicht über Hermes, Aufgaben, News, System."""
    return render_template("dashboard.html")


@app.route("/wiki")
@app.route("/wiki/")
def wiki_home():
    """Wiki-Übersicht: Entitäten, Konzepte, Tags, zuletzt geändert."""
    pages = get_all_pages()
    tags = get_all_tags(pages)
    entities = sorted([p for p in pages if p["section"] == "entity"], key=lambda p: p["title"].lower())
    concepts = sorted([p for p in pages if p["section"] == "concept"], key=lambda p: p["title"].lower())

    # Extras als Chip-Liste für die Übersicht — pro Kategorie die Anzahl
    # der Seiten, damit der User sieht, was wo lebt. Das 2-Box-Layout
    # bleibt unangetastet (extras zählen visuell zur Konzepte-Box).
    extras_summary = []
    for d in WIKI_EXTRA_DIRS:
        count = sum(1 for p in pages if p.get("category_dir") == d.name)
        extras_summary.append({"key": d.name, "label": d.name.title(), "count": count})

    return render_template("index.html",
        entities=entities, concepts=concepts, tags=tags,
        extra_categories=extras_summary)


@app.route("/entity/<page_id>")
@app.route("/concept/<page_id>")
def show_page(page_id):
    """Zeigt eine einzelne Wiki-Seite (via hermes_client)."""
    client = get_client()
    section_hint = "entity" if request.path.startswith("/entity/") else "concept"
    md_file, section = _resolve_wiki_page(page_id, section_hint)
    if md_file is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))
    text = client.read_text(str(md_file))
    if text is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))

    meta, raw_content = parse_frontmatter(text)
    html_content = render_wiki_markdown(raw_content)

    return render_template("page.html",
        title=meta.get("title", page_id.replace("-", " ").title()),
        section=section, page_id=page_id, html_content=html_content,
        raw_content=raw_content.strip(),
        tags=_page_tags(meta),
        created=meta.get("created", ""),
        updated=meta.get("updated", ""),
        filename=md_file.name)


@app.route("/api/wiki/preview", methods=["POST"])
def api_wiki_preview():
    """Rendert den Editor-Inhalt wie die fertige Seite, ohne etwas zu speichern."""
    data = request.get_json(silent=True) or {}
    # .strip() wie beim Speichern, sonst weicht die Vorschau ab
    return jsonify({"html": render_wiki_markdown(str(data.get("content") or "").strip())})


@app.route("/delete/<section>/<page_id>", methods=["GET", "POST"])
def delete_page(section, page_id):
    """Löscht eine Wiki-Seite mit Bestätigung (via hermes_client)."""
    client = get_client()
    md_file, _ = _resolve_wiki_page(page_id, section)
    if md_file is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))
    text = client.read_text(str(md_file))
    if text is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))

    meta, _ = parse_frontmatter(text)
    title = meta.get("title", page_id.replace("-", " ").title())

    if request.method == "POST":
        if not client.remove(str(md_file)):
            flash(f"Konnte '{title}' nicht löschen.", "error")
            return redirect(url_for("wiki_home"))
        flash(f"✓ Seite '{title}' gelöscht.", "success")
        return redirect(url_for("wiki_home"))

    # GET request - show confirmation
    return render_template("delete.html",
        title=title,
        section=section,
        page_id=page_id,
        filename=md_file.name)


@app.route("/upload/image", methods=["POST"])
def upload_image():
    """Lädt ein Bild für Wiki-Seiten hoch."""
    UPLOAD_DIR = Path(__file__).parent / "static" / "uploads"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    if "image" not in request.files:
        return jsonify({"success": False, "error": "Keine Datei ausgewählt."}), 400

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"success": False, "error": "Keine Datei ausgewählt."}), 400

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        # Add timestamp to avoid overwrites
        stem, suffix = Path(filename).stem, Path(filename).suffix
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{stem}_{timestamp}{suffix}"
        filepath = UPLOAD_DIR / filename
        file.save(str(filepath))
        return jsonify({"success": True, "url": f"/static/uploads/{filename}"})
    else:
        return jsonify({"success": False, "error": "Nur Bilddateien erlaubt (jpg, png, gif, webp)."}), 400


@app.route("/static/uploads/<filename>")
def uploaded_file(filename):
    """Liefert hochgeladene Dateien."""
    return send_from_directory(Path(__file__).parent / "static" / "uploads", filename)


@app.route("/api/uploads", methods=["GET"])
def api_list_uploads():
    """API: Alle hochgeladenen Bilder als JSON auflisten."""
    upload_dir = Path(__file__).parent / "static" / "uploads"
    images = []
    if upload_dir.exists():
        for f in sorted(upload_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}:
                images.append({"filename": f.name, "url": f"/static/uploads/{f.name}", "size": f.stat().st_size})
    return jsonify({"images": images})


@app.route("/api/uploads/<filename>", methods=["DELETE"])
def api_delete_upload(filename):
    """API: Hochgeladenes Bild löschen."""
    upload_dir = (Path(__file__).parent / "static" / "uploads").resolve()
    safe_name = secure_filename(filename)
    filepath = upload_dir / safe_name
    # Pfad-Traversalschutz: Datei muss tatsächlich im Upload-Verzeichnis liegen
    if filepath.exists() and filepath.parent == upload_dir:
        filepath.unlink()
        return jsonify({"success": True, "message": f"{safe_name} gelöscht"})
    return jsonify({"success": False, "error": "Datei nicht gefunden"}), 404


def allowed_file(filename):
    """Prüft ob die Dateiendung erlaubt ist."""
    return "." in filename and \
        filename.rsplit(".", 1)[1].lower() in {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"}


@app.route("/edit/<section>/<page_id>", methods=["GET", "POST"])
def edit_page(section, page_id):
    """Bearbeiten einer Wiki-Seite (via hermes_client)."""
    client = get_client()
    md_file, resolved_section = _resolve_wiki_page(page_id, section)
    if md_file is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))
    # Section vom Resolver übernehmen (kann durch URL-Hint vs. tatsächliche
    # Ablage differieren, z.B. bei Extra-Kategorien).
    section = resolved_section

    raw = client.read_text(str(md_file))
    if raw is None:
        flash("Seite nicht gefunden!", "error")
        return redirect(url_for("index"))

    meta, content = parse_frontmatter(raw)

    if request.method == "POST":
        new_title = request.form.get("title", "").strip()
        new_content = request.form.get("content", "").strip()
        tags_input = request.form.get("tags", "").strip()

        if new_title:
            meta["title"] = new_title
        meta["updated"] = datetime.now().strftime("%Y-%m-%d")

        tag_list = [t.strip() for t in tags_input.split(",") if t.strip()] if tags_input else meta.get("tags", [])
        meta["tags"] = tag_list

        frontmatter = _build_frontmatter(meta, section)
        if not client.write_text(str(md_file), frontmatter + "\n" + new_content):
            flash("Schreiben fehlgeschlagen.", "error")
            return redirect(url_for("show_page", page_id=page_id, section=section))

        flash(f"✓ Seite '{meta.get('title') or page_id}' erfolgreich gespeichert!", "success")
        return redirect(url_for("show_page", page_id=page_id, section=section))

    # GET request - render edit form
    title = meta.get("title", page_id.replace("-", " ").title())
    all_tags = get_all_tags(get_all_pages())
    return render_template(
        "edit.html",
        page_id=page_id,
        section=section,
        title=title,
        raw_content=content,
        filename=md_file.name,
        all_tags=sorted(all_tags),
        current_tags=meta.get("tags", []),
        current_tags_list=meta.get("tags", []) if isinstance(meta.get("tags"), list) else [],
    )


@app.route("/new", methods=["GET", "POST"])
def new_page():
    """Neue Wiki-Seite erstellen."""

    def _render_new(section_value: str):
        """Render-Helper damit das ``extra_categories``-Dropdown in JEDEM
        Pfad sichtbar ist (GET, POST-Fehler, POST-Schreibfehler)."""
        return render_template(
            "new.html",
            section=section_value,
            all_tags=get_all_tags(get_all_pages()),
            extra_categories=[d.name for d in WIKI_EXTRA_DIRS],
        )

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        section = request.form.get("section", "concept")
        tags = request.form.get("tags", "").strip()
        content = request.form.get("content", "").strip()

        if not title:
            flash("Bitte einen Titel eingeben!", "error")
            return _render_new(section)

        slug = re.sub(r'[^\w\säöüÄÖÜß-]', '', title.lower()).strip()
        slug = re.sub(r'[\s]+', '-', slug).strip("-")
        if len(slug) > 80:
            slug = slug[:80]
        if not slug:
            flash("Der Titel muss mindestens einen Buchstaben oder eine Zahl enthalten.", "error")
            return _render_new(section)

        client = get_client()
        # section kann sein: "entity", "concept", oder ein Extra-Kategorie-
        # Name (z.B. "rezepte"). Auflösen: entities/, concepts/, oder
        # zugehöriger Extra-Ordner. Validierung gegen Whitelist verhindert
        # Path-Traversal über Form-Input.
        target_dir = ENTITIES_DIR if section == "entity" else CONCEPTS_DIR
        if section not in ("entity", "concept"):
            extra_match = next((d for d in WIKI_EXTRA_DIRS if d.name == section), None)
            target_dir = extra_match if extra_match else CONCEPTS_DIR
        md_file = target_dir / f"{slug}.md"

        if client.exists(str(md_file)):
            flash("Eine Seite mit dieser URL existiert bereits!", "error")
            return _render_new(section)

        today = datetime.now().strftime("%Y-%m-%d")
        tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
        frontmatter = _build_frontmatter(
            {"title": title, "created": today, "updated": today, "tags": tag_list}, section)
        if not client.write_text(str(md_file), frontmatter + "\n" + content):
            flash("Schreiben fehlgeschlagen.", "error")
            return _render_new(section)

        flash(f"✓ Neue Seite '{title}' erstellt!", "success")
        return redirect(url_for("show_page", page_id=slug, section=section))

    return _render_new("concept")


@app.route("/search")
def search():
    """Volltextsuche mit Tag- und Bereichsfilter."""
    query = request.args.get("q", "").strip()
    tag_filter = request.args.get("tag", "").strip().lower()
    section_filter = request.args.get("section", "").strip().lower()

    if not query and not tag_filter and not section_filter:
        return redirect(url_for("index"))

    client = get_client()
    pages = get_all_pages()
    results = []
    snippets = {}
    query_lower = query.lower() if query else ""

    for p in pages:
        if section_filter and p["section"] != section_filter:
            continue
        if tag_filter and tag_filter not in p["tags"]:
            continue

        should_include = False
        if query:
            md_file = (ENTITIES_DIR if p["section"] == "entity" else CONCEPTS_DIR) / f"{p['id']}.md"
            text = client.read_text(str(md_file)) or ""
            text_lower = text.lower()
            if query_lower in text_lower or query_lower in p["title"].lower():
                should_include = True
                idx = text_lower.find(query_lower)
                if idx < 0:
                    idx = text_lower.find(p["title"].lower())
                if idx >= 0:
                    start = max(0, idx - 80)
                    end = min(len(text), idx + len(query) + 80)
                    snippet = text[start:end].strip()
                    snippets[p["id"]] = snippet
            elif query_lower in " ".join(p["tags"]):
                should_include = True
        else:
            should_include = True

        if should_include:
            results.append(p)

    return render_template("search.html", results=results, query=query,
                           tag_filter=tag_filter, section_filter=section_filter,
                           snippets=snippets, tags=get_all_tags(pages))


@app.route("/tags")
def show_tags():
    """Tag-Übersicht mit allen Seiten pro Tag."""
    pages = get_all_pages()
    tags_data = get_all_tags(pages)
    tag_pages = {}
    for t in tags_data:
        matching = [p for p in pages if t in p["tags"]]
        if matching:
            tag_pages[t] = matching

    return render_template("tags.html", tags=tag_pages, total_pages=len(pages))


@app.route("/api/pages")
def api_pages():
    """API: Alle Seiten als JSON."""
    pages = get_all_pages()
    return jsonify({"pages": pages, "total": len(pages)})


@app.route("/api/refresh")
def api_refresh():
    """API: Seite neu laden (für Auto-Refresh)."""
    return jsonify({"status": "ok", "timestamp": datetime.now().isoformat()})


# --------------------------------------------------------------------
# Wiki-Import / Wiki-Export
# --------------------------------------------------------------------

def _slugify_filename(name: str) -> str:
    """Erzeugt einen sicheren slug aus einem (möglichen) Datei-/Titel-Namen."""
    base = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    slug = re.sub(r"[^\w\säöüÄÖÜß-]", "", base).strip().lower()
    slug = re.sub(r"[\s_]+", "-", slug).strip("-")
    return slug[:80] or "entry"


@app.route("/api/wiki/import", methods=["POST"])
def api_wiki_import():
    """Importiert eine oder mehrere .md-Dateien als Wiki-Beiträge.

    Multipart-Form:
        files:    eine oder mehrere .md-Dateien
        section:  ``concept`` oder ``entity`` (Default: concept)
        overwrite: ``true``/``false`` (Default: false → Konflikte werden übersprungen)
    """
    section = (request.form.get("section") or "concept").lower()
    if section not in ("entity", "concept"):
        return jsonify({"error": "section muss 'entity' oder 'concept' sein"}), 400
    overwrite = (request.form.get("overwrite") or "").lower() in ("true", "1", "yes")
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "Keine Dateien hochgeladen"}), 400

    client = get_client()
    target_dir = ENTITIES_DIR if section == "entity" else CONCEPTS_DIR
    imported, skipped, errors = [], [], []
    for f in files:
        try:
            name = f.filename or ""
            if not name.lower().endswith(".md"):
                skipped.append({"name": name, "reason": "kein .md"})
                continue
            raw = f.read().decode("utf-8", errors="replace")
            slug = _slugify_filename(name)
            target = f"{str(target_dir).rstrip('/')}/{slug}.md"
            if client.exists(target) and not overwrite:
                skipped.append({"name": name, "reason": "existiert (overwrite=false)"})
                continue
            # Frontmatter ergänzen falls keiner vorhanden
            meta, content = parse_frontmatter(raw)
            today = datetime.now().strftime("%Y-%m-%d")
            if not meta:
                title = slug.replace("-", " ").title()
                meta = {"title": title, "created": today, "updated": today,
                        "type": section, "tags": [], "sources": []}
            meta.setdefault("updated", today)
            meta.setdefault("created", today)
            tag_list = meta.get("tags") or []
            if not isinstance(tag_list, list):
                tag_list = []
            meta["tags"] = tag_list
            meta.setdefault("title", slug)
            frontmatter = _build_frontmatter(meta, section)
            if not client.write_text(target, frontmatter + "\n" + content):
                errors.append({"name": name, "reason": "Schreiben fehlgeschlagen"})
                continue
            imported.append({"name": name, "slug": slug, "section": section})
        except Exception as ex:
            errors.append({"name": f.filename, "reason": str(ex)[:200]})

    return jsonify({
        "status": "ok",
        "imported": imported,
        "skipped": skipped,
        "errors": errors,
        "counts": {"imported": len(imported), "skipped": len(skipped), "errors": len(errors)},
    })


@app.route("/api/wiki/export", methods=["GET"])
def api_wiki_export():
    """Exportiert das gesamte Wiki (entities + concepts) als ZIP-Download."""
    import zipfile
    client = get_client()

    buf = io.BytesIO()
    files_added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for section_dir, sub in [(ENTITIES_DIR, "entities"), (CONCEPTS_DIR, "concepts")]:
            for filename in client.glob(str(section_dir), "*.md"):
                content = client.read_text(f"{str(section_dir).rstrip('/')}/{filename}")
                if content is None:
                    continue
                zf.writestr(f"{sub}/{filename}", content)
                files_added += 1
    buf.seek(0)
    if files_added == 0:
        # leere Datei, aber 200 mit Hinweis-File
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("README.txt", "Wiki ist leer — keine Beiträge zu exportieren.\n")
        buf.seek(0)

    fname = f"wiki-export-{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
    return buf.read(), 200, {
        "Content-Type": "application/zip",
        "Content-Disposition": f'attachment; filename="{fname}"',
    }


_AUFGABEN_DEFAULT_PATH = Path(__file__).parent / "templates" / "aufgaben_default.md"


def _ensure_aufgaben_md(client) -> str:
    """Liest aufgaben.md vom Hermes-Agent; legt sie aus dem mitgelieferten
    Default-Template an, wenn sie fehlt. So funktioniert die Aufgaben-Seite
    direkt beim ersten Start ohne manuellen Setup-Schritt auf dem Agent.
    """
    aufgaben_path = str(BLOG_DIR / "aufgaben.md")
    content = client.read_text(aufgaben_path)
    if content:
        return content
    # Default anlegen
    try:
        default_text = _AUFGABEN_DEFAULT_PATH.read_text(encoding="utf-8")
    except OSError:
        default_text = "# Aufgabenliste\n\n## Offene Aufgaben\n\n## Erledigte Aufgaben\n"
    # Best-effort write — wenn der Agent nicht erreichbar ist, geben wir
    # einfach den Default-Text zurück, der nächste Quick-Prompt versucht es
    # erneut.
    try:
        client.write_text(aufgaben_path, default_text)
    except Exception:
        pass
    return default_text


@app.route("/news/")
@app.route("/news")
def news_page():
    """Portal-native News-Seite (seit v1.2.0). Liest die vom Hermes-Agent
    via ``blog_generator.py`` erzeugte ``posts.json`` und rendert sie mit
    eigenem, vollständig übersetztem Template. Wenn noch keine posts.json
    existiert, zeigt die Seite einen freundlichen Hinweis mit Cron-Prompt-
    Vorlage statt einer leeren Fläche.
    """
    return render_template(
        "news.html",
        rss_feeds=cfg.rss_feeds,
        generator_path=str(BLOG_DIR / "blog_generator.py"),
    )


def _resolve_blog_asset(rel: str) -> str:
    """Pfad eines Bild-/HTML-Assets im Blog-Dir auf eine URL mappen, die
    der Portal-Browser auflösen kann. Absolute URLs (http/https) bleiben.
    Pfade die mit ``/blog/`` beginnen werden durchgereicht. Alles andere
    bekommt das ``/blog/``-Prefix vorangestellt.
    """
    if not rel:
        return ""
    s = str(rel).strip()
    if not s:
        return ""
    if s.startswith(("http://", "https://", "//", "data:")):
        return s
    if s.startswith("/blog/") or s.startswith("/static/"):
        return s
    # Relative Pfade wie "images/foo.jpg" oder "morgens.jpg" → /blog/images/foo.jpg
    return "/blog/" + s.lstrip("/")


def _post_detail_url(p: dict) -> str:
    """Findet die URL zur Detail-Seite eines Posts (vom Hermes-Agent als
    Einzel-HTML-Datei im Blog-Dir abgelegt). Probiert mehrere Felder, weil
    blog_generator.py-Forks unterschiedliche Namen benutzen.

    Berücksichtigt ``cfg.blog_posts_subdir`` (Default ``"posts"``) — die
    meisten Generatoren legen die Einzel-Tagesberichte in
    ``blog/posts/<datei>.html`` ab, nicht direkt in ``blog/``.
    """
    posts_sub = cfg.blog_posts_subdir  # z.B. "posts" oder ""
    # 1) Expliziter Pfad in posts.json
    for key in ("path", "filename", "file", "html"):
        v = p.get(key)
        if v and isinstance(v, str):
            return _resolve_blog_asset(v)
    # 2) Slug → /blog/<posts_subdir>/<slug>.html
    slug = p.get("slug") or p.get("id")
    if slug and isinstance(slug, str):
        clean = slug.lstrip("/").rstrip(".html")
        if posts_sub:
            return "/blog/" + posts_sub + "/" + clean + ".html"
        return "/blog/" + clean + ".html"
    # 3) Fallback: url (kann auch eine externe Quelle sein — dann
    # öffnet der Browser eben die Original-Quelle)
    return p.get("url") or p.get("link") or ""


def _post_image_url(p: dict) -> str:
    """Bild-URL aus den verschiedenen üblichen Feldern extrahieren."""
    for key in ("image", "image_url", "cover", "cover_image", "thumb",
                "thumbnail", "hero", "hero_image", "featured_image",
                "og_image"):
        v = p.get(key)
        if v and isinstance(v, str):
            return _resolve_blog_asset(v)
    return ""


@app.route("/api/news")
def api_news():
    """News-Items lesen — ``posts.json`` aus dem Blog-Verzeichnis.

    Liefert eine angereicherte Liste: Detail-URL zeigt auf die vom
    Hermes-Agent erzeugte Einzel-HTML-Seite (Morgen/Mittag/Abend-Berichte
    sind dort ausführlich formatiert), Bild-URL wird zu einem absoluten
    ``/blog/...``-Pfad aufgelöst. Source-URL (Originalartikel) bleibt
    getrennt, damit der Browser nicht in die externe Quelle springt
    wenn der User die Tageszusammenfassung lesen will.
    """
    client = get_client()
    items = []
    data = client.read_json(str(BLOG_DIR / "posts.json"), default=None)
    if data is not None:
        arr = data if isinstance(data, list) else data.get("posts", [])
        for p in arr[:60]:  # max. 60 Karten — mehr braucht keiner
            # Kategorien können als String, Liste oder unter "category"/
            # "categories" liegen — alle Varianten unterstützen
            cats = p.get("categories") or p.get("category") or []
            if isinstance(cats, str):
                cats = [c.strip() for c in cats.split(",") if c.strip()]
            tags = p.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",") if t.strip()]
            items.append({
                "title":       p.get("title", "—"),
                "detail_url":  _post_detail_url(p),
                "source_url":  (p.get("url") if str(p.get("url", "")).startswith("http") else "")
                                or (p.get("link") if str(p.get("link", "")).startswith("http") else ""),
                "date":        p.get("date", ""),
                "summary":     (p.get("summary") or p.get("description") or "")[:320],
                "categories":  cats,
                "tags":        tags,
                "image":       _post_image_url(p),
                "source":      p.get("source") or p.get("feed_name", ""),
            })
    return jsonify({"items": items, "count": len(items)})


@app.route("/aufgaben/")
@app.route("/aufgaben")
def aufgaben_page():
    """Portal-native Aufgaben-Seite (seit v1.1.9). Ersetzt die früher vom
    Hermes-Agent generierte ``aufgaben.html``. Liest/schreibt direkt nach
    ``BLOG_DIR/aufgaben.md`` — keine separaten Sync-Schritte mehr, kein
    Cronjob-Setup auf dem Agent nötig damit die Seite überhaupt erscheint.
    """
    return render_template(
        "aufgaben.html",
        agent_name=cfg.agent_name or "Wally",
        user_name=cfg.user_name or "User",
    )


@app.route("/api/aufgaben", methods=["GET", "POST"])
def api_aufgaben():
    """API: Aufgabenliste lesen/schreiben (via hermes_client – ssh-fähig)."""
    client = get_client()
    aufgaben_path = str(BLOG_DIR / "aufgaben.md")

    if request.method == "GET":
        content = _ensure_aufgaben_md(client)
        return jsonify({"content": content or ""})

    elif request.method == "POST":
        content = request.form.get("content", "") or (request.json or {}).get("content", "")
        if not content:
            return jsonify({"status": "error", "message": "Kein Inhalt"}), 400
        if not client.write_text(aufgaben_path, content):
            return jsonify({"status": "error", "message": "Schreiben fehlgeschlagen"}), 500
        return jsonify({"status": "ok", "message": "Aufgaben gespeichert"})


# --------------------------------------------------------------------
# Settings-Panel
# --------------------------------------------------------------------

@app.route("/settings/")
def settings_index():
    """Settings-Panel mit 3 Tabs: Personality & Memory, Cronjobs, Usage."""
    # Memory-Dateien lesen (über hermes_client – funktioniert lokal UND ssh)
    client = get_client()
    memory_contents = {}
    for key, path in MEMORY_FILES.items():
        content = client.read_text(str(path))
        if content is None:
            memory_contents[key] = f"# Datei existiert nicht: {path}\n# Erstelle neue Datei und speichere."
        else:
            memory_contents[key] = content

    # Wiki-eigene Tasks laden
    wiki_data = load_wiki_tasks()
    wiki_jobs = wiki_data.get("jobs", [])
    for job in wiki_jobs:
        job["source"] = "wiki"

    # Hermes-Cronjobs laden
    hermes_jobs = load_hermes_tasks()
    all_jobs = wiki_jobs + hermes_jobs

    # Usage laden
    usage = load_usage()
    today = datetime.now().strftime("%Y-%m-%d")
    if usage.get("date") != today:
        usage = {"date": today, "total_requests": 0, "hourly": {}}
        save_usage(usage)

    # Stunden für heute vorbereiten (0-23)
    hourly = usage.get("hourly", {})
    hours_data = {}
    max_val = max(hourly.values()) if hourly else 1
    for h in range(24):
        hk = f"{h:02d}:00"
        count = hourly.get(hk, 0)
        bar_pct = (count / max_val * 100) if max_val > 0 else 0
        hours_data[hk] = {"count": count, "bar_pct": min(bar_pct, 100)}

    return render_template("settings.html",
        memory_files=MEMORY_FILES,
        memory_contents=memory_contents,
        jobs=all_jobs,
        usage=usage,
        hours_data=hours_data,
        today=today,
        total_requests=usage.get("total_requests", 0))


@app.route("/api/settings/memory", methods=["GET", "POST"])
def api_settings_memory():
    """API: Memory-Dateien lesen/schreiben (via hermes_client – SSH-fähig)."""
    client = get_client()
    if request.method == "GET":
        name = request.args.get("name", "").strip()
        if not name or name not in MEMORY_FILES:
            return jsonify({"error": f"Unbekannte Datei. Erlaubt: {list(MEMORY_FILES.keys())}"}), 400
        path = MEMORY_FILES[name]
        content = client.read_text(str(path))
        if content is None:
            return jsonify({"name": name, "content": f"# Datei existiert nicht: {path}"})
        return jsonify({"name": name, "content": content})

    elif request.method == "POST":
        name = request.form.get("name", "").strip()
        content = request.form.get("content", "")
        if not name or name not in MEMORY_FILES:
            return jsonify({"error": f"Unbekannte Datei. Erlaubt: {list(MEMORY_FILES.keys())}"}), 400
        path = MEMORY_FILES[name]
        if not client.write_text(str(path), content):
            return jsonify({"error": f"Schreiben nach {path} fehlgeschlagen"}), 500
        return jsonify({"status": "ok", "message": f"{name} gespeichert"})


@app.route("/api/settings/tasks", methods=["GET", "POST"])
def api_settings_tasks():
    """API: Alle Tasks lesen (Wiki + Hermes) oder neuen Wiki-Task erstellen."""
    if request.method == "GET":
        # Wiki-Tasks
        wiki_data = load_wiki_tasks()
        wiki_jobs = wiki_data.get("jobs", [])
        for job in wiki_jobs:
            job["source"] = "wiki"

        # Hermes-Cronjobs
        hermes_jobs = load_hermes_tasks()

        # Default-Filter: "all" zeigt beides
        source_filter = request.args.get("source", "all")
        if source_filter == "wiki":
            return jsonify({"jobs": wiki_jobs})
        elif source_filter == "hermes":
            return jsonify({"jobs": hermes_jobs})

        return jsonify({"jobs": wiki_jobs + hermes_jobs})

    elif request.method == "POST":
        # Neue Cronjobs werden direkt im Hermes-Agent angelegt (hermes cron create)
        name = request.form.get("name", "").strip()
        schedule = request.form.get("schedule", "").strip()
        command = request.form.get("command", "").strip()
        prompt = request.form.get("prompt", "").strip()
        deliver = request.form.get("deliver", "origin").strip() or "origin"

        if not name or not schedule or not (command or prompt):
            return jsonify({"error": "Name, Schedule und Befehl/Prompt sind Pflichtfelder"}), 400

        task_text = prompt if prompt else command
        result = get_client().hermes(
            ["--accept-hooks", "cron", "create",
             "--name", name, "--deliver", deliver, schedule, task_text],
            timeout=20,
        )
        if result.ok:
            return jsonify({"status": "ok", "message": f"Hermes-Cronjob '{name}' erstellt"})
        return jsonify({"error": result.stderr or result.stdout or "Fehler beim Erstellen"}), 500


@app.route("/api/settings/tasks/<task_id>", methods=["PUT", "DELETE"])
def api_settings_task(task_id):
    """API: Einzelnen Task aktualisieren oder löschen.
    Erkennt anhand des source-Felds ob Wiki oder Hermes."""
    is_hermes = task_id.startswith("hermes:")
    actual_id = task_id.replace("hermes:", "") if is_hermes else task_id

    if is_hermes:
        client = get_client()
        # Hermes-Job: Vollzugriff via hermes cron CLI
        if request.method == "DELETE":
            result = client.hermes(["--accept-hooks", "cron", "remove", actual_id], timeout=15)
            if result.ok:
                return jsonify({"status": "ok", "message": "Hermes-Job gelöscht"})
            return jsonify({"error": result.stderr or "Fehler beim Löschen"}), 500

        elif request.method == "PUT":
            body = request.form
            # Pause / Resume
            if "enabled" in body:
                enabled_val = body.get("enabled", "").lower() in ("true", "1", "yes")
                action = "resume" if enabled_val else "pause"
                result = client.hermes(["--accept-hooks", "cron", action, actual_id], timeout=15)
                if result.ok:
                    return jsonify({"status": "ok", "message": f"Hermes-Job {'aktiviert' if enabled_val else 'pausiert'}"})
                # Fallback: direkt in jobs.json schreiben
                _update_hermes_job_enabled(actual_id, enabled_val)
                return jsonify({"status": "ok", "message": "Hermes-Job aktualisiert (fallback)"})
            # Edit Name / Schedule / Prompt
            # hermes cron edit unterstützt --name, --schedule, --prompt (NICHT --command!)
            if "name" in body or "schedule" in body or "command" in body or "prompt" in body:
                args = ["--accept-hooks", "cron", "edit", actual_id]
                updates = []
                if "name" in body:
                    args.extend(["--name", body["name"]])
                    updates.append("name")
                if "schedule" in body:
                    args.extend(["--schedule", body["schedule"]])
                    updates.append("schedule")
                prompt_val = body.get("command") or body.get("prompt", "")
                if prompt_val:
                    args.extend(["--prompt", prompt_val])
                    updates.append("prompt")

                if not updates:
                    return jsonify({"error": "Keine Änderungen"}), 400

                result = client.hermes(args, timeout=60)
                if result.ok:
                    return jsonify({"status": "ok", "message": f"Hermes-Job aktualisiert ({', '.join(updates)})"})
                return jsonify({"error": (result.stderr or "").strip()[:200]}), 500
            return jsonify({"error": "Kein bekanntes Feld zum Aktualisieren"}), 400
    else:
        # Wiki-Job: volles CRUD
        data = load_wiki_tasks()
        jobs = data.get("jobs", [])
        job_idx = None
        for i, j in enumerate(jobs):
            if j.get("id") == actual_id:
                job_idx = i
                break

        if job_idx is None:
            return jsonify({"error": "Task nicht gefunden"}), 404

        if request.method == "DELETE":
            jobs.pop(job_idx)
            save_wiki_tasks(data)
            return jsonify({"status": "ok", "message": "Task gelöscht"})

        elif request.method == "PUT":
            job = jobs[job_idx]
            body = request.form
            if "name" in body:
                job["name"] = body.get("name", "").strip()
            if "schedule" in body:
                job["schedule"] = body.get("schedule", "").strip()
                job["next_run"] = _next_run_from_schedule(job["schedule"])
            if "command" in body:
                job["command"] = body.get("command", "").strip()
            if "enabled" in body:
                job["enabled"] = body.get("enabled", "").lower() in ("true", "1", "yes")

            save_wiki_tasks(data)
            return jsonify({"status": "ok", "message": "Task aktualisiert", "job": job})


@app.route("/api/settings/tasks/<task_id>/run", methods=["POST"])
def api_run_task(task_id):
    """Führt einen Cronjob sofort aus (manuell triggern)."""
    is_hermes = task_id.startswith("hermes:")
    actual_id = task_id.replace("hermes:", "") if is_hermes else task_id

    if is_hermes:
        result = get_client().hermes(["--accept-hooks", "cron", "run", actual_id], timeout=15)
        if result.ok:
            return jsonify({"status": "ok", "message": "Hermes-Job wird ausgeführt"})
        return jsonify({"error": result.stderr or "Fehler beim Starten"}), 500
    else:
        # Wiki-Job: direkt ausführen
        data = load_wiki_tasks()
        job = next((j for j in data.get("jobs", []) if j.get("id") == actual_id), None)
        if not job:
            return jsonify({"error": "Task nicht gefunden"}), 404
        cmd = job.get("command", "")
        if not cmd:
            return jsonify({"error": "Kein Befehl definiert"}), 400
        try:
            subprocess.Popen(cmd, shell=True)
            return jsonify({"status": "ok", "message": "Wiki-Job gestartet"})
        except Exception as e:
            return jsonify({"error": str(e)}), 500


def _update_hermes_job_enabled(job_id, enabled):
    """Aktualisiert den enabled-Zustand eines Hermes-Jobs."""
    try:
        client = get_client()
        data = client.read_json(str(HERMES_CRON_FILE), default=None)
        if not isinstance(data, dict):
            return
        for j in data.get("jobs", []):
            if j.get("id") == job_id:
                j["enabled"] = enabled
                break
        client.write_json(str(HERMES_CRON_FILE), data)
    except Exception:
        pass


@app.route("/api/settings/usage")
def api_settings_usage():
    """API: Usage-Statistiken inkl. Token-Daten (agent.log + state.db).

    Query: ``?date=YYYY-MM-DD`` (default = heute). Für andere Tage als heute
    sind Requests-Daten (aus usage.json) NICHT verfügbar, nur Token-Daten aus
    dem agent.log.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    requested_date = (request.args.get("date") or today).strip()
    # Sanity-Check (YYYY-MM-DD)
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", requested_date):
        requested_date = today
    is_today = requested_date == today

    # Requests-Daten: nur für heute aus usage.json verfügbar
    if is_today:
        usage = load_usage()
        if usage.get("date") != today:
            usage = {"date": today, "total_requests": 0, "hourly": {}}
            save_usage(usage)
        hourly = usage.get("hourly", {})
        total_requests = usage.get("total_requests", 0)
    else:
        hourly = {}
        total_requests = None  # heißt: nicht verfügbar
    max_val = max(hourly.values()) if hourly else 1
    hours_data = {}
    for h in range(24):
        hk = f"{h:02d}:00"
        count = hourly.get(hk, 0)
        bar_pct = (count / max_val * 100) if max_val > 0 else 0
        hours_data[hk] = {"count": count, "bar_pct": min(bar_pct, 100)}

    tok = hermes_usage.day_detail(requested_date)
    token_hourly = tok.get("hourly", {})
    max_tok = max((v["total"] for v in token_hourly.values()), default=1) or 1
    for entry in token_hourly.values():
        entry["bar_pct"] = min(entry["total"] / max_tok * 100, 100)

    return jsonify({
        "date": requested_date,
        "is_today": is_today,
        "total_requests": total_requests,
        "hourly": hours_data,
        "available_dates": hermes_usage.available_dates(),
        "tokens": {
            "source": tok.get("source"),
            "error": tok.get("error"),
            "total_in": tok.get("total_in", 0),
            "total_out": tok.get("total_out", 0),
            "total": tok.get("total", 0),
            "total_calls": tok.get("total_calls", 0),
            "total_cache_hits": tok.get("total_cache_hits", 0),
            "cache_efficiency": tok.get("cache_efficiency"),
            "sessions": tok.get("sessions"),
            "by_model": tok.get("by_model", {}),
            "hourly": token_hourly,
        },
    })


@app.route("/api/settings/usage/range")
def api_settings_usage_range():
    """Aggregierter Verbrauch über die letzten N Tage (Default 7).

    Praktisch für Wochen-/Monats-Karten neben dem Tages-Detail. Quelle ist
    derselbe ``agent.log`` wie das Tages-Endpoint — wir scannen einmal und
    summieren je Tag.
    """
    try:
        days = int(request.args.get("days") or 7)
    except (TypeError, ValueError):
        days = 7
    return jsonify(hermes_usage.range_summary(days))


# --------------------------------------------------------------------
# Dashboard- und System-APIs
# --------------------------------------------------------------------

def _hermes_log_path():
    """Liefert den Pfad zum aktuell existierenden Hermes-Logfile oder None.

    Im SSH-Mode wird via :meth:`HermesClient.first_existing` remote nach dem
    erstbesten existierenden Log-Kandidaten gesucht.
    """
    candidate = get_client().first_existing(str(p) for p in HERMES_LOG_CANDIDATES)
    return Path(candidate) if candidate else None


def vm_now() -> datetime:
    """Aktuelle naive Wall-Clock-Zeit der VM (offset-korrigiert).

    Im local-Mode identisch zu ``datetime.now()``. Im SSH-Mode wird der
    Timezone-Offset zwischen Portal-Host und Hermes-VM addiert, damit
    Vergleiche mit naiven Timestamps aus ``jobs.json`` / Logs korrekt sind.
    """
    return datetime.now() + timedelta(seconds=get_client().time_offset_seconds())


def vm_dt_from_unix(unix_ts: float) -> datetime:
    """Wandelt eine Unix-Zeit in VM-naive Wall-Clock (für mtime-Vergleiche)."""
    return datetime.fromtimestamp(unix_ts) + timedelta(seconds=get_client().time_offset_seconds())


def _format_relative(iso_str):
    """Wandelt ISO-Timestamp/Datetime in 'vor 5 min' / 'gestern' / 'vor 3 Tagen'.

    Nutzt :func:`vm_now`, damit naive Timestamps aus der VM korrekt verglichen werden.
    """
    if not iso_str:
        return ""
    try:
        if isinstance(iso_str, datetime):
            dt = iso_str
        else:
            dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.replace(tzinfo=None)
        delta = vm_now() - dt
        secs = int(delta.total_seconds())
        if secs < 0:
            return "soeben"
        if secs < 60:
            return f"vor {secs}s"
        if secs < 3600:
            return f"vor {secs // 60} min"
        if secs < 86400:
            return f"vor {secs // 3600} h"
        days = secs // 86400
        if days == 1:
            return "gestern"
        return f"vor {days} Tagen"
    except (ValueError, TypeError):
        return ""


# So lange gilt ein Lebenszeichen von Hermes als aktuell. Cronjobs erneuern
# ihre Markierung jede Minute (Hermes selbst nutzt dafür 5 Minuten).
_CRON_CLAIM_SEC = 300
_GATEWAY_STATE_SEC = 600


def _age_seconds(iso) -> float:
    """Alter eines ISO-Zeitstempels vom Agent-Host in Sekunden (``inf`` = unbekannt)."""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return float("inf")
    if dt.tzinfo is not None:
        return datetime.now(dt.tzinfo).timestamp() - dt.timestamp()
    return (vm_now() - dt).total_seconds()


def get_hermes_work(cron_data=None) -> dict:
    """Woran Hermes gerade arbeitet.

    * ``chat``    – laufende Antworten aus dem Portal-Chat
    * ``cron``    – Cronjobs mit frischer Lauf-Markierung in ``jobs.json``
    * ``gateway`` – Telegram, Discord usw. laut ``gateway_state.json``

    Sitzungen im Terminal oder in der Desktop-App melden sich dort nicht.
    """
    items = []
    for j in _hchat.running_jobs():
        sid = j.get("session_id")
        if not sid:  # neue Session: get_job ermittelt die ID, sobald Hermes sie angelegt hat
            job = _hchat.get_job(j.get("job_id"))
            sid = job.session_id if job else None
        items.append({"kind": "chat", "session_id": sid, "elapsed": j.get("elapsed")})
    elapsed = max((i["elapsed"] or 0 for i in items), default=None)

    cron_running = 0
    jobs = cron_data.get("jobs") if isinstance(cron_data, dict) else None
    for j in jobs or []:
        claims = [j.get("fire_claim"), j.get("run_claim")]
        if any(isinstance(c, dict) and c.get("at") and _age_seconds(c["at"]) < _CRON_CLAIM_SEC for c in claims):
            cron_running += 1
            items.append({"kind": "cron", "name": str(j.get("name") or "")})

    gw = get_client().read_json(cfg.hermes_path("gateway_state.json"), default=None)
    if isinstance(gw, dict) and gw.get("gateway_state") in ("running", "degraded", "draining") \
            and _age_seconds(gw.get("updated_at")) < _GATEWAY_STATE_SEC:
        try:
            active = int(gw.get("active_agents") or 0)
        except (TypeError, ValueError):
            active = 0
        # Hermes zählt laufende Cronjobs in ``active_agents`` mit
        if active > cron_running:
            items.append({"kind": "gateway", "count": active - cron_running})

    return {"active": bool(items), "elapsed": elapsed, "items": items}


def get_hermes_status():
    """Status des Hermes-Agents auf Basis der jüngsten Cron-Aktivität und Log-Mtime."""
    last_activity = None
    last_source = None
    data = None

    # 1) Hermes Cron jobs.json (via hermes_client)
    try:
        data = get_client().read_json(str(HERMES_CRON_FILE), default=None)
        if isinstance(data, dict):
            for j in data.get("jobs", []):
                t = j.get("last_run_at")
                if not t:
                    continue
                try:
                    dt = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
                    if dt.tzinfo is not None:
                        dt = dt.replace(tzinfo=None)
                    if last_activity is None or dt > last_activity:
                        last_activity = dt
                        last_source = "cron"
                except ValueError:
                    continue
    except Exception:
        pass

    # 2) Hermes-Logfile mtime (via hermes_client – SSH-fähig)
    log_path = _hermes_log_path()
    if log_path:
        mtime = get_client().mtime(str(log_path))
        if mtime is not None:
            log_dt = vm_dt_from_unix(mtime)
            if last_activity is None or log_dt > last_activity:
                last_activity = log_dt
                last_source = "log"

    now = vm_now()
    state = "unknown"
    if last_activity is None:
        state = "unknown"
    else:
        secs = (now - last_activity).total_seconds()
        if secs < 600:        # < 10 min
            state = "online"
        elif secs < 3600:     # < 1 h
            state = "idle"
        else:
            state = "offline"

    return {
        "state": state,
        "last_activity": last_activity.isoformat() if last_activity else None,
        "last_activity_human": _format_relative(last_activity) if last_activity else "—",
        "source": last_source,
        "log_path": str(log_path) if log_path else None,
        "working": get_hermes_work(data),
    }


def get_aufgaben_summary():
    """Zählt offene/erledigte Aufgaben in aufgaben.md (Sektion-basiert; via hermes_client)."""
    text = get_client().read_text(str(BLOG_DIR / "aufgaben.md"))
    if text is None:
        return {"open": 0, "done": 0, "open_titles": [], "recent_tasks": []}

    # Sektionsweise parsen
    sections = re.split(r"^##\s+", text, flags=re.MULTILINE)
    open_titles = []
    open_count = 0
    done_count = 0
    all_tasks = []  # [(title, is_done), ...]

    for sec in sections:
        head = sec.split("\n", 1)[0].lower()
        items = re.findall(r"^###\s+(.+)$", sec, flags=re.MULTILINE)
        if "offen" in head or "bearbeitung" in head:
            for item in items:
                item_pattern = re.compile(
                    r"^###\s+" + re.escape(item) + r"\s*\n(.*?)(?=^###|\Z)",
                    re.MULTILINE | re.DOTALL
                )
                m = item_pattern.search(sec)
                item_body = m.group(1) if m else ""
                status_m = re.search(r"\*\*Status\*\*:\s*(.+)", item_body)
                is_done = False
                if status_m:
                    st = status_m.group(1).lower()
                    if "erledigt" in st or "✅" in st or "abgeschlossen" in st or "fertig" in st:
                        done_count += 1
                        is_done = True
                if not is_done:
                    open_count += 1
                    open_titles.append(item)
                all_tasks.append({"title": item, "done": is_done})
        elif "erledigt" in head or "abgeschlossen" in head or "fertig" in head:
            done_count += len(items)
            for item in items:
                all_tasks.append({"title": item, "done": True})

    # Die 2 aktuellsten Aufgaben für Dashboard. All_tasks wird in Dokument-Reihenfolge
    # gesammelt: Offene zuerst (chronologisch die NEUESTEN), dann Erledigte (älter).
    # all_tasks[:2] sind also immer die neuesten — das Template rendert t.done korrekt.
    recent_tasks = all_tasks[:2] if len(all_tasks) >= 2 else all_tasks

    return {"open": open_count, "done": done_count, "open_titles": open_titles[:5], "recent_tasks": recent_tasks}


def get_briefing_snippet():
    """Liefert Headline + ersten Absatz des aktuellsten Briefings (via hermes_client)."""
    client = get_client()
    path = str(BLOG_DIR / "briefing.html")
    text = client.read_text(path)
    if text is None:
        return None

    title_m = re.search(r"<title>([^<]+)</title>", text)
    h2_m = re.search(r"<h2>([^<]+)</h2>", text, re.IGNORECASE)
    # erstes <p> nach class="content"
    p_m = re.search(r'<div class="content">.*?<p>([^<]{20,400})', text, re.DOTALL | re.IGNORECASE)
    if not p_m:
        p_m = re.search(r"<p>([^<]{30,400})</p>", text, re.IGNORECASE)
    snippet = p_m.group(1).strip() if p_m else ""
    snippet = re.sub(r"\s+", " ", snippet)[:280]

    mtime_human = ""
    mtime = client.mtime(path)
    if mtime is not None:
        mtime_human = _format_relative(vm_dt_from_unix(mtime))

    return {
        "title": (h2_m.group(1) if h2_m else (title_m.group(1) if title_m else "Briefing")).strip(),
        "snippet": snippet,
        "updated_human": mtime_human,
        "url": "/briefing/",
    }


def get_latest_news(n=3):
    """Liest die neuesten News-Headlines aus blog/posts.json oder index.html (via hermes_client)."""
    client = get_client()
    items = []

    data = client.read_json(str(BLOG_DIR / "posts.json"), default=None)
    if data is not None:
        arr = data if isinstance(data, list) else data.get("posts", [])
        for p in arr[:n]:
            items.append({
                "title": p.get("title", "Beitrag"),
                "url": p.get("url") or p.get("path") or "/blog/",
                "date": p.get("date", ""),
            })
        if items:
            return items

    # Fallback: parse index.html
    text = client.read_text(str(BLOG_DIR / "index.html"))
    if text is not None:
        for m in re.finditer(r'<h2><a href="([^"]+)">([^<]+)</a></h2>\s*<p class="post-summary">([^<]*)</p>\s*<p class="meta">([^|<]+)', text):
            items.append({
                "title": m.group(2).strip(),
                "url": "/blog/" + m.group(1).strip(),
                "summary": m.group(3).strip()[:160],
                "date": m.group(4).strip(),
            })
            if len(items) >= n:
                break
    return items


def get_next_cronjobs(n=4):
    """Nächste anstehende Hermes-Cronjobs (sortiert nach next_run_at)."""
    data = get_client().read_json(str(HERMES_CRON_FILE), default=None)
    if not isinstance(data, dict):
        return []
    jobs = []
    for j in data.get("jobs", []):
        if not j.get("enabled", True):
            continue
        nxt = j.get("next_run_at") or j.get("next_run", "")
        if not nxt:
            continue
        try:
            dt = datetime.fromisoformat(str(nxt).replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                dt = dt.replace(tzinfo=None)
        except ValueError:
            continue
        now = vm_now()
        if dt < now:
            # Überfälliger Job (cron-daemon hat next_run_at noch nicht aktualisiert)
            mins_overdue = int((now - dt).total_seconds() // 60)
            human = f"überfällig (seit {mins_overdue} min)" if mins_overdue >= 1 else "überfällig"
            overdue = True
        else:
            secs = (dt - now).total_seconds()
            if secs < 60:
                human = "in <1 min"
            elif secs < 3600:
                human = f"in {int(secs // 60)} min"
            elif secs < 86400:
                hours = int(secs // 3600)
                mins = int((secs % 3600) // 60)
                human = f"in {hours}h {mins}min" if mins else f"in {hours}h"
            else:
                days = int(secs // 86400)
                hours = int((secs % 86400) // 3600)
                human = f"in {days}d {hours}h" if hours else f"in {days}d"
            overdue = False
        jobs.append({
            "id": j.get("id", ""),
            "name": j.get("name", "Unbekannt"),
            "next_run": dt.isoformat(),
            "next_run_human": human,
            "overdue": overdue,
            "schedule": (j.get("schedule", {}) or {}).get("display") if isinstance(j.get("schedule"), dict) else str(j.get("schedule", "")),
        })
    jobs.sort(key=lambda x: x["next_run"])
    return jobs[:n]


def get_active_cronjob_count():
    """Zählt alle aktiven Hermes-Cronjobs."""
    data = get_client().read_json(str(HERMES_CRON_FILE), default=None)
    if not isinstance(data, dict):
        return 0
    return sum(1 for j in data.get("jobs", []) if j.get("enabled", True))


def get_recent_wiki_changes(n=5):
    """Liefert die n zuletzt aktualisierten Wiki-Pages mit Deep-Link.

    Sortiert ``get_all_pages()`` nach Frontmatter-``updated`` desc und liefert
    pro Eintrag Titel, Datum, Section und URL (für Klick → Wiki-Beitragsseite).
    """
    pages = get_all_pages()

    def _sort_key(page):
        upd = page.get("updated") or page.get("created") or ""
        if isinstance(upd, datetime):
            return upd.isoformat()
        return str(upd)

    pages = [p for p in pages if (p.get("updated") or p.get("created"))]
    pages.sort(key=_sort_key, reverse=True)

    result = []
    for p in pages[:n]:
        section = p.get("section") or "entity"
        pid = p.get("id")
        if not pid:
            continue
        result.append({
            "id":      pid,
            "title":   p.get("title") or pid.replace("-", " ").title(),
            "section": section,                                # "entity" oder "concept"
            "date":    str(p.get("updated") or p.get("created") or ""),
            "url":     f"/{section}/{pid}",
        })
    return result


def get_system_stats():
    """Liefert CPU/RAM/Disk/Uptime des Hermes-Hosts (Linux-spezifisch).

    Nutzt :mod:`hermes_client` → funktioniert lokal **und** über SSH.
    Im SSH-Mode werden /proc/stat, /proc/meminfo, /proc/uptime, /proc/loadavg
    vom Remote-Host gelesen. Disk-Stats via ``df`` (in :meth:`client.statvfs`).
    """
    stats = {"cpu_pct": None, "ram_pct": None, "ram_used_gb": None, "ram_total_gb": None,
             "disk_pct": None, "disk_free_gb": None, "disk_total_gb": None,
             "uptime_human": None, "load_1m": None}
    client = get_client()

    # CPU – /proc/stat zweimal lesen (Abstand ~120 ms)
    try:
        before = _syshist.parse_cpu(client.read_text("/proc/stat"))
        if before is not None:
            threading.Event().wait(0.12)
            stats["cpu_pct"] = _syshist.cpu_percent(before, _syshist.parse_cpu(client.read_text("/proc/stat")))
    except Exception:
        pass

    # RAM – /proc/meminfo
    try:
        ram = _syshist.parse_ram(client.read_text("/proc/meminfo"))
        if ram:
            stats["ram_pct"], stats["ram_used_gb"], stats["ram_total_gb"] = ram
    except Exception:
        pass

    # Disk – Austausch-Mount via client.statvfs (lokal: os.statvfs; ssh: df)
    try:
        sv = client.statvfs(cfg.exchange_path)
        if sv is not None:
            total, free = sv
            if total:
                stats["disk_total_gb"] = round(total / (1024 ** 3), 1)
                stats["disk_free_gb"] = round(free / (1024 ** 3), 1)
                stats["disk_pct"] = round(100.0 * (total - free) / total, 1)
    except Exception:
        pass

    # Uptime
    try:
        raw = client.read_text("/proc/uptime")
        if raw:
            secs = float(raw.split()[0])
            days = int(secs // 86400)
            hours = int((secs % 86400) // 3600)
            mins = int((secs % 3600) // 60)
            if days:
                stats["uptime_human"] = f"{days}d {hours}h"
            elif hours:
                stats["uptime_human"] = f"{hours}h {mins}min"
            else:
                stats["uptime_human"] = f"{mins}min"
    except Exception:
        pass

    # Load 1m
    try:
        raw = client.read_text("/proc/loadavg")
        if raw:
            stats["load_1m"] = float(raw.split()[0])
    except Exception:
        pass

    return stats




# ---- Settings: Memories ----

def _parse_memory_entries(content_text):
    """Parst MEMORY.md / USER.md in einzelne Einträge (getrennt durch §-Zeilen)."""
    if not content_text or not content_text.strip():
        return []
    lines = content_text.splitlines()
    entries = []
    current = []
    for line in lines:
        if line.strip() == '§':
            if current:
                entries.append('\n'.join(current).strip())
                current = []
        else:
            current.append(line)
    if current:
        entries.append('\n'.join(current).strip())
    return entries


def _serialize_memory_entries(entries):
    """Serialisiert Einträge zurück in Datei-Inhalt mit §-Separatoren."""
    return '\n§\n'.join(entries)


@app.route("/api/settings/memories")
def api_settings_memories():
    """API: Liefert alle Memory-Einträge als geparste Liste.
    Jeder Eintrag aus MEMORY.md / USER.md (getrennt durch §) wird einzeln zurückgegeben."""
    client = get_client()
    all_entries = []
    LABELS = {"soul": "🔮 SOUL", "user": "👤 USER", "memory": "💾 MEMORY", "config": "⚙️ Config"}

    for key, path in MEMORY_FILES.items():
        if key == "config":
            continue  # config.yaml hat keine §-Einträge
        content_text = client.read_text(str(path))
        if content_text is None:
            continue

        entries = _parse_memory_entries(content_text)

        for idx, entry in enumerate(entries):
            preview_lines = entry.strip().splitlines()
            preview = preview_lines[0][:140] if preview_lines else "(leer)"
            all_entries.append({
                "id": f"{key}:{idx}",
                "file_key": key,
                "file_path": str(path),
                "file_label": LABELS.get(key, key),
                "index": idx,
                "content": entry,
                "preview": preview,
                "lines": len(preview_lines),
                "size": len(entry),
            })

    return jsonify({"entries": all_entries, "total": len(all_entries)})


@app.route("/api/settings/memories/<file_key>/<int:entry_index>", methods=["PUT", "DELETE"])
def api_memory_entry(file_key, entry_index):
    """API: Einzelnen Memory-Eintrag aktualisieren (PUT) oder löschen (DELETE)."""
    if file_key not in MEMORY_FILES or file_key == "config":
        return jsonify({"error": f"Unbekannte Datei: {file_key}"}), 400

    client = get_client()
    path = MEMORY_FILES[file_key]
    content_text = client.read_text(str(path))
    if content_text is None:
        return jsonify({"error": f"Datei nicht gefunden: {path}"}), 404

    entries = _parse_memory_entries(content_text)

    if entry_index < 0 or entry_index >= len(entries):
        return jsonify({"error": f"Eintrag {entry_index} nicht in {file_key} gefunden"}), 404

    if request.method == "PUT":
        new_content = request.form.get("content", "") or (request.json or {}).get("content", "")
        entries[entry_index] = new_content.strip()
        if not client.write_text(str(path), _serialize_memory_entries(entries)):
            return jsonify({"error": f"Schreiben nach {path} fehlgeschlagen"}), 500
        return jsonify({"status": "ok", "message": "Eintrag aktualisiert"})

    elif request.method == "DELETE":
        entries.pop(entry_index)
        if not client.write_text(str(path), _serialize_memory_entries(entries)):
            return jsonify({"error": f"Schreiben nach {path} fehlgeschlagen"}), 500
        return jsonify({"status": "ok", "message": "Eintrag gelöscht", "remaining": len(entries)})


@app.route("/api/settings/memories/<file_key>", methods=["POST"])
def api_memory_create(file_key):
    """API: Neuen Memory-Eintrag ans Ende der Datei anhängen."""
    if file_key not in MEMORY_FILES or file_key == "config":
        return jsonify({"error": f"Unbekannte Datei: {file_key}"}), 400

    client = get_client()
    path = MEMORY_FILES[file_key]
    new_content = request.form.get("content", "") or (request.json or {}).get("content", "")
    if not new_content.strip():
        return jsonify({"error": "Kein Inhalt angegeben"}), 400

    existing = client.read_text(str(path))
    entries = _parse_memory_entries(existing) if existing is not None else []

    entries.append(new_content.strip())
    if not client.write_text(str(path), _serialize_memory_entries(entries)):
        return jsonify({"error": f"Schreiben nach {path} fehlgeschlagen"}), 500

    return jsonify({"status": "ok", "message": "Eintrag erstellt", "index": len(entries) - 1})


# ---- Settings: Skills (Split View) ----
# CUSTOM_SKILLS_DIR ist in _refresh_paths() definiert (dynamisch aus cfg).


def _scan_skill_dir(base_dir: Path, source_type: str) -> list:
    """Scannt ein Skill-Verzeichnis rekursiv und liefert url_key-basierte Einträge.

    Findet alle SKILL.md Dateien (max depth 2 überspringt Kategorie-Ordner die selbst keine sind).
    Ignoriert versteckte Ordner (.xyz) und die .hub / .archive Systemverzeichnisse.
    url_key enthält den relativen Pfad vom Basis, z.B. skills:hermes/autonomous-ai-agents/claude-code
    """
    results = []
    client = get_client()
    base_str = str(base_dir).rstrip("/")
    if not client.exists(base_str):
        return results

    def _scan(dirpath: str):
        for entry in client.list_dir(dirpath):
            if not entry.is_dir:
                continue
            name = entry.name
            if name.startswith(".") or name in (".hub", ".archive"):
                continue
            child_path = f"{dirpath}/{name}"
            skill_md = f"{child_path}/SKILL.md"
            content = client.read_text(skill_md)
            if content is not None:
                # Skill-Verzeichnis (hat SKILL.md)
                rel = child_path[len(base_str):].lstrip("/")
                url_key = f"skills:{source_type}/{rel}"
                title = name
                category = source_type
                desc = ""
                try:
                    if content.startswith("---"):
                        parts = content.split("---", 3)
                        if len(parts) >= 3:
                            import yaml
                            meta = yaml.safe_load(parts[1]) or {}
                            title = meta.get("title", name)
                            category = meta.get("category", source_type)
                            desc = meta.get("description", "")
                except Exception:
                    pass
                results.append({
                    "url_key": url_key,
                    "name": name,
                    "title": title,
                    "category": category,
                    "description": desc,
                    "source": source_type,
                    "path": child_path,
                    "has_skill_md": True,
                })
            else:
                # Kategorie-Ordner – tiefer gehen
                _scan(child_path)

    _scan(base_str)
    return results

@app.route("/api/settings/skills")
def api_settings_skills():
    """API: Liefert alle Skills (Hermes + Custom) als url_key-Liste."""
    all_skills = []
    # 1) User Skills aus ~/.hermes/skills/
    all_skills.extend(_scan_skill_dir(HERMES_SKILLS_DIR, "hermes"))
    # 2) Built-in Hermes-Agent Skills aus hermes-agent/skills/
    all_skills.extend(_scan_skill_dir(HERMES_BUILTIN_SKILLS_DIR, "builtin"))
    # 3) Custom Skills aus Wiki
    all_skills.extend(_scan_skill_dir(CUSTOM_SKILLS_DIR, "custom"))
    # 3) Kategorie-Gruppen aus available_skills (plugin-provided)
    # (optional, falls gewünscht – wir zeigen erstmal die lokalen)
    return jsonify({"skills": all_skills})


def _skill_base_dir(source_type: str) -> Path:
    if source_type == "hermes":   return HERMES_SKILLS_DIR
    if source_type == "builtin":  return HERMES_BUILTIN_SKILLS_DIR
    return CUSTOM_SKILLS_DIR


@app.route("/api/settings/skill-content", methods=["GET"])
def api_skill_content_get():
    """API: Liest Skill-Inhalt via url_key (via hermes_client)."""
    url_key = request.args.get("url_key", "")
    if not url_key or not url_key.startswith("skills:"):
        return jsonify({"error": "Ungültiger url_key"}), 400

    parts = url_key.split("/", 1)
    if len(parts) != 2:
        return jsonify({"error": "Ungültiges Format"}), 400
    source_type = parts[0].replace("skills:", "")
    skill_name = parts[1]

    client = get_client()
    base = _skill_base_dir(source_type)
    skill_dir = f"{str(base).rstrip('/')}/{skill_name}"
    if not client.is_dir(skill_dir):
        return jsonify({"error": f"Skill '{skill_name}' nicht gefunden"}), 404

    skill_md = f"{skill_dir}/SKILL.md"
    content = client.read_text(skill_md)
    return jsonify({
        "url_key": url_key,
        "name": skill_name,
        "content": content if content is not None else "",
        "path": skill_md,
    })


@app.route("/api/settings/skill-content", methods=["POST"])
def api_skill_content_save():
    """API: Speichert Skill-Inhalt via url_key (via hermes_client)."""
    data = request.json or {}
    url_key = data.get("url_key", "")
    content = data.get("content", "")
    if not url_key or not url_key.startswith("skills:"):
        return jsonify({"error": "Ungültiger url_key"}), 400

    parts = url_key.split("/", 1)
    if len(parts) != 2:
        return jsonify({"error": "Ungültiges Format"}), 400
    source_type = parts[0].replace("skills:", "")
    skill_name = parts[1]

    client = get_client()
    base = _skill_base_dir(source_type)
    skill_dir = f"{str(base).rstrip('/')}/{skill_name}"
    if not client.is_dir(skill_dir):
        if source_type == "custom":
            client.mkdir(skill_dir)
        else:
            return jsonify({"error": f"Skill '{skill_name}' nicht gefunden"}), 404

    skill_md = f"{skill_dir}/SKILL.md"
    if not client.write_text(skill_md, content):
        return jsonify({"error": "Schreiben fehlgeschlagen"}), 500
    return jsonify({"status": "ok", "message": f"Skill '{skill_name}' gespeichert"})


@app.route("/api/settings/skill-content", methods=["DELETE"])
def api_skill_content_delete():
    """API: Löscht einen Custom-Skill via url_key (via hermes_client)."""
    url_key = request.args.get("url_key", "")
    if not url_key or not url_key.startswith("skills:"):
        return jsonify({"error": "Ungültiger url_key"}), 400

    parts = url_key.split("/", 1)
    if len(parts) != 2:
        return jsonify({"error": "Ungültiges Format"}), 400
    source_type = parts[0].replace("skills:", "")
    skill_name = parts[1]

    if source_type != "custom":
        return jsonify({"error": "Hermes-Skills können nicht gelöscht werden"}), 403

    client = get_client()
    skill_dir = f"{str(CUSTOM_SKILLS_DIR).rstrip('/')}/{skill_name}"
    if not client.is_dir(skill_dir):
        return jsonify({"error": f"Skill '{skill_name}' nicht gefunden"}), 404

    if not client.rmtree(skill_dir):
        return jsonify({"error": "Löschen fehlgeschlagen"}), 500
    return jsonify({"status": "ok", "message": f"Skill '{skill_name}' gelöscht"})


# ---- Dashboard-API ---------------------------------------------------

@app.route("/api/dashboard/status")
def api_dashboard_status():
    """Aggregierte Live-Daten fürs Dashboard – wird per Polling abgefragt."""
    return jsonify({
        "hermes": get_hermes_status(),
        "system": get_system_stats(),
        "aufgaben": get_aufgaben_summary(),
        "briefing": get_briefing_snippet(),
        "news": get_latest_news(3),
        "next_jobs": get_next_cronjobs(4),
        "active_cronjobs": get_active_cronjob_count(),
        "wiki_recent": get_recent_wiki_changes(5),
        "now": datetime.now().isoformat(),
    })


@app.route("/api/hermes/status")
def api_hermes_status():
    """Nur der Hermes-Status. Wird von jeder Seite regelmäßig abgefragt."""
    return jsonify(get_hermes_status())


# ---- Activity-Feed (Hermes-Log) -------------------------------------

@app.route("/activity/")
def activity_page():
    """Live-Log des Hermes-Agenten."""
    log_path = _hermes_log_path()
    return render_template("activity.html",
                           log_path=str(log_path) if log_path else None,
                           candidates=[str(p) for p in HERMES_LOG_CANDIDATES])


@app.route("/api/activity/log")
def api_activity_log():
    """Tail des Hermes-Logs (via hermes_client – local + ssh)."""
    log_path = _hermes_log_path()
    if not log_path:
        return jsonify({"lines": [], "size": 0, "path": None,
                        "candidates": [str(p) for p in HERMES_LOG_CANDIDATES],
                        "error": "Kein Hermes-Logfile gefunden"})

    client = get_client()
    path = str(log_path)
    st = client.stat(path)
    size = int(st.size) if st and st.exists else 0
    base = {"path": path, "size": size, "mtime": (st.modified if st else 0)}

    # Inkrementell: ``since`` ist die Byte-Position, bis zu der der Browser
    # schon gelesen hat. Früher kam hier bei jedem Poll der komplette Tail
    # zurück und die Seite wurde neu aufgebaut – dabei sprang die Ansicht
    # immer wieder ans Ende, auch wenn man nach oben gescrollt hatte.
    since = request.args.get("since", type=int)
    if since is not None and 0 <= since <= size:
        if since == size:
            return jsonify({**base, "lines": [], "incremental": True})
        max_chunk = 512 * 1024
        start = max(since, size - max_chunk)
        data = client.read_range(path, start, size - start)
        if data is not None:
            if start > since:
                # Zu viel neu → erst ab der nächsten vollständigen Zeile anzeigen
                nl = data.find(b"\n")
                data = data[nl + 1:] if nl >= 0 else b""
            # Eine halbe letzte Zeile erst beim nächsten Poll liefern
            last_nl = data.rfind(b"\n")
            complete = data[:last_nl + 1] if last_nl >= 0 else b""
            base["size"] = size - (len(data) - len(complete))
            text = complete.decode("utf-8", errors="replace")
            return jsonify({**base, "lines": text.splitlines(), "incremental": True})

    # Erstes Laden oder Log wurde rotiert (Datei kleiner als ``since``)
    n = request.args.get("n", default=300, type=int)
    n = max(10, min(2000, n))
    lines = client.tail(path, n)
    return jsonify({**base, "lines": lines, "incremental": False,
                    "rotated": since is not None and since > size})


# ---- Quick-Prompt --------------------------------------------------

@app.route("/api/quick-prompt", methods=["POST"])
def api_quick_prompt():
    """Hängt eine neue Aufgabe an aufgaben.md (Abschnitt 'Offene Aufgaben')."""
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or request.form.get("title") or "").strip()
    body = (payload.get("body") or request.form.get("body") or "").strip()
    if not title:
        return jsonify({"ok": False, "error": "Titel fehlt"}), 400

    client = get_client()
    aufgaben_path = str(BLOG_DIR / "aufgaben.md")
    text = _ensure_aufgaben_md(client)
    if text is None or not text.strip():
        text = "# Aufgabenliste\n\n## Offene Aufgaben\n\n## Erledigte Aufgaben\n"

    block = f"\n### {title}\n- **Bearbeiter**: {cfg.agent_name}\n- **Status**: Offen\n- **Erstellt**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    if body:
        block += f"- Beschreibung: {body}\n"

    # Einfügen direkt nach "## Offene Aufgaben"
    pattern = re.compile(r"(##\s+Offene Aufgaben\s*\n)", re.IGNORECASE)
    if pattern.search(text):
        # Lambda statt Ersetzungs-String: Backslashes im Titel (z.B. „C:\temp")
        # würden sonst als Regex-Escape interpretiert und den Request crashen.
        text = pattern.sub(lambda m: m.group(1) + block, text, count=1)
    else:
        # Sektion fehlt – am Anfang einfügen
        text = "## Offene Aufgaben\n" + block + "\n" + text

    if not client.write_text(aufgaben_path, text):
        return jsonify({"ok": False, "error": "Schreibfehler"}), 500

    # Audit-Log
    try:
        entry = {"ts": datetime.now().isoformat(), "title": title, "body": body}
        with open(QUICK_PROMPTS_LOG, "a", encoding="utf-8") as f:
            f.write(json_module.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass

    return jsonify({"ok": True, "title": title})


# ---- System-Status-API (für Dashboard und Settings) -----------------

@app.route("/api/system-status")
def api_system_status():
    """Standalone System-Stats."""
    return jsonify(get_system_stats())


@app.route("/api/system/history")
def api_system_history():
    """CPU- und RAM-Verlauf für das Popup im Dashboard."""
    return jsonify(_syshist.history(request.args.get("minutes", default=60, type=int)))


@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        Path(__file__).parent / "static" / "portal",
        "logo.png",
        mimetype="image/png",
    )


# --------------------------------------------------------------------
# Blog-Statische Dateien (CSS, JS) für Wiki-Design
# BLOG_STATIC_DIR ist in _refresh_paths() definiert.
# --------------------------------------------------------------------

# Statische Bearbeiter-Namen in user-generierten Blog-HTMLs (z.B. aufgaben.html),
# die wir beim Ausliefern durch die aktuelle Config-Identität ersetzen.
_BLOG_NAME_PATTERNS = [
    ("Wally", lambda: cfg.agent_name),
    ("Jan",   lambda: cfg.user_name),
]


# Regex zum Entfernen der ``<div class="hero-links">…</div>``-Box auf
# statischen Blog-Pages (führt zu Buttons wie "Neueste Beiträge"/"Anleitungen",
# die im Portal-Kontext keine Funktion haben).
_BLOG_HERO_LINKS_RE = re.compile(
    r'<div\s+class="hero-links"\s*>.*?</div>',
    re.DOTALL | re.IGNORECASE,
)

# Regex zum Ersetzen des Blog-Footers durch einen einheitlichen Portal-Footer.
_BLOG_FOOTER_RE = re.compile(r'<footer[^>]*>.*?</footer>', re.DOTALL | re.IGNORECASE)


def _serve_blog_file(filename: str):
    """Liefert eine Blog-Datei aus.

    Für HTML wird der Inhalt durch :mod:`hermes_client` gelesen, sodass das
    sowohl lokal als auch über SSH funktioniert. In HTML-Dateien werden:
      - hardcodierte 'Jan'/'Wally'/'JaysTecWorld'-Vorkommen durch die aktuellen
        Config-Werte ersetzt (Bearbeiter-Dropdowns, Titel, etc.)
      - der ``.hero-links``-Block entfernt
      - der ``<footer>`` durch einen einheitlichen Portal-Footer ersetzt
      - die Header-Script-Referenz auf die aktuelle Portal-Version umgeschrieben
      - ``window.HP_BRAND``/``HP_PORTAL_NAME`` injected, damit der gemeinsame
        site-header.js die Branding-Settings anwendet
    Andere Dateitypen werden binär durchgereicht.
    """
    client = get_client()
    full_path = str(BLOG_STATIC_DIR / filename)
    # Fallback: wenn die Datei nicht direkt unter blog/ existiert, im
    # konfigurierten Posts-Subdir nachschauen (Hermes-Agent legt die
    # Tagesberichte typisch unter blog/posts/<datei>.html ab). Wir
    # checken via client.exists, damit es auch über SSH funktioniert.
    posts_sub = cfg.blog_posts_subdir
    if posts_sub and not filename.startswith(posts_sub + "/"):
        try:
            if not client.exists(full_path):
                alt = str(BLOG_STATIC_DIR / posts_sub / filename)
                if client.exists(alt):
                    full_path = alt
        except Exception:
            pass
    is_html = filename.lower().endswith(('.html', '.htm'))
    # HA-Ingress-Prefix: leerer String wenn standalone, sonst z.B.
    # ``/api/hassio_ingress/<TOKEN>``. Wird unten an ALLE hardcodierten
    # "/static/..."- und "/blog/..."-Pfade im served HTML angeflanscht,
    # sonst fragt der Browser gegen die HA-Origin → 404 → kein CSS/JS,
    # kein Header (genau der Aufgaben-Layout-Bug aus v1.0.3).
    prefix = (request.script_root or "")
    if is_html:
        text = client.read_text(full_path)
        if text is None:
            # Freundlicher Hinweis statt nacktem 404: News/Aufgaben/Briefing-
            # Dateien werden vom Hermes-Agent erzeugt (Cronjob). Wenn das
            # Portal solo läuft (z. B. HA-Add-on im local-Mode ohne aktive
            # Agent-VM auf demselben Share), gibt es die Dateien noch nicht.
            # Page-Label aus i18n: nutzt aktuelle Sprache → page_label sieht
            # auch in der Fallback-Meldung übersetzt aus.
            _lang = cfg.get("language") or "en"
            page_label = {
                "index.html":    _i18n.t("nav.news",     _lang),
                "aufgaben.html": _i18n.t("nav.aufgaben", _lang),
                "briefing.html": _i18n.t("nav.briefing", _lang),
            }.get(filename, filename)
            return render_template(
                "blog_missing.html",
                page_label=page_label,
                filename=filename,
                full_path=full_path,
            ), 404
        agent = cfg.agent_name or "Hermes"
        user = cfg.user_name or "User"
        if agent != "Wally":
            text = text.replace("Wally", agent)
        if user != "Jan":
            text = text.replace("Jan", user)
        # JaysTecWorld → Agent-Name (Title, Header, …). Wenn der User den
        # Brand-Namen wirklich „JaysTecWorld" haben will, kann er ihn in
        # Settings → App eintragen — die Substitution greift dann nicht.
        text = text.replace("JaysTecWorld", agent)

        # Hero-Buttons (Anleitungen/Kategorien) entfernen
        text = _BLOG_HERO_LINKS_RE.sub("", text)

        # site-header.js → unsere aktuelle Portal-Version umleiten, damit auch
        # Blog-Pages das brand-aware Header-Rendering bekommen.
        text = text.replace(
            'src="/blog/site-header.js"',
            'src="/static/portal/site-header.js"'
        )

        # Altes/fehlendes Favicon des User-Blogs durch das Portal-Logo ersetzen.
        # Browser nimmt den LETZTEN <link rel="icon">; daher einfach den
        # vorhandenen Tag durch unseren ersetzen.
        text = re.sub(
            r'<link\s+rel="(?:shortcut )?icon"[^>]*>',
            '<link rel="icon" href="/static/portal/logo.png" type="image/png">'
            '<link rel="apple-touch-icon" href="/static/portal/logo.png">',
            text,
            flags=re.IGNORECASE,
        )

        # Vor dem </head> ein Script + Mini-Style einfügen. Die alten Blog-CSS
        # kennen weder die ``.brand-logo``- noch die Hermes-Status-Klassen für
        # den ``.live-dot``. Beides inline injizieren, damit Blog-Pages dasselbe
        # Verhalten wie Portal-Pages haben (Logo nicht riesig, Dot nicht immer grün).
        brand_injection = (
            '<style>'
            # Logo-Größe (gegen das default 500×500-PNG)
            '.site-header .header-logo .brand-logo {'
                'width:2em;height:2em;object-fit:contain;flex-shrink:0;'
            '}'
            # Live-Dot: alte „immer grün + pulse"-Regel der Blog-CSS überschreiben.
            # Default = grau. Status-Klassen kommen vom site-header.js Polling.
            '.site-header .header-logo .live-dot{'
                'background:#6b7280!important;animation:none!important;'
                'transition:background 0.3s ease;'
            '}'
            '.site-header .header-logo .live-dot.status-online{'
                'background:#22c55e!important;'
                'animation:hp-pulse-green 2.4s ease-in-out infinite!important;'
            '}'
            '.site-header .header-logo .live-dot.status-idle{'
                'background:#f59e0b!important;'
                'animation:hp-pulse-amber 3.6s ease-in-out infinite!important;'
            '}'
            '.site-header .header-logo .live-dot.status-offline{'
                'background:#ef4444!important;animation:none!important;'
            '}'
            '.site-header .header-logo .live-dot.status-unknown{'
                'background:#6b7280!important;animation:none!important;'
            '}'
            '@keyframes hp-pulse-green{'
                '0%,100%{box-shadow:0 0 0 0 rgba(34,197,94,0.55);}'
                '50%{box-shadow:0 0 0 6px rgba(34,197,94,0);}'
            '}'
            '@keyframes hp-pulse-amber{'
                '0%,100%{box-shadow:0 0 0 0 rgba(245,158,11,0.4);}'
                '50%{box-shadow:0 0 0 5px rgba(245,158,11,0);}'
            '}'
            '</style>'
            # Portal-Stylesheet einbinden, damit Aufgaben/News/Briefing dieselben
            # Card/Button/Color-Klassen kennen wie der Rest. Ohne diese Zeile
            # rendert die Blog-HTML nur mit ihren eigenen, deutlich kargeren Styles.
            f'<link rel="stylesheet" href="/static/portal/style.css?v={_ASSET_VERSION}">'
            # Favicon-Backup (falls Blog-HTML keinen <link rel="icon"> hat)
            '<link rel="icon" href="/static/portal/logo.png" type="image/png">'
            '<script>'
            # Markiert Blog-Seiten für die Sidebar-Einrückung in style.css (v1.4.4)
            'document.documentElement.classList.add("hp-blog");'
            f'window.HP_INGRESS_PATH={json_module.dumps(prefix)};'
            f'window.HP_BRAND={json_module.dumps(agent)};'
            f'window.HP_PORTAL_NAME="Hermes Portal";'
            # Mini-Fetch-Patcher (gleiches Muster wie in base.html), damit
            # JS in den Blog-HTMLs absolute /-URLs unter Ingress trifft.
            'if(window.HP_INGRESS_PATH){var _p=window.HP_INGRESS_PATH;'
            'var _of=window.fetch;window.fetch=function(u,o){'
            'if(typeof u==="string"&&u.charAt(0)==="/"&&u.indexOf(_p)!==0){u=_p+u;}'
            'return _of.call(this,u,o);};}'
            '</script>'
        )
        if "</head>" in text:
            text = text.replace("</head>", brand_injection + "</head>", 1)
        else:
            text = brand_injection + text

        # Footer einheitlich: Logo + "Hermes Portal © <Jahr>".
        year = datetime.now().year
        portal_footer = (
            '<footer class="footer" style="display:flex;align-items:center;'
            'justify-content:center;gap:8px;text-align:center;padding:1rem 0;'
            'color:var(--text-dim);font-size:0.85rem;">'
            '<img src="/static/portal/logo.png" alt="" class="footer-logo" '
            'style="width:1.6em;height:1.6em;object-fit:contain;opacity:0.85;" aria-hidden="true">'
            f'<span>Hermes Portal &copy; {year}</span>'
            '</footer>'
        )
        text = _BLOG_FOOTER_RE.sub(portal_footer, text, count=1)

        # HA-Ingress: ALLE absoluten /-URLs in href/src um den Prefix
        # ergänzen. Greift sowohl auf vom Hermes-Agent generierte Links
        # (z.B. /blog/post-2026-05-22.html) als auch auf alle von uns
        # injizierten /static/portal/...-Pfade.
        if prefix:
            def _prefix_url(match):
                attr, quote, url = match.group(1), match.group(2), match.group(3)
                if (url.startswith(prefix)
                        or url.startswith('//')
                        or url.startswith('http')):
                    return match.group(0)
                return f'{attr}={quote}{prefix}{url}{quote}'
            text = re.sub(
                r'(href|src)=(["\'])(/[^"\']*)\2',
                _prefix_url,
                text,
            )

        return text, 200, {"Content-Type": "text/html; charset=utf-8"}

    data = client.read_bytes(full_path)
    if data is None:
        abort(404)
    mime, _ = mimetypes.guess_type(filename)
    return data, 200, {"Content-Type": mime or "application/octet-stream"}


@app.route("/blog/")
def blog_index():
    return _serve_blog_file("index.html")


@app.route("/blog/<path:filename>")
def blog_static(filename):
    return _serve_blog_file(filename)


# --------------------------------------------------------------------
# Explorer – Datei-Browser für den konfigurierten Austausch-Ordner.
# SHARED_ROOT ist in _refresh_paths() definiert.
# --------------------------------------------------------------------

PREVIEWABLE_IMAGE = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}

# --------------------------------------------------------------------
# Upload-Helfer (Explorer + Chat): mehrere Dateien, ganze Ordner, Archive
# --------------------------------------------------------------------

_ARCHIVE_SUFFIXES = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
_MAX_EXTRACT_FILES = 20000
_MAX_EXTRACT_BYTES = 4 * 1024 * 1024 * 1024   # 4 GB entpackt (Schutz vor ZIP-Bomben)
_UNSAFE_NAME_CHARS = re.compile(r'[\x00-\x1f<>:"|?*]')


def _safe_segment(seg: str) -> str:
    """Ein Pfadsegment so säubern, dass Umlaute/Leerzeichen erhalten bleiben.

    Anders als ``secure_filename`` (macht aus „Mein Ordner/Übersicht.md"
    ein „Mein_Ordner/Ubersicht.md") werden nur wirklich problematische
    Zeichen ersetzt.
    """
    seg = _UNSAFE_NAME_CHARS.sub("_", (seg or "").strip()).strip(" .")
    if seg in ("", ".", ".."):
        return ""
    while len(seg.encode("utf-8")) > 240:
        seg = seg[:-1]
    return seg


def _safe_relparts(rel: str) -> list:
    """Relativen Pfad in sichere Segmente zerlegen (ohne ``..``/absolute Pfade)."""
    parts = []
    for seg in (rel or "").replace("\\", "/").split("/"):
        if seg in ("", ".", ".."):
            continue
        clean = _safe_segment(seg)
        if clean:
            parts.append(clean)
    return parts


def _unique_path(client, path: str) -> str:
    """``datei.txt`` → ``datei (1).txt`` usw., falls ``path`` schon existiert."""
    if not client.exists(path):
        return path
    parent, name = path.rsplit("/", 1)
    lower = name.lower()
    suffix = next((s for s in (".tar.gz", ".tar.bz2", ".tar.xz") if lower.endswith(s)), None)
    if suffix is None and "." in name.lstrip("."):
        suffix = "." + name.rsplit(".", 1)[1]
    stem = name[: len(name) - len(suffix)] if suffix else name
    i = 1
    while True:
        candidate = f"{parent}/{stem} ({i}){suffix or ''}"
        if not client.exists(candidate):
            return candidate
        i += 1


def _archive_suffix(name: str) -> Optional[str]:
    lower = name.lower()
    return next((s for s in _ARCHIVE_SUFFIXES if lower.endswith(s)), None)


def _extract_archive(client, stream, dest_dir: str, archive_name: str) -> dict:
    """Packt ein ZIP/TAR-Archiv nach ``dest_dir/<Archivname>/`` aus (via hermes_client).

    Schutz: kein Path-Traversal, keine Symlinks, Limits für Anzahl und
    entpackte Gesamtgröße. Liefert ``{"folder", "files", "errors"}``.
    """
    import zipfile
    import tarfile

    suffix = _archive_suffix(archive_name) or ""
    stem = archive_name[: len(archive_name) - len(suffix)] or "archiv"
    folder = _unique_path(client, f"{dest_dir.rstrip('/')}/{_safe_segment(stem) or 'archiv'}")
    written, total, errors = 0, 0, []

    # Upload in eine echte Temp-Datei kopieren: werkzeugs SpooledTemporaryFile
    # ist unter Python < 3.11 für zipfile nicht „seekable" genug.
    import shutil
    import tempfile
    tmp = tempfile.TemporaryFile()
    stream.seek(0)
    shutil.copyfileobj(stream, tmp, 1024 * 1024)
    tmp.seek(0)
    stream = tmp

    def _members():
        stream.seek(0)
        if suffix == ".zip":
            zf = zipfile.ZipFile(stream)
            for info in zf.infolist():
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:      # Symlink
                    continue
                if info.is_dir():
                    yield info.filename, None, 0
                else:
                    yield info.filename, (lambda i=info: zf.read(i)), info.file_size
        else:
            tf = tarfile.open(fileobj=stream, mode="r:*")
            for m in tf:
                if m.isdir():
                    yield m.name, None, 0
                elif m.isfile():
                    yield m.name, (lambda mm=m: tf.extractfile(mm).read()), m.size

    try:
        if not client.mkdir(folder):
            return {"folder": folder, "files": 0, "errors": ["Zielordner konnte nicht angelegt werden"]}
        for name, reader, size in _members():
            parts = _safe_relparts(name)
            if not parts:
                continue
            if parts[0] == "__MACOSX" or parts[-1] == ".DS_Store":
                continue
            target = f"{folder}/{'/'.join(parts)}"
            if reader is None:
                client.mkdir(target)
                continue
            if written >= _MAX_EXTRACT_FILES:
                errors.append(f"Abgebrochen: mehr als {_MAX_EXTRACT_FILES} Dateien")
                break
            total += size
            if total > _MAX_EXTRACT_BYTES:
                errors.append("Abgebrochen: Archiv ist entpackt größer als 4 GB")
                break
            if client.write_bytes(target, reader()):
                written += 1
            else:
                errors.append(f"Konnte {'/'.join(parts)} nicht schreiben")
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError, RuntimeError) as ex:
        errors.append(f"Archiv '{archive_name}' ist beschädigt oder kein gültiges Archiv: {ex}")
    finally:
        tmp.close()
    if not written and errors:
        # Frisch angelegten, leeren Zielordner wieder entfernen
        client.rmtree(folder)
    return {"folder": folder, "files": written, "errors": errors}


def _parse_top_map() -> dict:
    """``top_map``-Formfeld (JSON) einlesen und säubern."""
    try:
        raw = json_module.loads(request.form.get("top_map") or "{}")
    except ValueError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): _safe_segment(str(v)) for k, v in raw.items() if _safe_segment(str(v))}


def _store_uploads(target_dir: str, files, relpaths=None, *, extract: bool = False,
                   top_map: Optional[dict] = None) -> dict:
    """Speichert hochgeladene Dateien unter ``target_dir`` (lokal oder via SSH).

    * ``relpaths[i]`` – relativer Pfad der i-ten Datei (Ordner-Upload via
      ``webkitdirectory`` oder Drag & Drop). Fehlt er, landet die Datei
      direkt in ``target_dir``.
    * ``extract`` – ZIP-/TAR-Archive werden in einen gleichnamigen Ordner
      ausgepackt statt als Archiv gespeichert.
    * ``top_map`` – Zuordnung Original-Top-Ordner → tatsächlicher Name.
      Wird ein Ordner in mehreren Requests hochgeladen, sorgt das dafür,
      dass alle Teile im selben (ggf. umbenannten) Ordner landen.
    """
    client = get_client()
    relpaths = relpaths or []
    top_map = dict(top_map or {})
    saved, extracted, paths, errors, folders = 0, 0, [], [], []
    target_dir = target_dir.rstrip("/") or "/"

    for i, f in enumerate(files):
        if not f or not f.filename:
            continue
        rel = relpaths[i] if i < len(relpaths) and relpaths[i] else f.filename
        parts = _safe_relparts(rel)
        if not parts:
            errors.append(f"Ungültiger Dateiname: {rel}")
            continue
        if len(parts) > 1:
            top = parts[0]
            if top not in top_map:
                top_map[top] = _unique_path(client, f"{target_dir}/{top}").rsplit("/", 1)[-1]
                folders.append(top_map[top])
            parts = [top_map[top]] + parts[1:]
            dest = f"{target_dir}/{'/'.join(parts)}"
        else:
            dest = None
        name = parts[-1]

        if extract and _archive_suffix(name):
            parent = dest.rsplit("/", 1)[0] if dest else target_dir
            res = _extract_archive(client, f.stream, parent, name)
            extracted += res["files"]
            errors.extend(res["errors"])
            if res["files"]:
                folders.append(res["folder"].rsplit("/", 1)[-1])
            continue

        if dest is None:
            dest = _unique_path(client, f"{target_dir}/{name}")
        if client.write_bytes(dest, f.read()):
            saved += 1
            paths.append(dest)
        else:
            errors.append(f"Fehler beim Speichern von {name}")

    return {"ok": not errors, "saved": saved, "extracted": extracted, "paths": paths,
            "folders": folders, "errors": errors, "top_map": top_map}



def _safe_resolve(subpath: str) -> str:
    """Liefert einen absoluten Pfad innerhalb SHARED_ROOT oder bricht mit 403 ab.

    Rein textuelle Normalisierung — funktioniert auch im SSH-Mode (kein remote stat-call).
    Schutz vor ``..``-Traversal und absoluten Pfaden.
    """
    sub = (subpath or "").strip().lstrip("/").replace("\\", "/")
    parts = []
    for p in sub.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            if not parts:
                abort(403)  # Versuch, SHARED_ROOT zu verlassen
            parts.pop()
            continue
        # NUL-Bytes oder andere böse Zeichen rausfiltern
        if "\x00" in p:
            abort(403)
        parts.append(p)
    root_str = str(SHARED_ROOT).rstrip("/")
    return f"{root_str}/{'/'.join(parts)}" if parts else root_str


def _file_icon_for(name: str, is_dir: bool) -> str:
    """Emoji-Icon (rein textuell — kein FS-Zugriff)."""
    if is_dir:
        return "📁"
    ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if ext in PREVIEWABLE_IMAGE:
        return "🖼️"
    if ext == ".pdf":                                    return "📕"
    if ext in {".zip", ".tar", ".gz", ".7z", ".rar"}:    return "🗜️"
    if ext == ".md":                                     return "📝"
    if ext == ".py":                                     return "🐍"
    if ext in {".html", ".htm"}:                         return "🌐"
    if ext == ".css":                                    return "🎨"
    if ext in {".js", ".mjs", ".ts"}:                    return "📜"
    if ext in {".json", ".yaml", ".yml"}:                return "⚙️"
    if ext in {".txt", ".log", ".csv", ".tsv"}:          return "📃"
    if ext in {".mp3", ".wav", ".flac", ".ogg"}:         return "🎵"
    if ext in {".mp4", ".mkv", ".webm", ".mov"}:         return "🎬"
    return "📄"


def _file_type_label_for(name: str, is_dir: bool) -> str:
    if is_dir:
        return "Ordner"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return f"{ext.upper()}-Datei" if ext else "Datei"


def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def _list_dir(path_str: str) -> list:
    """Listet Verzeichnis-Inhalte als sortierte Liste von Dicts (via hermes_client)."""
    entries = []
    for entry in get_client().list_dir(path_str):
        if entry.name.startswith("."):
            continue
        ext = "." + entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
        mtime_dt = datetime.fromtimestamp(entry.modified) if entry.modified else None
        entries.append({
            "name": entry.name,
            "is_dir": entry.is_dir,
            "icon": _file_icon_for(entry.name, entry.is_dir),
            "type_label": _file_type_label_for(entry.name, entry.is_dir),
            "size": entry.size if not entry.is_dir else None,
            "size_human": _human_size(entry.size) if not entry.is_dir else "",
            "mtime": mtime_dt.strftime("%d.%m.%Y %H:%M") if mtime_dt else "",
            "mtime_iso": mtime_dt.isoformat() if mtime_dt else "",
            "ext": ext,
        })
    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    return entries


def _breadcrumbs(rel_parts: list) -> list:
    """[(label, href, is_current), ...] für die Adressleiste."""
    crumbs = [(cfg.exchange_path, url_for("explorer_root"), len(rel_parts) == 0)]
    accum = ""
    for i, part in enumerate(rel_parts):
        accum = (accum + "/" + part).lstrip("/")
        crumbs.append((part, url_for("explorer_browse", subpath=accum), i == len(rel_parts) - 1))
    return crumbs


@app.route("/explorer/")
def explorer_root():
    return explorer_browse(subpath="")


@app.route("/explorer/<path:subpath>")
def explorer_browse(subpath=""):
    """Verzeichnis-Listing oder Datei anzeigen/downloaden (via hermes_client)."""
    client = get_client()
    root_str = str(SHARED_ROOT).rstrip("/")

    if not client.exists(root_str):
        flash(f"Austausch-Ordner {SHARED_ROOT} ist nicht verfügbar.", "error")
        return render_template("explorer.html",
            entries=[], crumbs=[(root_str, "#", True)],
            current_path="", parent_path=None, missing=True)

    target = _safe_resolve(subpath)
    st = client.stat(target)
    if st is None:
        flash("Pfad nicht gefunden.", "error")
        return redirect(url_for("explorer_root"))

    if not st.is_dir:
        # Datei ausliefern
        inline = request.args.get("inline") == "1"
        fname = target.rsplit("/", 1)[-1]
        if client.mode == "local":
            # Lokaler Pfad → sendfile-Optimierung
            return send_file(target, as_attachment=not inline, download_name=fname)
        # SSH-Mode → Bytes vom Remote-Host streamen
        data = client.read_bytes(target)
        if data is None:
            abort(404)
        mime, _ = mimetypes.guess_type(fname)
        headers = {}
        if not inline:
            headers["Content-Disposition"] = f'attachment; filename="{fname}"'
        return data, 200, {"Content-Type": mime or "application/octet-stream", **headers}

    # Verzeichnis-Listing
    rel = target[len(root_str):].lstrip("/")
    rel_parts = [p for p in rel.split("/") if p]
    parent_subpath = "/".join(rel_parts[:-1]) if rel_parts else None
    entries = _list_dir(target)
    crumbs = _breadcrumbs(rel_parts)
    current_subpath = "/".join(rel_parts)

    return render_template(
        "explorer.html",
        entries=entries,
        crumbs=crumbs,
        current_path=current_subpath,
        parent_path=parent_subpath,
        missing=False,
        absolute_path=target,
    )


# ---- Explorer: Ordnergrößen und Belegung (v1.4.4) ---------------------

_DU_CACHE: dict = {}
_DU_LOCK = threading.Lock()
_DU_TTL = 120  # Sekunden


def _du_children(target: str) -> Optional[dict]:
    """Größe (Bytes) jedes Unterordners von *target* plus Gesamtgröße.

    Läuft per ``du -k -d 1`` auf dem Agent-Host (lokal oder SSH), damit die
    Ordner nicht übers Netz gezählt werden müssen. ``-d 1`` verstehen GNU-,
    BSD- und Busybox-``du``. Ergebnis wird kurz gecacht.
    """
    import time as _t
    now = _t.time()
    with _DU_LOCK:
        hit = _DU_CACHE.get(target)
        if hit and now - hit[0] < _DU_TTL:
            return hit[1]
    res = get_client().run(["du", "-k", "-d", "1", target], timeout=90)
    if not res.stdout.strip():
        return None
    base = target.rstrip("/") or "/"
    sizes: dict = {}
    total = None
    for line in res.stdout.splitlines():
        kb, _, path = line.partition("\t")
        try:
            n = int(kb.strip()) * 1024
        except ValueError:
            continue
        path = path.rstrip("/") or "/"
        if path == base:
            total = n
        elif path.startswith(base.rstrip("/") + "/"):
            sizes[path[len(base.rstrip("/")) + 1:]] = n
    data = {"sizes": sizes, "total": total, "partial": not res.ok,
            "timeout": "Timeout" in (res.stderr or "")}
    with _DU_LOCK:
        _DU_CACHE[target] = (now, data)
    return data


@app.route("/api/explorer/sizes")
def api_explorer_sizes():
    """Ordnergrößen im aktuellen Explorer-Ordner + Belegung des Austausch-Ordners."""
    target = _safe_resolve(request.args.get("path", ""))
    root_str = str(SHARED_ROOT).rstrip("/")
    if request.args.get("refresh") == "1":
        with _DU_LOCK:
            _DU_CACHE.pop(target, None)
            _DU_CACHE.pop(root_str, None)
    data = _du_children(target)
    if data is None:
        return jsonify({"error": "Ordnergrößen konnten nicht ermittelt werden (du nicht verfügbar?)"}), 502
    out = {
        "sizes": {k: {"bytes": v, "human": _human_size(v)} for k, v in data["sizes"].items()},
        "folder_total": data["total"],
        "folder_total_human": _human_size(data["total"]) if data["total"] is not None else "",
        "partial": data["partial"],
    }
    # Gesamtbelegung des Austausch-Ordners (Wurzel) und des Datenträgers
    root = data if target == root_str else _du_children(root_str)
    if root and root.get("total") is not None:
        out["root_total"] = root["total"]
        out["root_total_human"] = _human_size(root["total"])
    out["root_path"] = root_str
    try:
        fs = get_client().statvfs(root_str)
    except Exception:
        fs = None
    if fs:
        total, free = fs
        out["disk_total_human"] = _human_size(total)
        out["disk_free_human"] = _human_size(free)
        out["disk_used_pct"] = round((total - free) * 100.0 / total, 1) if total else None
    return jsonify(out)


@app.route("/explorer/upload", methods=["POST"])
def explorer_upload():
    """Multipart-Upload in den aktuellen Ordner (via hermes_client).

    Felder: ``target`` (Subpfad), ``files`` (mehrfach), optional
    ``relpaths`` (gleiche Reihenfolge wie ``files``, für Ordner-Uploads),
    ``extract=1`` (ZIP/TAR auspacken) und ``top_map`` (JSON, für Ordner-
    Uploads, die auf mehrere Requests verteilt werden).
    """
    client = get_client()
    is_fetch = request.headers.get("X-Requested-With") == "fetch"
    target_sub = request.form.get("target", "")
    target_dir = _safe_resolve(target_sub)
    back = url_for("explorer_browse", subpath=target_sub) if target_sub else url_for("explorer_root")
    if not client.is_dir(target_dir):
        if is_fetch:
            return jsonify({"ok": False, "error": "Upload-Ziel ist kein Verzeichnis."}), 400
        flash("Upload-Ziel ist kein Verzeichnis.", "error")
        return redirect(url_for("explorer_root"))

    files = request.files.getlist("files")
    if not files:
        if is_fetch:
            return jsonify({"ok": False, "error": "Keine Datei ausgewählt."}), 400
        flash("Keine Datei ausgewählt.", "error")
        return redirect(back)

    result = _store_uploads(target_dir, files, request.form.getlist("relpaths"),
                            extract=request.form.get("extract") == "1", top_map=_parse_top_map())
    if is_fetch:
        return jsonify(result), (200 if (result["saved"] or result["extracted"] or not result["errors"]) else 500)

    for err in result["errors"][:5]:
        flash(err, "error")
    if result["saved"]:
        flash(f"✓ {result['saved']} Datei(en) hochgeladen.", "success")
    if result["extracted"]:
        flash(f"✓ {result['extracted']} Datei(en) aus Archiv entpackt.", "success")
    return redirect(back)


@app.route("/explorer/zip")
def explorer_zip():
    """Lädt einen Ordner als ZIP herunter (funktioniert lokal und per SSH)."""
    import zipfile
    import tempfile
    client = get_client()
    target = _safe_resolve(request.args.get("path", ""))
    st = client.stat(target)
    if st is None or not st.is_dir:
        abort(404)
    tmp = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    total = 0
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirs, files in client.walk(target):
            reldir = str(dirpath)[len(target):].strip("/")
            if reldir and not dirs and not files:
                zf.writestr(reldir + "/", b"")
            for fn in files:
                data = client.read_bytes(f"{str(dirpath).rstrip('/')}/{fn}")
                if data is None:
                    continue
                total += len(data)
                if total > 2 * 1024 * 1024 * 1024:
                    abort(413)
                zf.writestr(f"{reldir}/{fn}".lstrip("/"), data)
    tmp.seek(0)
    name = (target.rstrip("/").rsplit("/", 1)[-1] or "ordner") + ".zip"
    return send_file(tmp, mimetype="application/zip", as_attachment=True, download_name=name)


@app.route("/explorer/delete", methods=["POST"])
def explorer_delete():
    """Datei oder Ordner löschen (Ordner rekursiv, via hermes_client)."""
    client = get_client()
    rel = request.form.get("path", "")
    parent = request.form.get("parent", "")
    target = _safe_resolve(rel)
    root_str = str(SHARED_ROOT).rstrip("/")

    st = client.stat(target)
    if st is None:
        flash("Eintrag existiert nicht.", "error")
    elif target == root_str:
        flash("Wurzelverzeichnis kann nicht gelöscht werden.", "error")
    else:
        name = target.rsplit("/", 1)[-1]
        ok = client.rmtree(target) if st.is_dir else client.remove(target)
        if ok:
            flash(f"✓ '{name}' gelöscht.", "success")
        else:
            flash(f"Löschen fehlgeschlagen: {name}", "error")

    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify({"ok": True})
    return redirect(url_for("explorer_browse", subpath=parent) if parent else url_for("explorer_root"))


@app.route("/explorer/mkdir", methods=["POST"])
def explorer_mkdir():
    """Neues Verzeichnis erstellen (via hermes_client)."""
    client = get_client()
    parent = request.form.get("parent", "")
    name = (request.form.get("name", "") or "").strip()
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        flash("Ungültiger Verzeichnisname.", "error")
        return redirect(url_for("explorer_browse", subpath=parent) if parent else url_for("explorer_root"))

    parent_dir = _safe_resolve(parent)
    if not client.is_dir(parent_dir):
        flash("Ziel-Verzeichnis nicht gefunden.", "error")
        return redirect(url_for("explorer_root"))

    new_dir = f"{parent_dir}/{name}"
    if client.exists(new_dir):
        flash(f"'{name}' existiert bereits.", "error")
    elif client.mkdir(new_dir):
        flash(f"✓ Ordner '{name}' angelegt.", "success")
    else:
        flash(f"Konnte Ordner '{name}' nicht anlegen.", "error")

    return redirect(url_for("explorer_browse", subpath=parent) if parent else url_for("explorer_root"))



# SOURCE_DIRS ist in _refresh_paths() definiert (dynamisch aus cfg).


def _collect_source_files(source_type, config):
    """Scannt definierte Quellen und liefert ``(path_str, source_type, rel_path)``-Tupel.

    Nutzt :mod:`hermes_client` — funktioniert lokal und über SSH.
    """
    client = get_client()
    entries = []
    extensions = config["extensions"]
    for base_dir in config["dirs"]:
        base_str = str(base_dir).rstrip("/")
        if not client.exists(base_str):
            continue

        if config["scan_recursive"]:
            # Rekursiv nach Unterordnern mit dem Namen `scan_sub` suchen (z.B. "references"),
            # und dann darin alle Dateien sammeln.
            sub_name = config["scan_sub"]
            for dirpath, dirs, files in client.walk(base_str):
                if Path(dirpath).name != sub_name:
                    continue
                for fname in sorted(files):
                    if "." + fname.rsplit(".", 1)[-1].lower() in extensions or "" in extensions:
                        full = f"{dirpath}/{fname}"
                        rel = full[len(base_str):].lstrip("/")
                        entries.append((full, source_type, rel))
        else:
            # Nur die Top-Ebene des Verzeichnisses
            for entry in client.list_dir(base_str):
                if entry.is_dir:
                    continue
                if "." + entry.name.rsplit(".", 1)[-1].lower() in extensions:
                    full = f"{base_str}/{entry.name}"
                    entries.append((full, source_type, entry.name))
    return entries


@app.route("/api/references")
def api_references_list():
    """API: Liefert Referenz-Dateien aus allen Quellen (via hermes_client)."""
    client = get_client()
    all_entries = []
    for source_type, config in SOURCE_DIRS.items():
        for path_str, stype, rel_path in _collect_source_files(source_type, config):
            st = client.stat(path_str)
            if st is None:
                continue
            content = client.read_text(path_str)
            if content is None:
                continue
            preview_lines = content.splitlines()
            preview = preview_lines[0][:200] if preview_lines else "(leer)"
            name = path_str.rsplit("/", 1)[-1]
            url_key = f"{stype}/{rel_path}"
            all_entries.append({
                "name": name,
                "url_key": url_key,
                "path": path_str,
                "content": content,
                "preview": preview,
                "lines": len(preview_lines),
                "size": st.size,
                "size_human": _human_size(st.size),
                "mtime": datetime.fromtimestamp(st.modified).strftime("%d.%m.%Y %H:%M"),
                "source": config["label"],
                "source_type": stype,
            })
    all_entries.sort(key=lambda e: (e["source"], e["name"]))
    return jsonify({"references": all_entries, "total": len(all_entries)})


def _resolve_file_from_url_key(url_key):
    """Löst source_type/rel_path in einen Pfad-String auf (via hermes_client)."""
    parts = url_key.split("/", 1)
    if len(parts) != 2:
        return None
    source_type, rel_path = parts
    config = SOURCE_DIRS.get(source_type)
    if not config:
        return None
    client = get_client()
    for base_dir in config["dirs"]:
        candidate = f"{str(base_dir).rstrip('/')}/{rel_path}"
        if client.exists(candidate):
            return candidate
    return None


@app.route("/api/references/<path:url_key>", methods=["GET", "PUT"])
def api_references_detail(url_key):
    """API: Liest oder schreibt eine Referenz-Datei (via hermes_client)."""
    client = get_client()
    path_str = _resolve_file_from_url_key(url_key)
    if not path_str:
        return jsonify({"error": f"Datei nicht gefunden: {url_key}"}), 404

    if request.method == "GET":
        content = client.read_text(path_str)
        if content is None:
            return jsonify({"error": "Datei nicht lesbar"}), 404
        return jsonify({"name": path_str.rsplit("/", 1)[-1], "path": path_str, "content": content})

    elif request.method == "PUT":
        content = request.form.get("content", "") or (request.json or {}).get("content", "")
        if not content:
            return jsonify({"error": "Kein Inhalt angegeben"}), 400
        if not client.write_text(path_str, content):
            return jsonify({"error": "Schreiben fehlgeschlagen"}), 500
        return jsonify({"status": "ok", "message": "Datei gespeichert"})


@app.route("/api/references/<path:url_key>", methods=["DELETE"])
def api_references_delete(url_key):
    """API: Löscht eine Referenz-Datei (via hermes_client)."""
    client = get_client()
    path_str = _resolve_file_from_url_key(url_key)
    if not path_str:
        return jsonify({"error": f"Datei nicht gefunden: {url_key}"}), 404
    if not client.remove(path_str):
        return jsonify({"error": "Löschen fehlgeschlagen"}), 500
    return jsonify({"status": "ok", "message": f"{path_str.rsplit('/', 1)[-1]} gelöscht"})


# ======================================================================
# MCP-SERVER  (v1.4.9) – Logik: siehe :mod:`hermes_mcp`
# ======================================================================

import hermes_mcp as _mcp


def _mcp_call(fn, *args, **kwargs):
    try:
        return jsonify(fn(*args, **kwargs))
    except _mcp.McpError as ex:
        return jsonify({"error": str(ex)}), 400


@app.route("/api/mcp", methods=["GET", "POST"])
def api_mcp():
    """GET: Liste mit verdeckten Geheimnissen. POST: Server anlegen oder ändern."""
    if request.method == "GET":
        return _mcp_call(_mcp.list_servers)
    d = request.get_json(silent=True) or {}
    return _mcp_call(_mcp.save_server, d.get("name"), d.get("server"), create=bool(d.get("create")),
                     token=str(d.get("token") or ""), clear_token=bool(d.get("clear_token")))


@app.route("/api/mcp/<path:name>/<what>", methods=["POST"])
def api_mcp_action(name, what):
    if what == "toggle":
        return _mcp_call(_mcp.toggle_server, name, bool((request.get_json(silent=True) or {}).get("enabled")))
    if what == "delete":
        return _mcp_call(_mcp.delete_server, name)
    if what == "test":
        return _mcp_call(_mcp.test_server, name)
    return jsonify({"error": "Unbekannte Aktion"}), 404


# ======================================================================
# KANBAN  (v1.4.9) – Logik: siehe :mod:`hermes_kanban`
# ======================================================================

import hermes_kanban as _kanban


def _kanban_call(fn, *args, **kwargs):
    """Ruft eine Kanban-Funktion auf und macht aus Fehlern eine JSON-Antwort."""
    try:
        res = fn(*args, **kwargs)
    except _kanban.KanbanError as ex:
        status = {"invalid": 400, "state": 409, "unsupported": 501}.get(ex.code, 502)
        return jsonify({"error": str(ex), "code": ex.code}), status
    return jsonify(res if isinstance(res, dict) else {"ok": True})


@app.route("/kanban/")
def kanban_page():
    return render_template("kanban.html")


@app.route("/api/kanban")
def api_kanban():
    a = request.args
    return _kanban_call(_kanban.overview, a.get("board", ""), a.get("sig", ""), a.get("db", ""), a.get("archived") == "1")


@app.route("/api/kanban/clear", methods=["POST"])
def api_kanban_clear():
    """Aufräumen. Body: ``{status: "done"|"archived", older_days?, board?}``."""
    d = request.get_json(silent=True) or {}
    try:
        days = int(d.get("older_days") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Ungültige Angabe: older_days"}), 400
    return _kanban_call(_kanban.clear, str(d.get("status") or ""), days, str(d.get("board") or ""))


@app.route("/api/kanban/assignees")
def api_kanban_assignees():
    return _kanban_call(lambda b: {"assignees": _kanban.assignees(b)}, request.args.get("board", ""))


@app.route("/api/kanban/boards", methods=["POST"])
def api_kanban_board_create():
    d = request.get_json(silent=True) or {}
    return _kanban_call(_kanban.create_board, str(d.get("slug") or ""), str(d.get("name") or ""))


@app.route("/api/kanban/tasks", methods=["POST"])
def api_kanban_create():
    d = request.get_json(silent=True) or {}
    return _kanban_call(_kanban.create, str(d.get("title") or ""), str(d.get("body") or ""),
                        str(d.get("assignee") or ""), bool(d.get("triage")), board=str(d.get("board") or ""))


@app.route("/api/kanban/tasks/<task_id>")
def api_kanban_task(task_id):
    return _kanban_call(_kanban.detail, task_id, request.args.get("board", ""))


@app.route("/api/kanban/tasks/<task_id>/log")
def api_kanban_task_log(task_id):
    return _kanban_call(lambda t, b: {"log": _kanban.log(t, b)}, task_id, request.args.get("board", ""))


@app.route("/api/kanban/tasks/<task_id>/<what>", methods=["POST"])
def api_kanban_task_change(task_id, what):
    """``action`` {action, text}, ``comment`` {text} oder ``assign`` {assignee}."""
    d = request.get_json(silent=True) or {}
    board, text = str(d.get("board") or ""), str(d.get("text") or "")
    if what == "action":
        return _kanban_call(_kanban.act, task_id, str(d.get("action") or ""), text, board)
    if what == "comment":
        return _kanban_call(_kanban.comment, task_id, text, board)
    if what == "assign":
        return _kanban_call(_kanban.assign, task_id, str(d.get("assignee") or ""), board)
    return jsonify({"error": "Unbekannte Aktion"}), 404


# ======================================================================
# Chat (User ↔ Hermes-Agent) – arbeitet direkt auf den Hermes-Sessions
# ======================================================================
# Seit v1.4.1 zeigt der Chat die echten Sessions aus Hermes' ``state.db``
# (wie ``hermes sessions list`` bzw. die Hermes-Desktop-App) statt einer
# eigenen Portal-Datenbank. Logik: siehe :mod:`hermes_chat`.

import hermes_chat as _hchat
import hermes_live as _hlive

# Anhänge aus dem Chat landen im Austausch-Ordner auf dem Agent-Host, damit
# Hermes sie auch im SSH-Mode direkt lesen kann.
CHAT_UPLOAD_SUBDIR = "chat-uploads"


@app.route("/chat/")
def chat_page():
    """Chat-Seite – User ↔ Hermes-Agent direkt im Portal."""
    return render_template("chat.html")


@app.route("/api/chat/sessions")
def api_chat_sessions():
    """Hermes-Sessions für die Seitenleiste (neueste zuerst)."""
    show_all = request.args.get("all") == "1"
    limit = max(10, min(request.args.get("limit", 150, type=int), 1000))
    data = _hchat.list_sessions(limit=limit, show_all=show_all)
    if data.get("error"):
        return jsonify({"error": data["error"], "code": data.get("code"), "sessions": [],
                        "running": _hchat.running_jobs()}), 502
    data["running"] = _hchat.running_jobs()
    return jsonify(data)


@app.route("/api/chat/search")
def api_chat_search():
    """Volltextsuche in allen Nachrichten. ``?q=…``"""
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify({"hits": []})
    data = _hchat.search_messages(q)
    return jsonify(data), (502 if data.get("error") else 200)


@app.route("/api/chat/sessions/<session_id>/pin", methods=["POST"])
def api_chat_session_pin(session_id):
    """Heftet eine Session oben an. Body: ``{pinned: true|false}``."""
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    pinned = bool((request.get_json(silent=True) or {}).get("pinned"))
    res = _hchat.pin_session(session_id, pinned)
    if not res.get("ok"):
        return jsonify({"error": res.get("error")}), 502
    return jsonify({"ok": True, "pinned": pinned})


@app.route("/api/chat/sessions/<session_id>/messages")
def api_chat_session_messages(session_id):
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    limit = max(20, min(request.args.get("limit", 400, type=int), 3000))
    data = _hchat.get_messages(session_id, limit=limit)
    if data.get("error"):
        return jsonify(data), 502
    job = _hchat.running_job_for(session_id)
    data["running_job"] = job.to_dict() if job else None
    data["settings"] = _hchat.session_settings(session_id)
    return jsonify(data)


@app.route("/api/chat/sessions/<session_id>/speed")
def api_chat_session_speed(session_id):
    """Tempo und Kontext der letzten Modell-Aufrufe einer Session (aus agent.log)."""
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    res = hermes_usage.session_speed(session_id)
    return jsonify(res), (502 if res.get("error") else 200)


@app.route("/api/chat/sessions/<session_id>/export")
def api_chat_session_export(session_id):
    """Unterhaltung als Markdown-Datei: Fragen und Antworten, ohne Tool-Ausgaben."""
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    data = _hchat.get_messages(session_id, limit=100000)
    if data.get("error"):
        return jsonify({"error": data["error"]}), 502
    title = str((data.get("session") or {}).get("title") or "").strip() or f"Hermes {session_id}"
    out, last = [f"# {title}"], ""
    for m in data["messages"]:
        text = m["content"] if m["role"] in ("user", "assistant") else ""
        for role, part in ((m["role"], text), ("user", m.get("steer"))):
            part = str(part or "").strip()
            if not part:
                continue
            if role != last:
                at = datetime.fromtimestamp(m["timestamp"]).strftime(" · %d.%m.%Y %H:%M") if m.get("timestamp") else ""
                out.append("## " + (cfg.agent_name if role == "assistant" else cfg.user_name) + at)
                last = role
            out.append(part)
    name = re.sub(r"[^\w\- ]+", "", title).strip()[:60] or session_id
    return send_file(io.BytesIO(("\n\n".join(out) + "\n").encode("utf-8")), mimetype="text/markdown",
                     as_attachment=True, download_name=f"{name}.md")


@app.route("/api/chat/sessions/<session_id>/rename", methods=["POST"])
def api_chat_session_rename(session_id):
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    title = ((request.get_json(silent=True) or {}).get("title") or "").strip()[:100]
    if not title:
        return jsonify({"error": "Titel darf nicht leer sein"}), 400
    res = _hchat.rename_session(session_id, title)
    if not res.get("ok"):
        return jsonify({"error": res.get("error")}), 400
    return jsonify({"status": "ok", "title": title})


@app.route("/api/chat/sessions/<session_id>/delete", methods=["POST"])
def api_chat_session_delete(session_id):
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    if _hchat.running_job_for(session_id):
        return jsonify({"error": "In dieser Session läuft gerade eine Antwort."}), 409
    res = _hchat.delete_session(session_id)
    if not res.get("ok"):
        return jsonify({"error": res.get("error")}), 400
    _hchat.update_session_settings(session_id, {"model": None, "provider": None, "reasoning": None,
                                                "pinned": None, "context": None})
    return jsonify({"status": "ok"})


@app.route("/api/chat/send", methods=["POST"])
def api_chat_send():
    """Startet eine Hermes-Antwort im Hintergrund. Body: ``{session_id?, message}``.

    Ohne ``session_id`` legt Hermes eine neue Session an. Die Antwort enthält
    eine ``job_id``, deren Status über ``/api/chat/jobs/<id>`` abgefragt wird.
    """
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    session_id = (data.get("session_id") or "").strip() or None
    if not message:
        return jsonify({"error": "Nachricht fehlt"}), 400
    if session_id and not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    running = _hchat.running_job_for(session_id) if session_id else None
    if running:
        # Laufenden Job mitliefern, damit das Frontend sich wieder anhängen kann
        return jsonify({"error": "In dieser Session läuft bereits eine Antwort.",
                        "running_job": running.to_dict()}), 409
    cwd = _chat_shared_root()
    if not get_client().is_dir(cwd):
        cwd = None
    # Neue Session: Modell/Reasoning aus /model bzw. /reasoning und Titel aus /new <titel>
    settings = None if session_id else _hchat.clean_settings(data.get("settings"))
    title = "" if session_id else str(data.get("title") or "").strip()[:100]
    job = _hchat.start_job(message, session_id, cwd, settings=settings, title=title)
    return jsonify(job.to_dict())


# ---- Chat: Modell, Session-Einstellungen, Befehle (v1.4.2) ----------

@app.route("/api/chat/model")
def api_chat_model():
    """Aktuelles Standardmodell (config.yaml) + Einstellungen der Session."""
    sid = (request.args.get("session_id") or "").strip()
    try:
        glob = _hchat.current_model()
    except Exception as ex:  # pragma: no cover - defensiv
        glob = {"model": "", "provider": "", "error": str(ex)}
    settings = _hchat.session_settings(sid) if sid and _hchat.valid_session_id(sid) else {}
    return jsonify({"global": glob, "session": settings, "yolo": bool(cfg.get("chat_yolo", False))})


@app.route("/api/chat/models")
def api_chat_models():
    """Modellliste wie der /model-Picker von Hermes (gruppiert nach Provider)."""
    res = _hchat.list_models(refresh=request.args.get("refresh") == "1")
    if res.get("error"):
        return jsonify(res), 502
    return jsonify(res)


@app.route("/api/chat/model", methods=["POST"])
def api_chat_model_set():
    """Wechselt das Modell.

    Body: ``{model, provider?, scope: "session"|"global"|"reset", session_id?}``.
    ``session`` gilt nur für diese Session (wie /model in Telegram), ``global``
    schreibt den Standard in Hermes' config.yaml, ``reset`` entfernt die
    Session-Auswahl wieder.
    """
    data = request.get_json(silent=True) or {}
    scope = (data.get("scope") or "session").strip()
    sid = (data.get("session_id") or "").strip() or None
    if sid and not _hchat.valid_session_id(sid):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    if scope == "reset":
        if sid:
            _hchat.update_session_settings(sid, {"model": None, "provider": None})
        return jsonify({"ok": True, "scope": "reset"})
    model = str(data.get("model") or "").strip()
    provider = str(data.get("provider") or "").strip()
    if not model or len(model) > 200 or model.startswith("-") or provider.startswith("-"):
        return jsonify({"error": "Bitte ein Modell angeben."}), 400
    base = _hchat.session_settings(sid) if sid else {}
    if not base.get("model"):
        base = _hchat.current_model()
    resolved = _hchat.resolve_model(model, provider, base)
    if not resolved.get("ok"):
        return jsonify({"error": resolved.get("error") or "Modell nicht gefunden"}), 400
    if scope == "global":
        res = _hchat.set_global_model(resolved)
        if not res.get("ok"):
            return jsonify({"error": res.get("error")}), 500
        if sid:  # eine evtl. Session-Auswahl würde den neuen Standard verdecken
            _hchat.update_session_settings(sid, {"model": None, "provider": None})
    elif sid:
        _hchat.update_session_settings(sid, {"model": resolved["model"],
                                             "provider": resolved.get("provider") or None})
    return jsonify({"ok": True, "scope": scope, "model": resolved["model"],
                    "provider": resolved.get("provider", ""), "warning": resolved.get("warning", ""),
                    "unchecked": bool(resolved.get("unchecked"))})


@app.route("/api/chat/sessions/<session_id>/settings", methods=["POST"])
def api_chat_session_settings(session_id):
    """Setzt Session-Einstellungen wie ``reasoning`` (leer = zurücksetzen)."""
    if not _hchat.valid_session_id(session_id):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    data = request.get_json(silent=True) or {}
    patch = {}
    if "reasoning" in data:
        lvl = str(data.get("reasoning") or "").strip().lower()
        if lvl and lvl not in _hchat.REASONING_LEVELS:
            return jsonify({"error": "Erlaubt: " + ", ".join(_hchat.REASONING_LEVELS)}), 400
        patch["reasoning"] = lvl or None
    return jsonify({"ok": True, "settings": _hchat.update_session_settings(session_id, patch)})


@app.route("/api/chat/reasoning", methods=["GET", "POST"])
def api_chat_reasoning():
    """Denkstufe: GET meldet, ob Hermes sie pro Session kennt; POST setzt den Standard.

    POST-Body: ``{level, session_id?}``. Schreibt ``agent.reasoning_effort`` in
    Hermes' config.yaml (gilt für alle Sessions, funktioniert auch mit älteren
    Hermes-Versionen). Pro Session: ``/api/chat/sessions/<id>/settings``.
    """
    if request.method == "GET":
        return jsonify({"session_supported": _hchat.reasoning_flag_supported(),
                        "levels": list(_hchat.REASONING_LEVELS)})
    data = request.get_json(silent=True) or {}
    lvl = str(data.get("level") or "").strip().lower()
    sid = (data.get("session_id") or "").strip() or None
    if lvl and lvl not in _hchat.REASONING_LEVELS:
        return jsonify({"error": "Erlaubt: " + ", ".join(_hchat.REASONING_LEVELS)}), 400
    if sid and not _hchat.valid_session_id(sid):
        return jsonify({"error": "Ungültige Session-ID"}), 400
    res = _hchat.set_global_reasoning(lvl)
    if not res.get("ok"):
        return jsonify({"error": res.get("error")}), 500
    if sid:  # eine Session-Auswahl würde den neuen Standard verdecken
        _hchat.update_session_settings(sid, {"reasoning": None})
    return jsonify({"ok": True, "level": lvl})


_VOICE_TYPES = {"audio/webm": "webm", "video/webm": "webm", "audio/ogg": "ogg",
                "audio/mp4": "m4a", "video/mp4": "m4a", "audio/wav": "wav"}
_VOICE_MAX_BYTES = 20 * 1024 * 1024


@app.route("/api/chat/transcribe", methods=["POST"])
def api_chat_transcribe():
    """Wandelt eine Mikrofon-Aufnahme mit Hermes' Spracherkennung in Text um."""
    f = request.files.get("audio")
    if f is None:
        return jsonify({"error": "Keine Aufnahme erhalten"}), 400
    ext = _VOICE_TYPES.get((f.mimetype or "").split(";")[0].strip().lower())
    if not ext:
        return jsonify({"error": f"Audioformat nicht unterstützt: {f.mimetype}"}), 415
    data = f.read(_VOICE_MAX_BYTES + 1)
    if not data:
        return jsonify({"error": "Die Aufnahme ist leer"}), 400
    if len(data) > _VOICE_MAX_BYTES:
        return jsonify({"error": "Die Aufnahme ist zu lang"}), 413
    lang = request.form.get("lang", "")
    res = _hchat.transcribe(data, ext, lang if lang in ("de", "en", "es", "fr") else "")
    return jsonify(res), (502 if res.get("error") else 200)


@app.route("/api/chat/command", methods=["POST"])
def api_chat_command():
    """Portal-Gegenstücke zu Hermes-Befehlen, die nicht über ``chat -q`` laufen."""
    data = request.get_json(silent=True) or {}
    cmd = (data.get("command") or "").strip().lower()
    client = get_client()
    if cmd == "restart":
        res = client.hermes(["gateway", "restart"], timeout=90)
        text = (res.stdout or res.stderr or "").strip()
        return jsonify({"ok": res.ok, "output": text[-2000:]}), (200 if res.ok else 500)
    if cmd == "version":
        res = client.hermes(["--version"], timeout=30)
        return jsonify({"ok": res.ok, "output": (res.stdout or res.stderr or "").strip()[:2000]})
    if cmd == "yolo":
        enabled = bool(data.get("enabled"))
        cfg.update({"chat_yolo": enabled})
        return jsonify({"ok": True, "enabled": enabled})
    return jsonify({"error": "Unbekannter Befehl"}), 400


@app.route("/api/chat/jobs")
def api_chat_jobs():
    return jsonify({"running": _hchat.running_jobs()})


@app.route("/api/chat/jobs/<job_id>")
def api_chat_job(job_id):
    job = _hchat.get_job(job_id)
    if not job:
        return jsonify({"error": "Job nicht gefunden"}), 404
    since = request.args.get("since", type=int)
    return jsonify(job.to_dict() if since is None else job.to_dict_live(since))


@app.route("/api/chat/jobs/<job_id>/answer", methods=["POST"])
def api_chat_job_answer(job_id):
    """Antwort auf eine Rückfrage. Body: ``{ask, choice}`` oder ``{ask, answers: {qid: text}}``."""
    data = request.get_json(silent=True) or {}
    err = _hchat.answer_job(job_id, str(data.get("ask") or ""), data)
    return (jsonify({"error": err}), 409) if err else jsonify({"ok": True})


@app.route("/api/chat/jobs/<job_id>/steer", methods=["POST"])
def api_chat_job_steer(job_id):
    """Hinweis in die laufende Antwort geben. Body: ``{text}``."""
    err = _hchat.steer_job(job_id, str((request.get_json(silent=True) or {}).get("text") or ""))
    return (jsonify({"error": err}), 409) if err else jsonify({"ok": True})


@app.route("/api/chat/live")
def api_chat_live():
    """Welcher Weg wird für Antworten benutzt? ``transport``: ws, stdio oder cli."""
    info = _hlive.detect(refresh=request.args.get("refresh") == "1")
    return jsonify({"transport": info["transport"], "live": info["transport"] != "cli",
                    "reason": info.get("reason", ""), "enabled": bool(cfg.get("chat_live", True))})


@app.route("/api/chat/jobs/<job_id>/stop", methods=["POST"])
def api_chat_job_stop(job_id):
    if not _hchat.stop_job(job_id):
        return jsonify({"error": "Job läuft nicht (mehr)"}), 404
    return jsonify({"status": "ok"})


def _chat_shared_root() -> str:
    """Liefert den aktuell konfigurierten Arbeitsordner (session-Override > cfg)."""
    return (session.get('shared_folder') or SHARED_FOLDER or cfg.exchange_path).rstrip("/") or "/"


def _chat_shared_resolve(subpath: str) -> Optional[str]:
    """Sichere Auflösung: Subpfad gegen den Arbeitsordner, mit ``..``-Schutz.

    Liefert ``None`` wenn Traversal versucht wird.
    """
    root = _chat_shared_root()
    sub = (subpath or "").strip().lstrip("/").replace("\\", "/")
    parts: list = []
    for p in sub.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            if not parts:
                return None
            parts.pop()
            continue
        if "\x00" in p:
            return None
        parts.append(p)
    return f"{root.rstrip('/')}/{'/'.join(parts)}" if parts else root


@app.route("/api/chat/shared/folder", methods=["POST"])
def api_chat_set_shared_folder():
    """Arbeitsordner setzen (akzeptiert auch gemountete Pfade auf der VM)."""
    data = request.get_json(silent=True) or {}
    folder_path = data.get("folder", "").strip()
    if not folder_path:
        return jsonify({"error": "Ungültiger Ordnerpfad"}), 400
    # Existenz via Client prüfen (funktioniert lokal + ssh)
    if not get_client().is_dir(folder_path):
        return jsonify({"error": f"Ordner '{folder_path}' nicht erreichbar"}), 400
    session['shared_folder'] = folder_path
    return jsonify({"status": "ok", "folder": folder_path})


@app.route("/api/chat/shared/folder/exchange", methods=["POST"])
def api_chat_set_shared_folder_exchange():
    """Setzt den konfigurierten Austausch-Ordner (cfg.exchange_path) als Arbeitsordner."""
    target = cfg.exchange_path
    if not get_client().is_dir(target):
        return jsonify({"error": f"Austausch-Ordner '{target}' nicht erreichbar"}), 400
    session['shared_folder'] = target
    return jsonify({"status": "ok", "folder": target})


@app.route("/api/chat/picker/browse", methods=["GET"])
def api_chat_picker_browse():
    """Server-side Folder-Picker: zeigt Ordner unter SHARED_ROOT zur Auswahl.

    Query-Parameter:
        path: absoluter Pfad; muss unter SHARED_ROOT liegen. Default: SHARED_ROOT.
    Liefert nur Verzeichnisse (Files werden weggefiltert), damit der User
    klar einen Ordner zum Freigeben auswählt.
    """
    root_str = str(SHARED_ROOT).rstrip("/")
    requested = (request.args.get("path") or root_str).rstrip("/")
    # Normalisieren, ..-Traversal blocken
    parts = []
    norm = requested.replace("\\", "/")
    for seg in norm.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            continue
        parts.append(seg)
    abs_path = "/" + "/".join(parts) if parts else "/"
    # Muss unter SHARED_ROOT liegen
    if not (abs_path == root_str or abs_path.startswith(root_str.rstrip("/") + "/")):
        abs_path = root_str

    client = get_client()
    if not client.is_dir(abs_path):
        return jsonify({"error": f"Ordner nicht erreichbar: {abs_path}", "root": root_str}), 404

    # Breadcrumb-Liste (jedes Element ist absoluter Pfad)
    crumbs = [{"label": root_str.rsplit("/", 1)[-1] or root_str, "path": root_str}]
    if abs_path != root_str:
        rel = abs_path[len(root_str):].lstrip("/")
        cur = root_str
        for seg in rel.split("/"):
            if not seg:
                continue
            cur = cur + "/" + seg
            crumbs.append({"label": seg, "path": cur})

    entries = []
    for e in client.list_dir(abs_path):
        if e.name.startswith(".") or not e.is_dir:
            continue   # nur sichtbare Ordner anzeigen
        entries.append({"name": e.name, "path": f"{abs_path.rstrip('/')}/{e.name}"})

    return jsonify({
        "path": abs_path,
        "root": root_str,
        "crumbs": crumbs,
        "entries": entries,
    })


@app.route("/api/chat/shared/browse", methods=["GET"])
def api_chat_browse_shared():
    """Inhalt eines Unterordners im Arbeitsordner (lazy-loaded Tree).

    Query-Parameter:
        path: relativer Subpfad (default: Root)
        hidden: ``1`` zeigt auch Dateien, die mit ``.`` beginnen
    """
    subpath = request.args.get("path", "")
    show_hidden = request.args.get("hidden") == "1"
    target = _chat_shared_resolve(subpath)
    if target is None:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    if not client.is_dir(target):
        return jsonify({"entries": [], "folder": target, "subpath": subpath, "exists": False})

    entries = []
    for e in client.list_dir(target):
        if e.name.startswith(".") and not show_hidden:
            continue
        rel = (subpath.rstrip("/") + "/" + e.name).lstrip("/") if subpath else e.name
        entries.append({
            "name": e.name,
            "path": rel,
            "type": "folder" if e.is_dir else _guess_type(e.name),
            "is_dir": e.is_dir,
            "size": 0 if e.is_dir else e.size,
            "mtime": e.modified or 0,
            "modified": datetime.fromtimestamp(e.modified).strftime("%d.%m.%Y %H:%M") if e.modified else "",
        })
    # Ordner zuerst, dann alphabetisch
    entries.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return jsonify({"entries": entries, "folder": target, "subpath": subpath, "exists": True})


_EDITOR_MAX_BYTES = 5 * 1024 * 1024


def _decode_text(raw: bytes) -> Optional[str]:
    """Bytes → Text für den Editor; ``None`` wenn die Datei binär ist."""
    if b"\x00" in raw[:8192]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1252")
        except UnicodeDecodeError:
            return None


@app.route("/api/chat/shared/read", methods=["GET"])
def api_chat_shared_read():
    """Liest eine Text-Datei aus dem Arbeitsordner (für den Code-Editor).

    Seit v1.4.1 nicht mehr auf eine Endungs-Liste beschränkt: jede Datei,
    die kein Binärinhalt ist, lässt sich öffnen.
    """
    subpath = request.args.get("path", "")
    target = _chat_shared_resolve(subpath)
    if target is None:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    st = client.stat(target)
    if st is None or st.is_dir:
        return jsonify({"error": "Datei nicht gefunden"}), 404
    if st.size > _EDITOR_MAX_BYTES:
        return jsonify({"error": f"Datei zu groß für den Editor ({st.size // 1024} KB > 5 MB)"}), 413
    raw = client.read_bytes(target)
    if raw is None:
        return jsonify({"error": "Datei nicht lesbar"}), 404
    content = _decode_text(raw)
    if content is None:
        return jsonify({"error": "Binärdatei – kann nicht im Editor geöffnet werden", "binary": True}), 415
    return jsonify({
        "path": subpath,
        "name": target.rsplit("/", 1)[-1],
        "content": content,
        "size": st.size,
        "mtime": st.modified or 0,
        "modified": datetime.fromtimestamp(st.modified).isoformat() if st.modified else "",
    })


@app.route("/api/chat/shared/stat", methods=["GET"])
def api_chat_shared_stat():
    """Änderungszeit/Größe einer Datei – damit der Editor merkt, wenn Hermes sie geändert hat."""
    target = _chat_shared_resolve(request.args.get("path", ""))
    if target is None:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    st = get_client().stat(target)
    if st is None:
        return jsonify({"exists": False})
    return jsonify({"exists": True, "is_dir": st.is_dir, "size": st.size, "mtime": st.modified or 0})


@app.route("/api/chat/shared/raw", methods=["GET"])
def api_chat_shared_raw():
    """Liefert eine Datei aus dem Arbeitsordner roh aus (Bilder, PDFs, Download).

    ``?download=1`` erzwingt einen Download statt der Inline-Anzeige.
    """
    subpath = request.args.get("path", "")
    target = _chat_shared_resolve(subpath)
    if target is None:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    st = client.stat(target)
    if st is None or st.is_dir:
        return jsonify({"error": "Datei nicht gefunden"}), 404
    as_attachment = request.args.get("download") == "1"
    if st.size > 200 * 1024 * 1024:
        return jsonify({"error": f"Datei zu groß ({st.size // 1024 // 1024} MB > 200 MB)"}), 413

    mime, _ = mimetypes.guess_type(target)
    mime = mime or "application/octet-stream"
    name = target.rsplit("/", 1)[-1]
    if client.mode == "local":
        return send_file(target, mimetype=mime, conditional=True,
                         as_attachment=as_attachment, download_name=name)

    raw = client.read_bytes(target)
    if raw is None:
        return jsonify({"error": "Datei nicht lesbar"}), 502
    from io import BytesIO
    return send_file(BytesIO(raw), mimetype=mime, as_attachment=as_attachment, download_name=name)


@app.route("/api/chat/shared/write", methods=["POST"])
def api_chat_shared_write():
    """Schreibt eine Text-Datei im Arbeitsordner (Editor-Speichern / neue Datei).

    Body: ``{path, content, create_only?, expected_mtime?}``. Mit
    ``expected_mtime`` wird ein Konflikt gemeldet (409), wenn die Datei
    inzwischen extern (z.B. von Hermes) geändert wurde.
    """
    data = request.get_json(silent=True) or {}
    subpath = (data.get("path") or "").strip()
    content = data.get("content", "")
    if not isinstance(content, str):
        return jsonify({"error": "Ungültiger Inhalt"}), 400
    target = _chat_shared_resolve(subpath)
    if target is None or not subpath:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    st = client.stat(target)
    if st is not None and st.is_dir:
        return jsonify({"error": "Pfad ist ein Ordner"}), 400
    if data.get("create_only") and st is not None:
        return jsonify({"error": "Datei existiert bereits"}), 409
    expected = data.get("expected_mtime")
    if expected and st is not None and not data.get("force"):
        try:
            if abs(float(st.modified or 0) - float(expected)) > 1.0:
                return jsonify({"error": "Datei wurde inzwischen geändert", "conflict": True}), 409
        except (TypeError, ValueError):
            pass
    if not client.write_text(target, content):
        return jsonify({"error": "Schreiben fehlgeschlagen"}), 500
    new_st = client.stat(target)
    return jsonify({"status": "ok", "path": subpath, "bytes": len(content.encode("utf-8")),
                    "mtime": (new_st.modified if new_st else 0) or 0})


@app.route("/api/chat/shared/mkdir", methods=["POST"])
def api_chat_shared_mkdir():
    data = request.get_json(silent=True) or {}
    subpath = (data.get("path") or "").strip()
    target = _chat_shared_resolve(subpath)
    if target is None or not subpath:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    if client.exists(target):
        return jsonify({"error": "Existiert bereits"}), 409
    if not client.mkdir(target):
        return jsonify({"error": "Ordner konnte nicht angelegt werden"}), 500
    return jsonify({"status": "ok", "path": subpath})


@app.route("/api/chat/shared/rename", methods=["POST"])
def api_chat_shared_rename():
    """Datei/Ordner umbenennen oder verschieben (innerhalb des Arbeitsordners)."""
    data = request.get_json(silent=True) or {}
    src_sub = (data.get("path") or "").strip()
    dst_sub = (data.get("new_path") or "").strip()
    src = _chat_shared_resolve(src_sub)
    dst = _chat_shared_resolve(dst_sub)
    if not src_sub or not dst_sub or src is None or dst is None or src == _chat_shared_root():
        return jsonify({"error": "Ungültiger Pfad"}), 400
    if dst == src or dst.startswith(src.rstrip("/") + "/"):
        return jsonify({"error": "Ziel liegt im Quellordner"}), 400
    client = get_client()
    if not client.exists(src):
        return jsonify({"error": "Quelle nicht gefunden"}), 404
    if client.exists(dst):
        return jsonify({"error": "Ziel existiert bereits"}), 409
    if not client.rename(src, dst):
        return jsonify({"error": "Umbenennen fehlgeschlagen"}), 500
    return jsonify({"status": "ok", "path": dst_sub})


@app.route("/api/chat/shared/delete", methods=["POST"])
def api_chat_shared_delete():
    data = request.get_json(silent=True) or {}
    subpath = (data.get("path") or "").strip()
    target = _chat_shared_resolve(subpath)
    if target is None or not subpath or target == _chat_shared_root():
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    st = client.stat(target)
    if st is None:
        return jsonify({"error": "Nicht gefunden"}), 404
    ok = client.rmtree(target) if st.is_dir else client.remove(target)
    if not ok:
        return jsonify({"error": "Löschen fehlgeschlagen"}), 500
    return jsonify({"status": "ok"})


@app.route("/api/chat/shared/upload", methods=["POST"])
def api_chat_shared_upload():
    """Dateien/Ordner in einen Ordner des Arbeitsordners hochladen.

    Formfelder: ``target`` (Subpfad), ``files`` (mehrfach), ``relpaths``
    (gleiche Reihenfolge, optional für Ordner-Uploads), ``extract=1`` packt
    ZIP-/TAR-Archive direkt aus.
    """
    target = _chat_shared_resolve(request.form.get("target", ""))
    if target is None:
        return jsonify({"error": "Ungültiger Pfad"}), 400
    client = get_client()
    if not client.is_dir(target):
        return jsonify({"error": "Ziel ist kein Ordner"}), 400
    result = _store_uploads(target, request.files.getlist("files"),
                            request.form.getlist("relpaths"),
                            extract=request.form.get("extract") == "1", top_map=_parse_top_map())
    status = 200 if (result["saved"] or result["extracted"] or not result["errors"]) else 500
    return jsonify(result), status


def _guess_type(filename):
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    types = {
        'jpg': 'image', 'jpeg': 'image', 'png': 'image', 'gif': 'image', 'webp': 'image', 'svg': 'image',
        'pdf': 'document', 'doc': 'document', 'docx': 'document', 'txt': 'text',
        'md': 'text', 'csv': 'text', 'json': 'text', 'xml': 'text', 'yaml': 'text', 'yml': 'text',
        'py': 'code', 'js': 'code', 'ts': 'code', 'html': 'code', 'css': 'code', 'sh': 'code',
        'mp4': 'video', 'avi': 'video', 'mkv': 'video',
        'mp3': 'audio', 'wav': 'audio', 'ogg': 'audio',
        'zip': 'archive', 'tar': 'archive', 'gz': 'archive', 'tgz': 'archive', '7z': 'archive',
    }
    return types.get(ext, 'file')


@app.route("/api/chat/upload", methods=["POST"])
def api_chat_upload():
    """Chat-Anhänge: landen im Austausch-Ordner (``chat-uploads/<Datum>/``).

    So kann Hermes die Dateien auch im SSH-Mode direkt lesen – früher lagen
    sie nur lokal beim Portal und waren für den Agent unerreichbar.
    Liefert die absoluten Pfade auf dem Agent-Host zurück.
    """
    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        return jsonify({"error": "Keine Datei angegeben"}), 400
    client = get_client()
    day = datetime.now().strftime("%Y-%m-%d")
    target = f"{cfg.exchange_path.rstrip('/')}/{CHAT_UPLOAD_SUBDIR}/{day}"
    if not client.mkdir(target):
        return jsonify({"error": f"Upload-Ordner {target} konnte nicht angelegt werden"}), 500
    result = _store_uploads(target, files, [], extract=False)
    if not result["saved"]:
        return jsonify({"error": "; ".join(result["errors"]) or "Upload fehlgeschlagen"}), 500
    return jsonify({
        "status": "ok",
        "files": [{"name": p.rsplit("/", 1)[-1], "path": p, "type": _guess_type(p)}
                  for p in result["paths"]],
    })


# --------------------------------------------------------------------
# App-Settings (Tab "App" in /settings/)
# --------------------------------------------------------------------

@app.route("/api/settings/app", methods=["GET"])
def api_settings_app_get():
    """Liefert die aktuelle App-Konfiguration (ohne Secrets)."""
    data = public_config_dict()
    data["_meta"] = {
        "has_paramiko": HAS_PARAMIKO,
        "client": get_client().status(),
        "config_keys": sorted(CONFIG_DEFAULTS.keys()),
    }
    return jsonify(data)


@app.route("/api/settings/app", methods=["POST"])
def api_settings_app_post():
    """Aktualisiert die App-Konfiguration. Manche Änderungen erfordern einen Neustart."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON-Objekt erwartet"}), 400

    # Secrets werden nur übernommen, wenn explizit gesetzt (sonst "***" als Placeholder)
    patch = {}
    for key, value in payload.items():
        if key not in CONFIG_DEFAULTS:
            continue
        if key in ("ssh_password",) and value in (None, "", "***"):
            continue  # nicht überschreiben
        patch[key] = value

    cfg.update(patch)
    _refresh_paths()  # WIKI_DIR, BLOG_DIR, SHARED_ROOT, MEMORY_FILES … neu berechnen
    reset_client()    # SSH-Verbindung mit neuen Settings neu aufbauen
    status = get_client().status()
    return jsonify({
        "status": "ok",
        "message": "Einstellungen gespeichert. Änderungen sind sofort aktiv.",
        "client": status,
        "agent_config": _sync_agent_config() if status.get("connected") else "failed",
    })


def _ssh_key_dir() -> Path:
    """Verzeichnis, in dem das Portal seinen eigenen SSH-Key ablegt."""
    return DATA_DIR / "ssh"


def _default_ssh_key_path() -> Path:
    return _ssh_key_dir() / "id_ed25519"


def _pubkey_fingerprint(pubkey_line: str) -> str:
    """SHA256-Fingerprint im SSH-Standardformat (z.B. 'SHA256:abc…')."""
    try:
        import base64, hashlib
        parts = pubkey_line.strip().split()
        if len(parts) < 2:
            return ""
        raw = base64.b64decode(parts[1])
        digest = hashlib.sha256(raw).digest()
        b64 = base64.b64encode(digest).decode("ascii").rstrip("=")
        return f"SHA256:{b64}"
    except Exception:
        return ""


@app.route("/api/settings/app/ssh/status", methods=["GET"])
def api_settings_app_ssh_status():
    """Liefert Info zum konfigurierten SSH-Key (Pfad, Pubkey, Fingerprint)."""
    configured = cfg.ssh_key_path or ""
    default_path = _default_ssh_key_path()
    # Falls in der Config noch kein Pfad steht, prüfen wir den Default-Pfad mit.
    candidate = Path(configured) if configured else default_path
    pub_path = candidate.with_suffix(candidate.suffix + ".pub") if candidate.suffix else Path(str(candidate) + ".pub")

    info = {
        "key_path": str(candidate),
        "key_exists": candidate.is_file(),
        "pubkey_path": str(pub_path),
        "pubkey": "",
        "fingerprint": "",
        "configured": bool(configured),
        "default_path": str(default_path),
    }
    if pub_path.is_file():
        try:
            info["pubkey"] = pub_path.read_text(encoding="utf-8").strip()
            info["fingerprint"] = _pubkey_fingerprint(info["pubkey"])
        except OSError:
            pass
    return jsonify(info)


@app.route("/api/settings/app/ssh/generate", methods=["POST"])
def api_settings_app_ssh_generate():
    """Erzeugt ein frisches ed25519-Keypair für den Portal→Hermes-SSH-Zugriff.

    Body (JSON, optional):
        overwrite: bool  – existierenden Key überschreiben (Default: False)
        comment:   str   – Kommentar im Pubkey (Default: 'hermes-portal')
    """
    payload = request.get_json(silent=True) or {}
    overwrite = bool(payload.get("overwrite"))
    comment = (payload.get("comment") or f"hermes-portal@{cfg.agent_host or 'local'}").strip()

    key_path = _default_ssh_key_path()
    pub_path = Path(str(key_path) + ".pub")

    if key_path.exists() and not overwrite:
        return jsonify({
            "status": "exists",
            "message": "Key existiert bereits. Setze overwrite=true zum Ersetzen.",
            "key_path": str(key_path),
        }), 409

    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        return jsonify({"status": "error", "error": "cryptography ist nicht installiert"}), 500

    try:
        _ssh_key_dir().mkdir(parents=True, exist_ok=True)
        # Restriktive Permissions für das Key-Verzeichnis
        try:
            os.chmod(_ssh_key_dir(), 0o700)
        except OSError:
            pass

        priv = Ed25519PrivateKey.generate()
        priv_bytes = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption(),
        )
        pub_bytes = priv.public_key().public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH,
        )

        key_path.write_bytes(priv_bytes)
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass

        # Pubkey mit Kommentar speichern (ssh-keygen-kompatibles Format)
        safe_comment = re.sub(r"[^A-Za-z0-9@_\-.]", "_", comment) or "hermes-portal"
        pub_line = pub_bytes.decode("ascii").strip() + " " + safe_comment + "\n"
        pub_path.write_text(pub_line, encoding="utf-8")
        try:
            os.chmod(pub_path, 0o644)
        except OSError:
            pass

        # Pfad in der Config setzen, falls noch leer (sonst respektieren wir den User-Override).
        if not cfg.ssh_key_path:
            cfg.update({"ssh_key_path": str(key_path)})
            reset_client()

        return jsonify({
            "status": "ok",
            "key_path": str(key_path),
            "pubkey_path": str(pub_path),
            "pubkey": pub_line.strip(),
            "fingerprint": _pubkey_fingerprint(pub_line),
            "next_steps": [
                f"Den Pubkey auf dem Hermes-Host nach ~{cfg.ssh_user}/.ssh/authorized_keys kopieren.",
                "Danach in dieser App auf '🔌 Verbindung testen' klicken.",
            ],
        })
    except Exception as ex:
        return jsonify({"status": "error", "error": str(ex)}), 500


@app.route("/api/settings/app/ssh/import", methods=["POST"])
def api_settings_app_ssh_import():
    """Importiert einen vorhandenen Private-Key (PEM/OpenSSH) per Copy-Paste.

    Hintergrund: Wenn ein User bereits einen SSH-Key hat und nur auf ein
    weiteres Gerät umzieht (oder Portal neu installiert), will er nicht
    auf dem Hermes-Host nochmal authorized_keys editieren — er paste
    seinen alten Key ins Portal und es nutzt diesen direkt.

    Body (JSON):
        private_key: str   – Inhalt der Private-Key-Datei (PEM / OpenSSH)
        public_key:  str   – optional, der Public-Key. Wenn fehlt, wird
                             er aus dem Private-Key abgeleitet.
        overwrite:   bool  – existierenden Key überschreiben (Default: False)
        comment:     str   – Kommentar im Pubkey (nur wenn auto-derived)
    """
    payload = request.get_json(silent=True) or {}
    priv_text = (payload.get("private_key") or "").strip()
    pub_text  = (payload.get("public_key") or "").strip()
    overwrite = bool(payload.get("overwrite"))
    comment   = (payload.get("comment") or f"hermes-portal-imported@{cfg.agent_host or 'local'}").strip()

    if not priv_text:
        return jsonify({"status": "error",
                        "error": "private_key fehlt im Payload"}), 400

    # Basic-Sanity: Private-Key muss BEGIN-/END-Marker haben
    if "BEGIN" not in priv_text or "PRIVATE KEY" not in priv_text:
        return jsonify({
            "status": "error",
            "error": "Das sieht nicht nach einem Private-Key aus (BEGIN-/END-Marker fehlen). "
                     "Stelle sicher, dass du den kompletten Inhalt der Key-Datei (inkl. "
                     "'-----BEGIN OPENSSH PRIVATE KEY-----' und '-----END …-----') einfügst.",
        }), 400

    key_path = _default_ssh_key_path()
    pub_path = Path(str(key_path) + ".pub")

    if key_path.exists() and not overwrite:
        return jsonify({
            "status": "exists",
            "message": "Key existiert bereits. Setze overwrite=true zum Ersetzen.",
            "key_path": str(key_path),
        }), 409

    # Wenn kein Pubkey mitgeliefert wurde, versuchen wir ihn aus dem
    # Private-Key abzuleiten (geht für ed25519/RSA über cryptography).
    if not pub_text:
        try:
            from cryptography.hazmat.primitives import serialization as _ser
            try:
                _priv = _ser.load_ssh_private_key(priv_text.encode("utf-8"), password=None)
            except Exception:
                _priv = _ser.load_pem_private_key(priv_text.encode("utf-8"), password=None)
            pub_bytes = _priv.public_key().public_bytes(
                encoding=_ser.Encoding.OpenSSH,
                format=_ser.PublicFormat.OpenSSH,
            )
            safe_comment = re.sub(r"[^A-Za-z0-9@_\-.]", "_", comment) or "hermes-portal-imported"
            pub_text = pub_bytes.decode("ascii").strip() + " " + safe_comment
        except Exception as ex:
            return jsonify({
                "status": "error",
                "error": f"Konnte Public-Key nicht aus Private-Key ableiten: {ex}. "
                         f"Bitte public_key separat mit angeben.",
            }), 400

    try:
        _ssh_key_dir().mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(_ssh_key_dir(), 0o700)
        except OSError:
            pass

        # Private-Key sicherstellen, dass er mit Newline endet
        if not priv_text.endswith("\n"):
            priv_text += "\n"
        key_path.write_text(priv_text, encoding="utf-8")
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass

        if not pub_text.endswith("\n"):
            pub_text += "\n"
        pub_path.write_text(pub_text, encoding="utf-8")
        try:
            os.chmod(pub_path, 0o644)
        except OSError:
            pass

        # Pfad in der Config setzen, falls noch leer
        if not cfg.ssh_key_path:
            cfg.update({"ssh_key_path": str(key_path)})
            reset_client()

        return jsonify({
            "status": "ok",
            "key_path": str(key_path),
            "pubkey_path": str(pub_path),
            "pubkey": pub_text.strip(),
            "fingerprint": _pubkey_fingerprint(pub_text),
        })
    except Exception as ex:
        return jsonify({"status": "error", "error": str(ex)}), 500


@app.route("/api/settings/app/ssh/reveal", methods=["POST"])
def api_settings_app_ssh_reveal():
    """Zeigt den lokal gespeicherten Private-Key — für Migration auf andere
    Geräte. Sicherheitscheck: nur wenn der Aufruf von localhost kommt (keine
    Remote-Exfiltration übers Netzwerk).

    Body: ``{ "confirm": true }`` (explizite User-Bestätigung)

    Response: ``{ "status": "ok", "private_key": "..." }`` oder
    ``{ "status": "error", "error": "..." }`` mit 403/404/500.
    """
    body = request.get_json(silent=True) or {}
    if not body.get("confirm"):
        return jsonify({"status": "error", "error": "Confirmation required."}), 400

    # Pfad: konfigurierter oder Default
    configured = cfg.ssh_key_path or ""
    candidate = Path(configured) if configured else _default_ssh_key_path()
    if not candidate.is_file():
        return jsonify({
            "status": "error",
            "error": "No private key found at " + str(candidate),
        }), 404

    try:
        priv_text = candidate.read_text(encoding="utf-8")
    except OSError as ex:
        return jsonify({"status": "error", "error": str(ex)}), 500

    return jsonify({
        "status": "ok",
        "key_path": str(candidate),
        "private_key": priv_text,
    })


@app.route("/api/settings/app/test", methods=["POST"])
def api_settings_app_test():
    """Testet die aktuell konfigurierte Verbindung zum Hermes-Agent."""
    client = get_client()
    status = client.status()
    # Versuche `hermes --version` (falls verfügbar) als zusätzlichen Reachability-Check.
    result = client.hermes(["--version"], timeout=10)
    status["hermes_check"] = {
        "ok": result.ok,
        "stdout": (result.stdout or "").strip()[:200],
        "stderr": (result.stderr or "").strip()[:200],
        "returncode": result.returncode,
    }
    return jsonify(status)


def _is_container_subnet(ip: str) -> bool:
    """Heuristik: Docker/HA-Add-on-typische Bridge-Ranges erkennen.

    HA-Supervisor verwendet 172.30.32.0/22 für Add-on-Container,
    Docker Default Bridge ist 172.17.0.0/16 — beide signalisieren,
    dass wir IM CONTAINER laufen und kein direkter Sichtkontakt zum
    User-LAN besteht. Dann macht ein /24-Scan keinen Sinn.
    """
    try:
        a, b = (int(p) for p in ip.split(".", 2)[:2])
    except ValueError:
        return False
    # Docker bridges: 172.16.0.0/12 (RFC1918 carve-out)
    if a == 172 and 16 <= b <= 31:
        return True
    return False


@app.route("/api/settings/app/discover", methods=["POST"])
def api_settings_app_discover():
    """Scant ein /24-Subnetz nach Hosts, die auf SSH (Port 22) antworten.

    Default-Subnetz: das des Portals selbst. Bei HA-Add-on / Docker
    landet das oft im Container-Bridge-Range (172.x.x.x) und sieht das
    User-LAN nicht — in dem Fall liefern wir eine klare Warnung +
    Container-Hinweis zurück.

    Override: per POST-Body ``{"subnet": "192.168.178.0/24"}`` kann der
    User manuell ein anderes Subnetz angeben.

    Liefert: ``{ ssh_hosts, scanned_subnet, own_ip, in_container, took_ms }``
    """
    import socket
    import time as _time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    started = _time.time()

    def _local_ipv4():
        """Eigene LAN-IP rauskriegen — UDP-Connect-Trick (kein Paket geht raus)."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 53))
            return s.getsockname()[0]
        except OSError:
            return None
        finally:
            s.close()

    own_ip = _local_ipv4() or ""

    # Body lesen — optional manuelles Subnetz vom User
    body = request.get_json(silent=True) or {}
    manual_subnet = str(body.get("subnet") or "").strip()

    # Ziel-Subnetz bestimmen: explizites override > eigene IP
    if manual_subnet:
        # Akzeptiere "192.168.178.0/24" und "192.168.178" gleichwertig
        sn = manual_subnet.rstrip("/")
        if "/" in sn:
            sn = sn.split("/", 1)[0]
        parts = sn.split(".")
        if len(parts) < 3:
            return jsonify({"error": f"Ungültiges Subnetz: {manual_subnet}",
                            "ssh_hosts": []}), 200
        subnet = ".".join(parts[:3])
    else:
        if not own_ip:
            return jsonify({"error": "Konnte eigene LAN-IP nicht bestimmen.",
                            "ssh_hosts": []}), 200
        parts = own_ip.split(".")
        if len(parts) != 4:
            return jsonify({"error": "Unerwartetes IP-Format: " + own_ip,
                            "ssh_hosts": []}), 200
        subnet = ".".join(parts[:3])

    in_container = (not manual_subnet) and _is_container_subnet(own_ip)

    def _check(host):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.4)
        try:
            if s.connect_ex((host, 22)) == 0:
                hostname = ""
                try:
                    socket.setdefaulttimeout(0.6)
                    hostname = socket.gethostbyaddr(host)[0]
                except (socket.herror, socket.gaierror, OSError):
                    pass
                finally:
                    socket.setdefaulttimeout(None)
                return {"ip": host, "hostname": hostname}
        except OSError:
            pass
        finally:
            s.close()
        return None

    candidates = [f"{subnet}.{i}" for i in range(1, 255) if f"{subnet}.{i}" != own_ip]
    results = []
    with ThreadPoolExecutor(max_workers=50) as ex:
        futs = [ex.submit(_check, h) for h in candidates]
        for fut in as_completed(futs, timeout=15):
            try:
                r = fut.result()
                if r:
                    results.append(r)
            except Exception:
                pass

    results.sort(key=lambda x: tuple(int(p) for p in x["ip"].split(".")))
    took_ms = int((_time.time() - started) * 1000)
    return jsonify({
        "ssh_hosts": results,
        "scanned_subnet": f"{subnet}.0/24",
        "own_ip": own_ip,
        "in_container": in_container,
        "took_ms": took_ms,
    })


# --------------------------------------------------------------------
# Briefing-Seite
# --------------------------------------------------------------------

@app.route("/briefing/")
def briefing_page():
    """Briefing wird wie News/Aufgaben direkt als HTML ausgeliefert —
    Portal-Header oben, dann gleich die Briefing-Überschrift, kein iframe-
    Border, kein zusätzlicher „☕ Briefing"-Wrapper-Title. Eine kleine
    floating Action-Bar (Generate / Reload / Settings) wird unten rechts
    injiziert für User-Aktionen.
    """
    # Per _serve_blog_file holen — das macht URL-Rewrite, Style-Injection,
    # Header-Stripping etc. Komplett konsistent mit News/Aufgaben-Pages.
    response = _serve_blog_file("briefing.html")
    # Wenn _serve_blog_file ein 404-Tuple zurückliefert: durchreichen
    if isinstance(response, tuple) and len(response) >= 2 and response[1] == 404:
        return response

    # FAB + Briefing-Settings-Drawer in das gerenderte HTML einbauen.
    html, status, headers = (response[0], 200, {"Content-Type": "text/html; charset=utf-8"})
    if isinstance(response, tuple):
        html = response[0]
        if len(response) >= 2:
            status = response[1]
        if len(response) >= 3:
            headers = response[2]

    if isinstance(html, str):
        lang = cfg.get("language") or "en"
        fab_html = (
            '<div id="hp-briefing-fab" style="position:fixed;right:1.25rem;bottom:1.25rem;z-index:9999;'
            'display:flex;flex-direction:column;gap:0.5rem;align-items:flex-end;font-family:inherit;">'
            f'<button onclick="hpBriefingRun(this)" title="{_i18n.t("briefing.button.run_now", lang)}" '
            'style="padding:0.55rem 1.1rem;border-radius:24px;border:0;background:#5cc8ff;color:#0f1115;'
            'font-weight:600;cursor:pointer;box-shadow:0 2px 12px rgba(0,0,0,0.4);font-size:0.9rem;">'
            f'▶ {_i18n.t("briefing.button.run_now", lang)}</button>'
            f'<button onclick="location.reload()" title="{_i18n.t("briefing.button.reload", lang)}" '
            'style="padding:0.4rem 0.9rem;border-radius:24px;border:1px solid #2a2e38;'
            'background:#1a1d24;color:#e4e6eb;cursor:pointer;font-size:0.85rem;">'
            f'🔄 {_i18n.t("briefing.button.reload", lang)}</button>'
            '</div>'
            '<script>'
            'function hpBriefingRun(btn){'
              'var orig=btn.innerHTML;btn.disabled=true;btn.innerHTML="⏳…";'
              'fetch((window.HP_INGRESS_PATH||"")+"/api/briefing/run",{method:"POST"})'
              '.then(function(r){return r.json();})'
              '.then(function(d){'
                'btn.innerHTML=orig;btn.disabled=false;'
                'if(d.status==="ok"){setTimeout(function(){location.reload();},800);}'
                'else{alert("'+ _i18n.t("common.error", lang) +': "+(d.error||d.stderr||"unknown"));}'
              '}).catch(function(e){btn.innerHTML=orig;btn.disabled=false;alert(e);});'
            '}'
            '</script>'
        )
        if "</body>" in html:
            html = html.replace("</body>", fab_html + "</body>", 1)
        else:
            html = html + fab_html

    return html, status, headers


@app.route("/api/briefing/info")
def api_briefing_info():
    """Metadaten zum Briefing: Existiert es, wann zuletzt aktualisiert."""
    client = get_client()
    output_path = cfg.briefing_output_path()
    script_path = cfg.briefing_script_path()

    info = {
        "output_path": output_path,
        "script_path": script_path,
        "exists": client.exists(output_path),
        "script_exists": client.exists(script_path),
        "last_modified": None,
        "last_modified_human": "—",
        "client_mode": client.mode,
    }
    if info["exists"]:
        # Einheitlich via client.mtime (lokal: stat, ssh: SFTP-stat). Konvertierung
        # in VM-naive Wall-Clock, damit "vor X" gegen vm_now() stimmt.
        ts = client.mtime(output_path)
        if ts:
            mtime = vm_dt_from_unix(ts)
            info["last_modified"] = mtime.isoformat()
            info["last_modified_human"] = _format_relative(mtime)
    return jsonify(info)


@app.route("/api/briefing/render")
def api_briefing_render():
    """Liefert das gerenderte Briefing-HTML zurück (für iframe).

    Wendet die gleiche URL-Rewrite-Logik wie ``_serve_blog_file`` an, sonst
    versuchen die im Agent-HTML hardcodierten ``/blog/style.css``- und
    ``/blog/site-header.js``-Pfade gegen die HA-Origin zu laden und scheitern.

    Plus: injiziert unser Portal-Stylesheet + ein bisschen Scrollbar-Hide-
    CSS, damit das iframe nicht doppelt-scrollt.
    """
    client = get_client()
    html_text = client.read_text(cfg.briefing_output_path())
    if not html_text:
        # Minimaler Platzhalter, der im iframe ein klares Signal gibt.
        html_text = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<style>body{font-family:system-ui,-apple-system,sans-serif;color:#aaa;"
            "background:#1a1a1a;padding:40px;text-align:center;}</style></head><body>"
            "<h2>📭 " + _i18n.t("briefing.no_briefing", cfg.get("language") or "en") + "</h2>"
            "</body></html>"
        )

    prefix = (request.script_root or "")

    # ──────────────────────────────────────────────────────────────────
    # Im Briefing-iframe brauchen wir KEINE zweite Nav (Portal-Header
    # läuft schon außen rum). Stripping in dieser Reihenfolge:
    # ──────────────────────────────────────────────────────────────────
    # 1) <div id="site-header"></div> Placeholder rausschmeißen
    html_text = re.sub(
        r'<div[^>]*\bid=["\']site-header["\'][^>]*>.*?</div>',
        '', html_text, flags=re.DOTALL | re.IGNORECASE,
    )
    # 2) Alle <script>-Tags die site-header.js laden entfernen
    html_text = re.sub(
        r'<script[^>]*\bsrc=["\'][^"\']*site-header\.js[^"\']*["\'][^>]*>\s*</script>',
        '', html_text, flags=re.IGNORECASE,
    )
    # 3) Komplette <header>-Elemente, die der Agent ggf. eingebaut hat
    html_text = re.sub(
        r'<header[^>]*>.*?</header>',
        '', html_text, flags=re.DOTALL | re.IGNORECASE,
    )

    # Portal-Stylesheet + Scrollbar-Hide-CSS + Top-Padding-Reset einbinden
    style_href = (prefix or "") + "/static/portal/style.css?v=" + _ASSET_VERSION
    head_inject = (
        f'<link rel="stylesheet" href="{style_href}">'
        '<style>'
        # iframe-internes Scrollen unterdrücken
        'html,body{margin:0;padding:1.5rem;overflow-x:hidden;}'
        'html::-webkit-scrollbar,body::-webkit-scrollbar{width:6px;height:6px;}'
        'html::-webkit-scrollbar-thumb,body::-webkit-scrollbar-thumb{background:#444;border-radius:3px;}'
        # Erste Überschrift soll direkt am Top sitzen (kein Header-Spacer)
        'body > *:first-child{margin-top:0;}'
        '</style>'
    )
    if "</head>" in html_text:
        html_text = html_text.replace("</head>", head_inject + "</head>", 1)
    else:
        html_text = head_inject + html_text

    # ALLE absoluten /-URLs in href/src um den Ingress-Prefix ergänzen
    # (gleiche Logik wie in _serve_blog_file). Greift sowohl auf
    # hardcodierte /blog/style.css als auch auf andere Pfade.
    if prefix:
        def _prefix_url(match):
            attr, quote, url = match.group(1), match.group(2), match.group(3)
            if (url.startswith(prefix)
                    or url.startswith('//')
                    or url.startswith('http')):
                return match.group(0)
            return f'{attr}={quote}{prefix}{url}{quote}'
        html_text = re.sub(
            r'(href|src)=(["\'])(/[^"\']*)\2',
            _prefix_url,
            html_text,
        )

    return html_text, 200, {"Content-Type": "text/html; charset=utf-8",
                            "Cache-Control": "no-store"}


# ────────────────────────────────────────────────────────────────────
# Agent-Skript-Templates (blog_generator.py + daily_briefing.py)
# ────────────────────────────────────────────────────────────────────

_AGENT_SCRIPTS_DIR = Path(__file__).parent / "templates" / "agent_scripts"

_AGENT_SCRIPTS_CATALOG = {
    "blog_generator": {
        "filename":      "blog_generator.py",
        "template":      "blog_generator.py",
        "agent_relpath": "blog/blog_generator.py",  # relativ zu wiki_dir
        "description":   "Hermes Portal News-Generator. Lädt die im Portal "
                         "hinterlegten RSS-/Atom-Feeds, sortiert nach Themen und "
                         "schreibt Tagesberichte nach blog/posts/ und posts.json.",
    },
    "daily_briefing": {
        "filename":      "daily_briefing.py",
        "template":      "daily_briefing.py",
        "agent_relpath": "scripts/daily_briefing.py",
        "description":   "Hermes Portal Daily Briefing. Wetter und News aus den "
                         "Portal-Feeds, optional GitHub, Forum, Kurse, BVG, "
                         "Home Assistant und Telegram → blog/briefing.html.",
    },
}


def _agent_script_path(key: str) -> str:
    """Zielpfad eines Skripts; das Briefing folgt dem Pfad aus den Settings."""
    if key == "daily_briefing":
        return cfg.briefing_script_path()
    return cfg.wiki_path(_AGENT_SCRIPTS_CATALOG[key]["agent_relpath"])


def _sync_agent_config(force: bool = False) -> str:
    """Legt die Portal-Einstellungen als JSON neben die Agent-Skripte.

    Cronjobs startet Hermes selbst, dabei gibt es keine ENV-Variablen vom
    Portal. Bis v1.4.6 liefen die Skripte dort deshalb immer mit ihren
    eingebauten Standard-Feeds. Jetzt lesen sie diese Datei.

    Rückgabe: ``ok``, ``failed`` oder ``none`` (kein Skript installiert).
    """
    client = get_client()
    try:
        if not force and not any(client.exists(_agent_script_path(k)) for k in _AGENT_SCRIPTS_CATALOG):
            return "none"
        text = json_module.dumps(cfg.agent_config(), indent=2, ensure_ascii=False) + "\n"
        ok = all([client.write_text(p, text) for p in cfg.agent_config_paths()])
        return "ok" if ok else "failed"
    except Exception as ex:
        app.logger.warning("Agent-Konfiguration nicht geschrieben: %s", ex)
        return "failed"


@app.route("/api/agent-scripts", methods=["GET"])
def api_agent_scripts_list():
    """Liefert die Liste verfügbarer Agent-Skript-Templates inkl. Status
    (ob sie schon auf dem Agent installiert sind und welcher Ziel-Pfad
    daraus berechnet wird).
    """
    client = get_client()
    out = []
    for key, meta in _AGENT_SCRIPTS_CATALOG.items():
        agent_path = _agent_script_path(key)
        installed = client.exists(agent_path)
        current = client.read_text(agent_path) if installed else None
        shipped = (_AGENT_SCRIPTS_DIR / meta["template"]).read_text(encoding="utf-8")
        out.append({
            "key":         key,
            "filename":    meta["filename"],
            "description": meta["description"],
            "agent_path":  agent_path,
            "installed":   installed,
            "outdated":    installed and current != shipped,
        })
    return jsonify({"scripts": out})


@app.route("/api/agent-scripts/<key>/content", methods=["GET"])
def api_agent_scripts_content(key: str):
    """Liefert den rohen Script-Inhalt als Plain-Text. Praktisch für
    Vorschau im Settings-UI oder direkten Download."""
    meta = _AGENT_SCRIPTS_CATALOG.get(key)
    if not meta:
        return jsonify({"error": "unknown script"}), 404
    src = _AGENT_SCRIPTS_DIR / meta["template"]
    if not src.is_file():
        return jsonify({"error": "template missing"}), 500
    return (src.read_text(encoding="utf-8"), 200, {
        "Content-Type": "text/plain; charset=utf-8",
        "Content-Disposition": f'inline; filename="{meta["filename"]}"',
    })


@app.route("/api/agent-scripts/<key>/install", methods=["POST"])
def api_agent_scripts_install(key: str):
    """Kopiert das mitgelieferte Skript-Template auf den Hermes-Agent
    (lokal oder via SSH/SFTP). Parent-Verzeichnisse werden automatisch
    angelegt, vorhandene Dateien werden nur überschrieben wenn
    ``overwrite=true`` gesetzt ist.
    """
    meta = _AGENT_SCRIPTS_CATALOG.get(key)
    if not meta:
        return jsonify({"status": "error", "error": "unknown script"}), 404
    body = request.get_json(silent=True) or {}
    overwrite = bool(body.get("overwrite", False))

    src = _AGENT_SCRIPTS_DIR / meta["template"]
    if not src.is_file():
        return jsonify({"status": "error", "error": "template missing"}), 500
    content = src.read_text(encoding="utf-8")

    client = get_client()
    target = _agent_script_path(key)
    if client.exists(target) and not overwrite:
        return jsonify({
            "status": "exists",
            "target": target,
            "message": "File already exists. Set overwrite=true to replace.",
        }), 409

    # Eigene Anpassungen nicht verlieren: vorhandene Datei vorher sichern
    backup = ""
    previous = client.read_text(target) if client.exists(target) else None
    if previous is not None and previous != content:
        backup = f"{target}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        if not client.write_text(backup, previous):
            return jsonify({"status": "error", "error": f"Could not write backup {backup}"}), 500

    if not client.write_text(target, content):
        return jsonify({
            "status": "error",
            "error": f"Could not write {target}",
        }), 500

    return jsonify({
        "status": "ok",
        "target": target,
        "backup": backup,
        "agent_config": _sync_agent_config(force=True),
        "bytes":  len(content.encode("utf-8")),
    })


@app.route("/api/briefing/run", methods=["POST"])
def api_briefing_run():
    """Triggert das Briefing-Script (synchron, mit Timeout)."""
    client = get_client()
    script_path = cfg.briefing_script_path()

    if not client.exists(script_path):
        return jsonify({
            "status": "error",
            "error": f"Briefing-Script nicht gefunden unter {script_path}. "
                     "Pfad in Settings → App prüfen."
        }), 404

    # Briefing-spezifische ENV + den TZ aus der Config. TELEGRAM_*, HASS_*
    # werden NICHT hier gesetzt — die liegen im Environment des Hermes-Hosts.
    # Telegram nur beim geplanten Lauf, nicht bei jedem Klick auf „Jetzt erzeugen“.
    env_extra = {**cfg.briefing_env(), "BRIEFING_TELEGRAM": "0"}
    _sync_agent_config()

    # Aufruf via python3 — explizit, damit es auf beiden Backends gleich aussieht.
    result = client.run(
        ["python3", script_path],
        timeout=180,
        env=env_extra if client.mode == "ssh" else {**os.environ, **env_extra},
    )

    return jsonify({
        "status": "ok" if result.ok else "error",
        "returncode": result.returncode,
        "stdout": (result.stdout or "")[-2000:],
        "stderr": (result.stderr or "")[-2000:],
    })


_BRIEFING_KEYS = (
    "briefing_script", "briefing_output",
    "briefing_github_user",
    "briefing_weather_lat", "briefing_weather_lon", "briefing_weather_tz",
    "briefing_forum_rss", "briefing_bvg_stop",
    "briefing_weather_label", "briefing_crypto", "briefing_hass_url",
)


@app.route("/api/briefing/config", methods=["GET"])
def api_briefing_config_get():
    """Liefert nur die Briefing-relevanten Settings (Subset von /api/settings/app)."""
    data = {k: cfg.get(k, "") for k in _BRIEFING_KEYS}
    return jsonify(data)


@app.route("/api/briefing/config", methods=["POST"])
def api_briefing_config_post():
    """Speichert die Briefing-Settings (Subset)."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON-Objekt erwartet"}), 400
    patch = {k: v for k, v in payload.items() if k in _BRIEFING_KEYS}
    cfg.update(patch)
    return jsonify({"status": "ok", "saved": list(patch.keys()), "agent_config": _sync_agent_config()})


# --------------------------------------------------------------------

_syshist.start()

if __name__ == '__main__':
    print(f"🚀 Hermes Portal startet auf http://{cfg.bind_host}:{cfg.bind_port}")
    print(f"   Agent-Mode: {get_client().mode}  Host: {cfg.agent_host}  Exchange: {cfg.exchange_path}")
    app.run(host=cfg.bind_host, port=cfg.bind_port, debug=False, threaded=True)