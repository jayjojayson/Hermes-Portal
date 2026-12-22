#!/usr/bin/env python3
"""Hermes Portal – zentrale Konfiguration.

Lädt Settings aus ``data/config.json`` und erlaubt Overrides via Environment-Variablen
(``HP_<KEY>``). Vor dem ersten Lauf wird ``data/config.json`` aus ``config.defaults.json``
erzeugt, sodass die App auch ohne UI-Konfiguration startet.

Die Klasse :class:`AppConfig` ist ein einfacher Daten-Container mit Helfern, die alle
Pfade gegen das eingestellte Tausch-Verzeichnis auflösen.
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional


# Verzeichnisse relativ zu diesem Modul (in Docker via HP_DATA_DIR überschreibbar)
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("HP_DATA_DIR") or (BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = Path(os.environ.get("HP_CONFIG_FILE") or (DATA_DIR / "config.json"))
DEFAULTS_FILE = BASE_DIR / "config.defaults.json"


# ----- Default-Werte ---------------------------------------------------------

DEFAULT_RSS_FEEDS: List[Dict[str, str]] = [
    {"name": "Heise News",       "url": "https://www.heise.de/rss/heise-atom.xml"},
    {"name": "Heise KI",         "url": "https://www.heise.de/thema/Kuenstliche-Intelligenz.xml"},
    {"name": "Heise Smart Home", "url": "https://www.heise.de/thema/Smart-Home.xml"},
]

DEFAULTS: Dict[str, Any] = {
    # --- Identität ---------------------------------------------------------
    "agent_name":          "Hermes",       # früher hardcoded "Wally"
    "agent_persona":       "",             # optionaler Free-Text fürs LLM-Prompt
    "user_name":           "Du",           # früher hardcoded "Jan"

    # --- Wiki-Kategorien (anpassbar pro Installation) ---------------------
    "category_entity_label":  "Entitäten",
    "category_concept_label": "Konzepte",

    # --- UI-Toggles für optionale Nav-Punkte ----------------------------
    # Wer einzelne Features nicht nutzt, kann den Menüpunkt komplett
    # ausblenden (Header + Sidebar). Defaults: alles sichtbar.
    "show_wiki":      True,
    "show_news":      True,
    "show_briefing":  True,
    "show_aufgaben":  True,

    # --- Sprache der UI -------------------------------------------------
    # Sprachen unter _wiki_server/i18n/<code>.json. Default 'en' weil es
    # die meisten User verstehen. Weitere: de, es, fr — Beiträge willkommen.
    "language":       "en",

    # --- Verbindung zum Hermes-Agent --------------------------------------
    "connection_mode":     "local",        # "local" oder "ssh"
    "agent_host":          "127.0.0.1",    # IP/Hostname des Hermes-Agents
    "ssh_user":            "root",
    "ssh_port":            22,
    "ssh_key_path":        "",             # Pfad zum privaten SSH-Key auf dem Portal-Host
    "ssh_password":        "",             # nur Fallback – Key wird bevorzugt

    # --- Pfade auf dem Hermes-Agent (= remote bei SSH-Mode) ---------------
    "exchange_path":       "/mnt/austausch",        # früher hardcoded
    "wiki_subpath":        "wiki",                  # Subpfad unter exchange_path
    "hermes_home":         "/root/.hermes",         # früher hardcoded
    "hermes_bin":          "hermes",                # in PATH des Agent
    "briefing_script":     "scripts/daily_briefing.py",  # relativ zu wiki_subpath
    "briefing_output":     "blog/briefing.html",    # relativ zu wiki_subpath
    "blog_posts_subdir":   "posts",                 # Unterordner unter blog/ für die Einzel-Tagesberichte
                                                    # (leer = direkt in blog/). Der Hermes-Agent-Blog-Generator
                                                    # legt die Einzel-HTMLs typischerweise dort ab.

    # --- Chat ---------------------------------------------------------------
    "chat_timeout_sec":    300,                     # Wie lange darf hermes -z auf eine Antwort
                                                    # brauchen, bevor wir einen Timeout-Hinweis zeigen.
                                                    # Default: 5 min. LLM-Antworten mit Reasoning/Tools
                                                    # können länger dauern, gerade über SSH.
    "chat_yolo":           False,                   # Hermes ohne Rückfragen Befehle ausführen lassen
                                                    # (``hermes --yolo``). Im Portal gibt es keine
                                                    # interaktive Freigabe – ohne Yolo lehnt Hermes
                                                    # gefährliche Befehle im Chat ab.
    "chat_session_source": "cli",                   # Quelle neuer Sessions (``--source``). "cli" =
                                                    # erscheinen wie normale CLI-Sessions in
                                                    # ``hermes sessions list`` und der Desktop-App.

    # --- Wiki: zusätzliche Kategorien --------------------------------------
    # Liste von Subordner-Namen unter wiki/ (zusätzlich zu entities/ und
    # concepts/). Jeder Ordner enthält .md-Dateien und wird genauso indexiert
    # und editiert wie concepts/. Wird in der Wiki-Übersicht zur „Konzepte"-
    # Box dazugezählt — das 2-Box-Layout bleibt also intakt.
    "wiki_extra_dirs":     [],

    # --- Briefing-Inhalte (werden an das Script als BRIEFING_* ENV-Vars gereicht) ---
    "briefing_github_user":   "",          # leer = GitHub-Section überspringen
    "briefing_weather_lat":   "52.52",     # Berlin Default
    "briefing_weather_lon":   "13.40",
    "briefing_weather_tz":    "Europe/Berlin",
    "briefing_forum_rss":     "",          # leer = Forum-Section überspringen
    "briefing_bvg_stop":      "",          # leer = BVG-Section überspringen
    "briefing_weather_label": "",          # Ortsname in der Wetter-Überschrift
    "briefing_crypto":        "bitcoin,ethereum",  # CoinGecko-IDs, leer = Krypto-Section überspringen
    "briefing_metals":        True,        # Gold/Silber anzeigen
    "briefing_hass_url":      "",          # leer = Home-Assistant-Section überspringen
    "briefing_telegram":      False,       # Zusammenfassung beim geplanten Lauf per Telegram senden

    # --- News / RSS --------------------------------------------------------
    "rss_feeds":           DEFAULT_RSS_FEEDS,
    "news_filter_politics": True,          # politische Schlagzeilen aussortieren
    "news_translate":       True,          # fremdsprachige Meldungen übersetzen (MyMemory-API)

    # --- Web-Server -------------------------------------------------------
    "bind_host":           "0.0.0.0",
    "bind_port":           8090,
    "secret_key":          "",   # leer = wird beim ersten Start zufällig erzeugt
}


# ----- Loader ----------------------------------------------------------------

_LOCK = RLock()


def _coerce(default: Any, value: Any) -> Any:
    """Castet einen Env-String auf den Typ des Defaults (best effort)."""
    if value is None:
        return default
    if isinstance(default, bool):
        return str(value).strip().lower() in ("1", "true", "yes", "on", "y")
    if isinstance(default, int) and not isinstance(default, bool):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default
    if isinstance(default, list):
        if isinstance(value, list):
            return value
        # Strings können entweder JSON sein oder einfach comma-separated
        # (Settings-Textfelder schicken Roh-Text). JSON zuerst, sonst split.
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped[0] in "[{":
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        return parsed
                except (ValueError, json.JSONDecodeError):
                    pass
            return [s.strip() for s in stripped.split(",") if s.strip()]
        return default
    return str(value)


def _apply_env(values: Dict[str, Any]) -> Dict[str, Any]:
    """Übergeschriebene Werte aus ``HP_<KEY>``-Env-Variablen einsetzen."""
    out = dict(values)
    for key, default in DEFAULTS.items():
        env_name = f"HP_{key.upper()}"
        if env_name in os.environ:
            out[key] = _coerce(default, os.environ[env_name])
    return out


def _load_raw() -> Dict[str, Any]:
    """Lädt das JSON; legt eine Default-Datei an, falls keine existiert.

    Beim allerersten Start (config.json fehlt) werden ``HP_*``-Env-Variablen
    als Seed in die neue config.json geschrieben. Bei späteren Reloads
    werden die Env-Variablen ignoriert — sonst würden in der UI gespeicherte
    User-Änderungen bei jedem Page-Load von HA-Add-on-Options o.ä.
    überschrieben (das war der Pfad-Reset-Bug in v1.0.5).
    """
    if not CONFIG_FILE.exists():
        # Erst aus user-bereitstellter Defaults-Datei, sonst aus dem in-code DEFAULTS-Dict
        if DEFAULTS_FILE.exists():
            try:
                seed = json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))
                if not isinstance(seed, dict):
                    seed = dict(DEFAULTS)
            except (OSError, json.JSONDecodeError):
                seed = dict(DEFAULTS)
        else:
            seed = dict(DEFAULTS)
        # Env-Vars als Initial-Seed übernehmen (z.B. HP_EXCHANGE_PATH aus
        # HA-Add-on-Options). Spätere Restarts ignorieren diese, damit
        # UI-Edits stabil bleiben.
        seed = _apply_env(seed)
        try:
            CONFIG_FILE.write_text(
                json.dumps(seed, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    try:
        loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            loaded = {}
    except (OSError, json.JSONDecodeError):
        loaded = {}

    # Defaults für fehlende Keys auffüllen
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in loaded.items() if k in DEFAULTS})

    # Secret-Key ggf. einmalig erzeugen und persistieren
    if not merged.get("secret_key"):
        merged["secret_key"] = secrets.token_hex(32)
        try:
            CONFIG_FILE.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return merged


# ----- Public API ------------------------------------------------------------


class AppConfig:
    """Komfort-Wrapper um das Settings-Dict mit Pfad-Helfern."""

    def __init__(self, values: Dict[str, Any]):
        self._values = values

    # --- Roh-Zugriff ------------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def as_dict(self) -> Dict[str, Any]:
        return dict(self._values)

    # --- Häufig genutzte Properties --------------------------------------
    @property
    def agent_name(self) -> str:        return str(self._values.get("agent_name") or "Hermes")
    @property
    def user_name(self) -> str:         return str(self._values.get("user_name") or "Du")
    @property
    def agent_persona(self) -> str:     return str(self._values.get("agent_persona") or "")
    @property
    def connection_mode(self) -> str:   return str(self._values.get("connection_mode") or "local").lower()
    @property
    def agent_host(self) -> str:        return str(self._values.get("agent_host") or "127.0.0.1")
    @property
    def ssh_user(self) -> str:          return str(self._values.get("ssh_user") or "root")
    @property
    def ssh_port(self) -> int:
        try:
            return int(self._values.get("ssh_port") or 22)
        except (TypeError, ValueError):
            return 22
    @property
    def ssh_key_path(self) -> str:      return str(self._values.get("ssh_key_path") or "")
    @property
    def ssh_password(self) -> str:      return str(self._values.get("ssh_password") or "")
    @property
    def exchange_path(self) -> str:     return str(self._values.get("exchange_path") or "/mnt/austausch")
    @property
    def hermes_home(self) -> str:       return str(self._values.get("hermes_home") or "/root/.hermes")
    @property
    def wiki_extra_dirs(self) -> List[str]:
        """Liste zusätzlicher Wiki-Unterordner (neben entities + concepts)."""
        raw = self._values.get("wiki_extra_dirs") or []
        if isinstance(raw, str):
            # Erlaube comma-separated Strings im Settings-Textfeld
            raw = [s.strip() for s in raw.split(",")]
        out = []
        for d in raw:
            if not isinstance(d, str):
                continue
            clean = d.strip().strip("/").lstrip(".")
            if clean and clean not in ("entities", "concepts"):
                out.append(clean)
        return out

    @property
    def chat_timeout_sec(self) -> int:
        try:
            v = int(self._values.get("chat_timeout_sec") or 300)
            return max(30, min(v, 7200))  # zwischen 30s und 2h einklemmen
        except (TypeError, ValueError):
            return 300

    @property
    def blog_posts_subdir(self) -> str:
        """Subordner unter blog/, in dem der Hermes-Agent die Einzel-
        Tagesberichts-HTMLs ablegt. Default: ``"posts"``. Leerer String
        bedeutet: direkt in ``blog/``.
        """
        v = self._values.get("blog_posts_subdir")
        # Bewusst keine Defaultierung wenn explizit "" gesetzt
        if v is None:
            return "posts"
        return str(v).strip().strip("/")
    @property
    def hermes_bin(self) -> str:        return str(self._values.get("hermes_bin") or "hermes")
    @property
    def bind_host(self) -> str:         return str(self._values.get("bind_host") or "0.0.0.0")
    @property
    def bind_port(self) -> int:
        try:
            return int(self._values.get("bind_port") or 8090)
        except (TypeError, ValueError):
            return 8090
    @property
    def secret_key(self) -> str:        return str(self._values.get("secret_key") or "hermes-portal-fallback")
    @property
    def rss_feeds(self) -> List[Dict[str, str]]:
        feeds = self._values.get("rss_feeds") or []
        return [f for f in feeds if isinstance(f, dict) and f.get("url")]

    # --- Pfad-Helfer ------------------------------------------------------
    def wiki_dir(self) -> str:
        """Vollständiger Pfad zum Wiki-Root (auf dem Agent-Host)."""
        sub = str(self._values.get("wiki_subpath") or "wiki").lstrip("/")
        return f"{self.exchange_path.rstrip('/')}/{sub}".rstrip("/")

    def wiki_path(self, *parts: str) -> str:
        base = self.wiki_dir().rstrip("/")
        suffix = "/".join(p.strip("/") for p in parts if p)
        return f"{base}/{suffix}".rstrip("/")

    def hermes_path(self, *parts: str) -> str:
        base = self.hermes_home.rstrip("/")
        suffix = "/".join(p.strip("/") for p in parts if p)
        return f"{base}/{suffix}".rstrip("/")

    def briefing_script_path(self) -> str:
        return self.wiki_path(str(self._values.get("briefing_script") or "scripts/daily_briefing.py"))

    def briefing_output_path(self) -> str:
        return self.wiki_path(str(self._values.get("briefing_output") or "blog/briefing.html"))

    def portal_env(self) -> Dict[str, str]:
        """ENV-Variablen, die das Portal seinen Agent-Scripts mitgibt.

        Werden von ``blog_generator.py`` (News) und ``daily_briefing.py``
        gelesen. Damit nutzen die mitgelieferten Default-Skripte automatisch
        die im Portal konfigurierten RSS-Feeds, Pfade und Namen — ohne dass
        der User irgendwas im Script anpassen muss.
        """
        return {
            "PORTAL_BLOG_DIR":     self.wiki_path("blog"),
            "PORTAL_POSTS_SUBDIR": self.blog_posts_subdir or "posts",
            "PORTAL_AGENT_NAME":   self.agent_name,
            "PORTAL_USER_NAME":    self.user_name,
            "PORTAL_LANGUAGE":     str(self._values.get("language") or "en"),
            "NEWS_RSS_FEEDS":      json.dumps(self.rss_feeds, ensure_ascii=False),
            "NEWS_FILTER_POLITICS": "1" if self._values.get("news_filter_politics", True) else "0",
            "NEWS_TRANSLATE":      "1" if self._values.get("news_translate", True) else "0",
        }

    def agent_config(self) -> Dict[str, str]:
        """Inhalt der ``portal_config.json`` für Cronjob-Läufe (ohne Secrets).

        Gleiche Schlüssel wie die ENV-Variablen: Die Skripte lesen zuerst die
        ENV (Aufruf aus dem Portal), dann diese Datei (Aufruf per Cronjob).
        """
        return self.briefing_env()

    def agent_config_paths(self) -> List[str]:
        """Ablageorte: jeweils neben den beiden Agent-Skripten."""
        dirs = [self.wiki_path("blog"), self.briefing_script_path().rsplit("/", 1)[0]]
        return [f"{d}/portal_config.json" for d in dict.fromkeys(dirs)]

    def briefing_env(self) -> Dict[str, str]:
        """ENV-Mapping für den Aufruf des Briefing-Scripts (BRIEFING_* Variablen).

        Enthält auch die gemeinsamen PORTAL_*-Variablen, damit das Briefing-
        Script genauso die Portal-Pfade kennt wie der News-Generator.
        """
        env = self.portal_env()
        env.update({
            "BRIEFING_GITHUB_USER": str(self._values.get("briefing_github_user") or ""),
            "BRIEFING_WEATHER_LAT": str(self._values.get("briefing_weather_lat") or ""),
            "BRIEFING_WEATHER_LON": str(self._values.get("briefing_weather_lon") or ""),
            "BRIEFING_WEATHER_TZ":  str(self._values.get("briefing_weather_tz")  or "Europe/Berlin"),
            "BRIEFING_FORUM_RSS":   str(self._values.get("briefing_forum_rss")   or ""),
            "BRIEFING_BVG_STOP":    str(self._values.get("briefing_bvg_stop")    or ""),
            "BRIEFING_OUTPUT_PATH": self.briefing_output_path(),
            "BRIEFING_WEATHER_LABEL": str(self._values.get("briefing_weather_label") or ""),
            "BRIEFING_CRYPTO":      str(self._values.get("briefing_crypto") or ""),
            "BRIEFING_METALS":      "1" if self._values.get("briefing_metals", True) else "0",
            "BRIEFING_HASS_URL":    str(self._values.get("briefing_hass_url") or ""),
            "BRIEFING_TELEGRAM":    "1" if self._values.get("briefing_telegram") else "0",
            "HERMES_HOME":          self.hermes_home,
        })
        return env

    # --- Persistenz -------------------------------------------------------
    def update(self, patch: Dict[str, Any]) -> None:
        """Übernimmt eine Teil-Aktualisierung und schreibt nach config.json."""
        with _LOCK:
            for key, value in patch.items():
                if key not in DEFAULTS:
                    continue  # unbekannte Keys werden ignoriert
                self._values[key] = _coerce(DEFAULTS[key], value)
            try:
                CONFIG_FILE.write_text(
                    json.dumps(self._values, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            except OSError:
                pass

    def reload(self) -> None:
        with _LOCK:
            self._values = _load_raw()  # _apply_env läuft jetzt nur noch beim First-Install in _load_raw


# ----- Singleton --------------------------------------------------------------

_cfg: Optional[AppConfig] = None


def get_config() -> AppConfig:
    global _cfg
    if _cfg is None:
        with _LOCK:
            if _cfg is None:
                # _apply_env läuft jetzt nur noch beim First-Install in _load_raw
                _cfg = AppConfig(_load_raw())
    return _cfg


def reload_config() -> AppConfig:
    cfg = get_config()
    cfg.reload()
    return cfg


# Liste der Settings, die niemals nach außen geschickt werden (Secrets-Scrubbing)
SECRET_KEYS = {"ssh_password", "secret_key"}


def public_config_dict() -> Dict[str, Any]:
    """Liefert ein Dict ohne Secrets für die UI/API."""
    data = get_config().as_dict()
    for k in SECRET_KEYS:
        if data.get(k):
            data[k] = "***"
        else:
            data[k] = ""
    return data
