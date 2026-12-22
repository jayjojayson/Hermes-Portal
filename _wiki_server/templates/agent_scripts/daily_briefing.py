#!/usr/bin/env python3
"""Hermes Portal — Daily Briefing
================================

Baut die Briefing-Seite des Portals (``<blog>/briefing.html``): Wetter, News
aus den Portal-Feeds, Hacker News und je nach Einstellung GitHub, Forum,
Krypto- und Edelmetallkurse, BVG-Abfahrten und Home Assistant. Auf Wunsch
geht eine Kurzfassung per Telegram raus.

Einstellungen: Settings → App im Portal. Das Portal legt sie bei jedem
Speichern als ``portal_config.json`` neben dieses Skript, damit sie auch für
Cronjobs gelten. Gleichnamige ENV-Variablen haben Vorrang.

    NEWS_RSS_FEEDS         JSON-Liste der Feeds [{"name": …, "url": …}]
    NEWS_FILTER_POLITICS   1/0 – politische Schlagzeilen weglassen
    BRIEFING_WEATHER_LAT / _LON / _TZ / _LABEL
    BRIEFING_GITHUB_USER   leer = Abschnitt weglassen (gilt auch für die folgenden)
    BRIEFING_FORUM_RSS
    BRIEFING_CRYPTO        CoinGecko-IDs, z. B. "bitcoin,ethereum"
    BRIEFING_BVG_STOP      Haltestellen-ID (Berlin)
    BRIEFING_HASS_URL      z. B. http://homeassistant.local:8123
    BRIEFING_METALS        1/0 – Gold und Silber
    BRIEFING_TELEGRAM      1/0 – Kurzfassung senden
    BRIEFING_OUTPUT_PATH   Zieldatei

Zugangsdaten stehen nie in der Portal-Datei. Das Skript liest sie aus der
Umgebung oder aus ``~/.hermes/.env``:
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (oder TELEGRAM_HOME_CHANNEL), HASS_TOKEN
Ohne HASS_TOKEN wird das OAuth-Token benutzt, das Hermes für seine
Home-Assistant-Verbindung pflegt.

Testen:  BRIEFING_OUTPUT_PATH=/tmp/briefing.html python3 daily_briefing.py
Nur Python-Standardbibliothek nötig.
"""
from __future__ import annotations

import datetime
import email.utils
import html
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# ─── Konfiguration ────────────────────────────────────────────────────
HERE = Path(__file__).resolve().parent


def _load_portal_config() -> dict:
    try:
        data = json.loads((HERE / "portal_config.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_PORTAL = _load_portal_config()


def setting(name: str, default: str = "") -> str:
    """ENV vor portal_config.json vor Default."""
    if name in os.environ:
        return os.environ[name].strip()
    value = _PORTAL.get(name)
    return default if value is None else str(value).strip()


HERMES_HOME = Path(setting("HERMES_HOME") or "~/.hermes").expanduser()


def _load_secrets() -> dict:
    """Nur die benötigten Schlüssel aus Hermes' .env (nichts wird ausgegeben)."""
    wanted = {"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_HOME_CHANNEL", "HASS_TOKEN"}
    found = {}
    try:
        lines = (HERMES_HOME / ".env").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    for line in lines:
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and key.strip() in wanted:
            found[key.strip()] = value.strip().strip("'\"")
    found.update({key: os.environ[key] for key in wanted if os.environ.get(key)})
    return found


SECRETS = _load_secrets()

DEFAULT_FEEDS = [
    {"name": "Heise News",       "url": "https://www.heise.de/rss/heise-atom.xml"},
    {"name": "Heise KI",         "url": "https://www.heise.de/thema/Kuenstliche-Intelligenz.xml"},
    {"name": "Heise Smart Home", "url": "https://www.heise.de/thema/Smart-Home.xml"},
]


def load_feeds() -> tuple[list[dict], str]:
    raw = setting("NEWS_RSS_FEEDS")
    if raw:
        try:
            feeds = [{"name": str(f.get("name") or f["url"]), "url": str(f["url"]).strip()}
                     for f in json.loads(raw) if isinstance(f, dict) and is_http(str(f.get("url") or "").strip())]
        except (ValueError, TypeError):
            feeds = []
        if feeds:
            return feeds, "Umgebung" if "NEWS_RSS_FEEDS" in os.environ else "Portal-Einstellungen"
    return DEFAULT_FEEDS, "Standard-Feeds (keine Portal-Einstellungen gefunden)"


def _float(name: str, default: float) -> float:
    try:
        return float(setting(name).replace(",", "."))
    except ValueError:
        return default


LAT = _float("BRIEFING_WEATHER_LAT", 52.52)
LON = _float("BRIEFING_WEATHER_LON", 13.40)
TZ = setting("BRIEFING_WEATHER_TZ") or "Europe/Berlin"
PLACE = setting("BRIEFING_WEATHER_LABEL")
GITHUB_USER = setting("BRIEFING_GITHUB_USER").lstrip("@")
FORUM_RSS = setting("BRIEFING_FORUM_RSS")
CRYPTO = [c.strip().lower() for c in setting("BRIEFING_CRYPTO", "bitcoin,ethereum").split(",") if c.strip()]
METALS = setting("BRIEFING_METALS", "1") != "0"
BVG_STOP = setting("BRIEFING_BVG_STOP")
HASS_URL = setting("BRIEFING_HASS_URL").rstrip("/")
TELEGRAM = setting("BRIEFING_TELEGRAM", "0") == "1"
USER_NAME = setting("PORTAL_USER_NAME")
AGENT_NAME = setting("PORTAL_AGENT_NAME", "Hermes")
LANG = (setting("PORTAL_LANGUAGE", "de") or "de").lower()[:2]
OUTPUT = Path(setting("BRIEFING_OUTPUT_PATH")
              or Path(setting("PORTAL_BLOG_DIR") or HERE.parent / "blog") / "briefing.html")
NEWS_PER_FEED = 5
FILTER_POLITICS = setting("NEWS_FILTER_POLITICS", "1") != "0"

# Gleiche Liste wie im blog_generator.py. Abschaltbar unter Settings → App.
POLITICAL_KEYWORDS = [
    "politik", "politisch", "bundestag", "wahlkampf", "bundestagswahl", "kanzler", "kanzlerin",
    "minister", "ministerium", "regierung", "bundesregierung", "landtag", "parlament",
    "abgeordnete", "fraktion", "partei", "cdu", "csu", "spd", "grüne", "afd", "fdp", "linke", "bsw",
    "ukraine", "russland", "putin", "selenskyj", "nato", "eu-kommission", "eu-parlament",
    "migration", "flüchtling", "asyl", "kundgebung", "terror", "israel", "palästina", "gaza",
    "nahost", "embargo", "trump", "biden", "weltpolitik",
]
_POLITICAL_RE = re.compile(r"\b(" + "|".join(map(re.escape, POLITICAL_KEYWORDS)) + r")\b", re.IGNORECASE)

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

esc = html.escape


def tr(de: str, en: str) -> str:
    return de if LANG == "de" else en


def is_http(url) -> bool:
    return str(url or "").startswith(("http://", "https://"))


# ─── Hilfen ───────────────────────────────────────────────────────────
def fetch(url: str, headers: dict | None = None, timeout: int = 15) -> bytes | None:
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (OSError, ValueError) as ex:
            # Abgerissene Verbindung: einmal neu versuchen
            if attempt == 0 and isinstance(getattr(ex, "reason", ex), ConnectionError):
                time.sleep(1)
                continue
            print(f"  ⚠️  {url.split('?')[0]}: {ex}", file=sys.stderr)
            return None
    return None


def fetch_json(url: str, headers: dict | None = None):
    data = fetch(url, headers)
    try:
        return json.loads(data) if data else None
    except ValueError as ex:
        print(f"  ⚠️  {url.split('?')[0]}: {ex}", file=sys.stderr)
        return None


def number(value, digits: int = 2) -> str:
    if value is None:
        return "–"
    text = f"{float(value):,.{digits}f}"
    return text.translate(str.maketrans(",.", ".,")) if LANG == "de" else text


def show(value, unit: str = "") -> str:
    return "–" if value is None else f"{value}{unit}"


def long_date(day: datetime.date) -> str:
    months = tr("Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
                "January February March April May June July August September October November December").split()
    return tr(f"{day.day}. {months[day.month - 1]} {day.year}", f"{day.day} {months[day.month - 1]} {day.year}")


# ─── Wetter ───────────────────────────────────────────────────────────
WMO = {
    0: ("☀️", "klarer Himmel", "clear sky"), 1: ("🌤️", "überwiegend klar", "mostly clear"),
    2: ("⛅", "teils bewölkt", "partly cloudy"), 3: ("☁️", "bedeckt", "overcast"),
    45: ("🌫️", "Nebel", "fog"), 48: ("🌫️", "Reifnebel", "rime fog"),
    51: ("🌦️", "leichter Sprühregen", "light drizzle"), 53: ("🌦️", "Sprühregen", "drizzle"),
    55: ("🌦️", "starker Sprühregen", "heavy drizzle"), 56: ("🌧️", "gefrierender Sprühregen", "freezing drizzle"),
    57: ("🌧️", "starker gefrierender Sprühregen", "heavy freezing drizzle"),
    61: ("🌧️", "leichter Regen", "light rain"), 63: ("🌧️", "Regen", "rain"), 65: ("🌧️", "starker Regen", "heavy rain"),
    66: ("🌧️", "gefrierender Regen", "freezing rain"), 67: ("🌧️", "starker gefrierender Regen", "heavy freezing rain"),
    71: ("🌨️", "leichter Schneefall", "light snow"), 73: ("🌨️", "Schneefall", "snow"),
    75: ("❄️", "starker Schneefall", "heavy snow"), 77: ("🌨️", "Schneegriesel", "snow grains"),
    80: ("🌦️", "leichte Regenschauer", "light showers"), 81: ("🌦️", "Regenschauer", "showers"),
    82: ("⛈️", "heftige Regenschauer", "violent showers"), 85: ("🌨️", "leichte Schneeschauer", "light snow showers"),
    86: ("❄️", "starke Schneeschauer", "heavy snow showers"), 95: ("⛈️", "Gewitter", "thunderstorm"),
    96: ("⛈️", "Gewitter mit Hagel", "thunderstorm with hail"), 99: ("⛈️", "schweres Gewitter", "severe thunderstorm"),
}


def weather() -> dict | None:
    query = urllib.parse.urlencode({
        "latitude": LAT, "longitude": LON, "timezone": TZ, "forecast_days": 1,
        "current": "temperature_2m,weather_code,wind_speed_10m,wind_direction_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,"
                 "uv_index_max,sunrise,sunset",
    })
    data = fetch_json(f"https://api.open-meteo.com/v1/forecast?{query}") or {}
    current, daily = data.get("current"), data.get("daily") or {}
    if not current:
        return None
    today = {key: (values or [None])[0] for key, values in daily.items() if isinstance(values, list)}
    icon, de, en = WMO.get(current.get("weather_code"), ("❓", "unbekannt", "unknown"))
    degrees = current.get("wind_direction_10m")
    compass = tr("N NO O SO S SW W NW", "N NE E SE S SW W NW").split()
    return {
        "icon": icon, "label": tr(de, en), "temp": current.get("temperature_2m"),
        "wind": current.get("wind_speed_10m"),
        "wind_dir": compass[int((degrees + 22.5) // 45) % 8] if degrees is not None else "",
        "min": today.get("temperature_2m_min"), "max": today.get("temperature_2m_max"),
        "rain": today.get("precipitation_sum"), "rain_prob": today.get("precipitation_probability_max"),
        "uv": today.get("uv_index_max"),
        "sunrise": str(today.get("sunrise") or "")[11:16] or None,
        "sunset": str(today.get("sunset") or "")[11:16] or None,
    }


def moon_phase(now: datetime.datetime) -> str:
    """Mondphase aus dem mittleren synodischen Monat (auf etwa einen halben Tag genau)."""
    reference = datetime.datetime(2000, 1, 6, 18, 14, tzinfo=datetime.timezone.utc)
    age = ((now.astimezone(datetime.timezone.utc) - reference).total_seconds() / 86400) % 29.530588853
    phases = [
        ("🌑", "Neumond", "new moon"), ("🌒", "zunehmende Sichel", "waxing crescent"),
        ("🌓", "erstes Viertel", "first quarter"), ("🌔", "zunehmender Mond", "waxing gibbous"),
        ("🌕", "Vollmond", "full moon"), ("🌖", "abnehmender Mond", "waning gibbous"),
        ("🌗", "letztes Viertel", "last quarter"), ("🌘", "abnehmende Sichel", "waning crescent"),
    ]
    icon, de, en = phases[math.floor(age / 29.530588853 * 8 + 0.5) % 8]
    return f"{icon} {tr(de, en)}"


# ─── News, Hacker News, Forum ─────────────────────────────────────────
ATOM = "{http://www.w3.org/2005/Atom}"
RSS1 = "{http://purl.org/rss/1.0/}"


def load_feed(url: str) -> ET.Element | None:
    """Lädt einen Feed. Zeigt die URL auf eine Webseite, wird der dort verlinkte Feed benutzt."""
    data = fetch(url)
    if data is None:
        return None
    if re.match(rb"\s*<(!doctype html|html)", data, re.IGNORECASE):
        for tag in re.findall(r"<link\b[^>]*>", data.decode("utf-8", "replace"), re.IGNORECASE):
            if re.search(r"application/(rss|atom)\+xml", tag, re.IGNORECASE):
                href = re.search(r"""href=["']([^"']+)""", tag, re.IGNORECASE)
                target = urllib.parse.urljoin(url, html.unescape(href.group(1))) if href else ""
                if is_http(target) and target != url:
                    data = fetch(target)
                    break
        if data is None:
            return None
    try:
        return ET.fromstring(data.lstrip())
    except ET.ParseError as ex:
        print(f"  ⚠️  {url}: kein gültiges RSS/Atom ({ex})", file=sys.stderr)
        return None


def parse_feed(url: str, limit: int) -> list[dict]:
    """RSS 2.0, RSS 1.0 und Atom → [{title, url, date}]"""
    root = load_feed(url)
    if root is None:
        return []

    def text(entry, *tags):
        for tag in tags:
            el = entry.find(tag)
            value = "".join(el.itertext()).strip() if el is not None else ""
            if value:
                return value
        return ""

    out = []
    for entry in list(root.iter("item")) or list(root.iter(RSS1 + "item")) or list(root.iter(ATOM + "entry")):
        title = html.unescape(re.sub(r"<[^>]+>", "", text(entry, "title", RSS1 + "title", ATOM + "title")))
        link = text(entry, "link", RSS1 + "link")
        if not link:
            links = [el for el in entry.findall(ATOM + "link") if el.get("href")]
            best = next((el for el in links if el.get("rel", "alternate") == "alternate"), links[0] if links else None)
            link = best.get("href") if best is not None else ""
        link = urllib.parse.urljoin(url, link)
        if title and is_http(link):
            out.append({"title": " ".join(title.split()), "url": link,
                        "date": text(entry, "pubDate", ATOM + "published", ATOM + "updated")})
        if len(out) >= limit:
            break
    return out


def news(feeds: list[dict]) -> list[dict]:
    out, seen = [], set()
    for feed in feeds:
        # Beim Filtern mehr Einträge lesen, damit der Abschnitt gefüllt bleibt
        items = parse_feed(feed["url"], NEWS_PER_FEED * (4 if FILTER_POLITICS else 1))
        if FILTER_POLITICS:
            items = [i for i in items if not _POLITICAL_RE.search(i["title"])]
        items = items[:NEWS_PER_FEED]
        print(f"  {'✓' if items else '○'} {feed['name']}: {len(items)}")
        for item in items:
            if item["url"] not in seen:
                seen.add(item["url"])
                out.append({**item, "source": feed["name"]})
    return out


def hacker_news(limit: int = 5) -> list[dict]:
    base = "https://hacker-news.firebaseio.com/v0"
    out = []
    for story in (fetch_json(f"{base}/topstories.json") or [])[:limit]:
        item = fetch_json(f"{base}/item/{story}.json") or {}
        if item.get("title"):
            url = item.get("url")
            out.append({"title": item["title"],
                        "url": url if is_http(url) else f"https://news.ycombinator.com/item?id={story}"})
    return out


def age(raw: str) -> str:
    for parse in (email.utils.parsedate_to_datetime,
                  lambda s: datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))):
        try:
            minutes = int((datetime.datetime.now(datetime.timezone.utc) - parse(raw).astimezone()).total_seconds() // 60)
        except (ValueError, TypeError, IndexError):
            continue
        if minutes < 60:
            return f"{max(minutes, 0)} min"
        return f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"
    return "–"


# ─── GitHub, Kurse, BVG ───────────────────────────────────────────────
def github_stats() -> dict | None:
    user = urllib.parse.quote(GITHUB_USER, safe="")
    repos, page = [], 1
    while page <= 10:
        batch = fetch_json(f"https://api.github.com/users/{user}/repos?per_page=100&page={page}")
        if not isinstance(batch, list):
            return None if page == 1 else _github_sum(repos)
        repos += batch
        if len(batch) < 100:
            break
        page += 1
    return _github_sum(repos)


def _github_sum(repos: list[dict]) -> dict:
    return {"stars": sum(r.get("stargazers_count", 0) for r in repos),
            "issues": sum(r.get("open_issues_count", 0) for r in repos), "repos": len(repos)}


def crypto_prices() -> list[dict]:
    query = urllib.parse.urlencode({"ids": ",".join(CRYPTO), "vs_currencies": "eur", "include_24hr_change": "true"})
    data = fetch_json(f"https://api.coingecko.com/api/v3/simple/price?{query}") or {}
    return [{"name": coin.replace("-", " ").title(), "price": data[coin].get("eur"),
             "change": data[coin].get("eur_24h_change")} for coin in CRYPTO if isinstance(data.get(coin), dict)]


def metal_prices() -> list[dict]:
    """Gold und Silber je Gramm in Euro (Yahoo Finance); Änderung zum vorherigen Handelstag."""
    def closes(symbol: str) -> list[float]:
        # Mehrere Tage laden: mit nur einem Tag gibt es keinen Vergleichswert
        data = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=7d") or {}
        try:
            return [c for c in data["chart"]["result"][0]["indicators"]["quote"][0]["close"] if c]
        except (KeyError, IndexError, TypeError):
            return []

    euro = closes("EURUSD=X")
    if not euro:
        return []   # ohne Wechselkurs lieber nichts als einen geschätzten Preis
    out = []
    for name, symbol in ((tr("Gold (1 g)", "Gold (1 g)"), "GC=F"), (tr("Silber (1 g)", "Silver (1 g)"), "SI=F")):
        usd = closes(symbol)
        if usd:
            now = usd[-1] / euro[-1]
            before = usd[-2] / (euro[-2] if len(euro) > 1 else euro[-1]) if len(usd) > 1 else None
            out.append({"name": name, "price": now / 31.1034768,
                        "change": (now - before) / before * 100 if before else None})
    return out


def bvg_departures(limit: int = 6) -> list[dict]:
    stop = urllib.parse.quote(BVG_STOP, safe="")
    data = fetch_json(f"https://v6.bvg.transport.rest/stops/{stop}/departures?duration=30&results={limit}") or {}
    out = []
    for dep in (data.get("departures") or [])[:limit]:
        out.append({"line": (dep.get("line") or {}).get("name") or "?", "to": dep.get("direction") or "?",
                    "time": str(dep.get("when") or dep.get("plannedWhen") or "")[11:16] or "?",
                    "delay": round((dep.get("delay") or 0) / 60)})
    return out


# ─── Home Assistant ───────────────────────────────────────────────────
def hass_token() -> str:
    if SECRETS.get("HASS_TOKEN"):
        return SECRETS["HASS_TOKEN"]
    try:   # Hermes erneuert dieses OAuth-Token selbst
        data = json.loads((HERMES_HOME / "mcp-tokens" / "home-assistant.json").read_text(encoding="utf-8"))
        expires = float(data.get("expires_at") or 0)
        if not expires or expires > time.time() + 60:
            return data.get("access_token") or ""
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return ""


def home_assistant() -> dict | None:
    token = hass_token()
    if not token:
        print("  ⚠️  Home Assistant: kein gültiges Token gefunden", file=sys.stderr)
        return None
    states = fetch_json(f"{HASS_URL}/api/states", {"Authorization": f"Bearer {token}"})
    if not isinstance(states, list):
        return None
    result = {"errors": [], "warnings": [], "updates": []}
    for state in states:
        attrs = state.get("attributes") or {}
        name = attrs.get("friendly_name") or state.get("entity_id", "?")
        if state.get("state") == "error":
            result["errors"].append(name)
        elif state.get("state") == "warning":
            result["warnings"].append(name)
        elif state.get("state") == "on" and str(state.get("entity_id", "")).startswith("update."):
            result["updates"].append((name, attrs.get("installed_version") or "?", attrs.get("latest_version") or "?"))
    return result


def joke() -> str:
    lang = LANG if LANG in ("de", "en", "es", "fr") else "en"
    data = fetch_json(f"https://v2.jokeapi.dev/joke/Programming,Misc?lang={lang}&type=single&safe-mode") or {}
    return str(data.get("joke") or "")


# ─── HTML ─────────────────────────────────────────────────────────────
CSS = """
.briefing-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr)); gap: 1.25rem; margin: 1.5rem 0; }
.briefing-card { background: var(--card-bg, rgba(255,255,255,0.04)); border: 1px solid var(--border, rgba(255,255,255,0.08));
  border-radius: 14px; padding: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.08); min-width: 0; }
.briefing-card h3 { margin-top: 0; border-bottom: 1px solid var(--border, rgba(255,255,255,0.1)); padding-bottom: 0.5rem; font-size: 1.1rem; }
.briefing-card.wide { grid-column: 1 / -1; }
.weather-hero { display: flex; align-items: center; gap: 1rem; margin-bottom: 0.75rem; }
.weather-hero .icon { font-size: 3rem; line-height: 1; }
.weather-hero .temp { font-size: 2.25rem; font-weight: 600; line-height: 1; }
.weather-hero .label { opacity: 0.8; font-size: 0.95rem; margin-top: 0.3rem; }
.weather-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 0.5rem 1rem; font-size: 0.9rem; }
.weather-meta span { opacity: 0.7; display: block; font-size: 0.8rem; }
.weather-radar { max-width: 100%; height: auto; margin-top: 1rem; border-radius: 8px; }
.briefing-table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
.briefing-table th, .briefing-table td { padding: 0.45rem 0.55rem; text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--border, rgba(255,255,255,0.07)); overflow-wrap: anywhere; }
.briefing-table tr:last-child td { border-bottom: none; }
.briefing-table .num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.trend-up { color: #2ecc71; } .trend-down { color: #e74c3c; }
.source-tag { display: inline-block; font-size: 0.7rem; background: var(--accent-glow, rgba(255,255,255,0.12)); padding: 0.1rem 0.45rem;
  border-radius: 999px; margin-right: 0.4rem; text-transform: uppercase; letter-spacing: 0.04em; vertical-align: middle; }
.briefing-toc { background: var(--card-bg, rgba(255,255,255,0.03)); border-radius: 10px; padding: 0.75rem 1rem; margin: 1rem 0 1.5rem; font-size: 0.95rem; }
.briefing-toc ul { list-style: none; padding: 0; margin: 0.25rem 0 0; display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; }
blockquote.joke { border-left: 3px solid var(--accent, #888); padding: 0.5rem 1rem; margin: 0; font-style: italic;
  background: var(--card-bg, rgba(255,255,255,0.04)); border-radius: 0 8px 8px 0; white-space: pre-line; }
"""


def link(item: dict) -> str:
    return f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">{esc(item["title"])}</a>'


def table(rows: list[str], head: str = "") -> str:
    head = f"<thead>{head}</thead>" if head else ""
    return f'<table class="briefing-table">{head}<tbody>{"".join(rows)}</tbody></table>'


def trend(change) -> str:
    if change is None:
        return "–"
    up = change >= 0
    return (f'<span class="trend-{"up" if up else "down"}">{"▲" if up else "▼"} '
            f"{number(abs(change))} %</span>")


def price_table(rows: list[dict]) -> str:
    head = f'<tr><th></th><th class="num">{tr("Preis", "Price")}</th><th class="num">24 h</th></tr>'
    return table([f'<tr><td>{esc(r["name"])}</td><td class="num">{number(r["price"])} €</td>'
                  f'<td class="num">{trend(r["change"])}</td></tr>' for r in rows], head)


def weather_html(w: dict, now: datetime.datetime) -> str:
    facts = [
        ("Wind", f"{show(w['wind'], ' km/h')} {w['wind_dir']}"),
        (tr("Regen-Wkt.", "Chance of rain"), show(w["rain_prob"], " %")),
        (tr("Niederschlag", "Precipitation"), show(w["rain"], " mm")),
        (tr("UV-Index", "UV index"), show(w["uv"])),
        (tr("Sonnenaufgang", "Sunrise"), show(w["sunrise"])),
        (tr("Sonnenuntergang", "Sunset"), show(w["sunset"])),
        (tr("Mondphase", "Moon"), moon_phase(now)),
    ]
    radar = ""
    if 47.2 <= LAT <= 55.1 and 5.8 <= LON <= 15.1:   # der Film zeigt nur Deutschland
        radar = (f'<img class="weather-radar" alt="{tr("Wetter-Radar Deutschland", "Weather radar Germany")}" loading="lazy" '
                 f'src="https://www.wetterdienst.de/maps/radar/Radarfilm_Deutschland.gif?{int(now.timestamp())}">')
    return (f'<div class="weather-hero"><div class="icon">{w["icon"]}</div><div>'
            f'<div class="temp">{show(w["temp"], " °C")}</div>'
            f'<div class="label">{esc(w["label"])} · {tr("heute", "today")} {show(w["min"])} – {show(w["max"], " °C")}</div></div></div>'
            '<div class="weather-meta">' + "".join(f"<div><span>{k}</span>{esc(v)}</div>" for k, v in facts)
            + f"</div>{radar}")


def hass_html(ha: dict) -> str:
    parts = []
    if ha["errors"]:
        parts.append(f'<p class="trend-down"><strong>⚠️ {tr("Fehler", "Errors")}:</strong> {esc(", ".join(ha["errors"]))}</p>')
    if ha["warnings"]:
        parts.append(f'<p><strong>⚠️ {tr("Warnungen", "Warnings")}:</strong> {esc(", ".join(ha["warnings"]))}</p>')
    if ha["updates"]:
        parts.append(f'<p><strong>🔄 {tr("Updates verfügbar", "Updates available")}:</strong></p><ul>' + "".join(
            f"<li>{esc(n)} ({esc(str(a))} → {esc(str(b))})</li>" for n, a, b in ha["updates"]) + "</ul>")
    return "".join(parts) or f'<p>✅ {tr("Keine Meldungen und keine Updates.", "No issues and no updates.")}</p>'


def build_page(now: datetime.datetime, d: dict) -> str:
    missing = f'<p>{tr("Gerade nicht abrufbar.", "Currently unavailable.")}</p>'
    # (Anker, Kurzname, Überschrift, volle Breite, Inhalt)
    cards = [
        ("wetter", tr("Wetter", "Weather"), f"🌤️ {tr('Wetter', 'Weather')}" + (f" · {esc(PLACE)}" if PLACE else ""), True,
         weather_html(d["weather"], now) if d["weather"] else missing),
        ("news", "News", "📰 News", True,
         table([f'<tr><td><span class="source-tag">{esc(n["source"])}</span>{link(n)}</td></tr>' for n in d["news"]])
         if d["news"] else missing),
        ("hn", "Hacker News", "🔥 Hacker News", False,
         table([f"<tr><td>{link(n)}</td></tr>" for n in d["hn"]]) if d["hn"] else missing),
    ]
    if GITHUB_USER:
        gh = d["github"]
        cards.append(("github", "GitHub", f"🐙 GitHub (@{esc(GITHUB_USER)})", False, table([
            f'<tr><td>⭐ {tr("Sterne gesamt", "Total stars")}</td><td class="num">{gh["stars"]}</td></tr>',
            f'<tr><td>🐛 {tr("Offene Issues", "Open issues")}</td><td class="num">{gh["issues"]}</td></tr>',
            f'<tr><td>📦 Repositories</td><td class="num">{gh["repos"]}</td></tr>']) if gh else missing))
    if CRYPTO:
        cards.append(("krypto", tr("Krypto", "Crypto"), f"💰 {tr('Krypto', 'Crypto')} (EUR)", False,
                      price_table(d["crypto"]) if d["crypto"] else missing))
    if METALS:
        cards.append(("metalle", tr("Edelmetalle", "Metals"), f"💎 {tr('Edelmetalle', 'Precious metals')} (EUR)", False,
                      price_table(d["metals"]) if d["metals"] else missing))
    if BVG_STOP:
        cards.append(("bvg", "BVG", f"🚋 {tr('BVG-Abfahrten', 'BVG departures')}", False, table([
            f'<tr><td>{esc(b["line"])}</td><td>{esc(b["to"])}</td><td class="num">{esc(b["time"])}'
            f'{" (+%d)" % b["delay"] if b["delay"] > 0 else ""}</td></tr>' for b in d["bvg"]]) if d["bvg"] else missing))
    if FORUM_RSS:
        cards.append(("forum", "Forum", "📢 Forum", True, table([
            f'<tr><td style="white-space:nowrap;opacity:0.8">{age(f["date"])}</td><td>{link(f)}</td></tr>'
            for f in d["forum"]]) if d["forum"] else missing))
    if HASS_URL:
        cards.append(("hass", "Home Assistant", "🏠 Home Assistant", True, hass_html(d["hass"]) if d["hass"] else missing))
    if d["joke"]:
        cards.append(("fun", "Tech-Fun", "🎉 Tech-Fun", True, f'<blockquote class="joke">{esc(d["joke"])}</blockquote>'))

    title = f"{tr('Tägliches Briefing', 'Daily briefing')} – {long_date(now.date())}"
    toc = "".join(f'<li><a href="#{anchor}">{name}</a></li>' for anchor, name, *_ in cards)
    body = "\n".join(f'<section class="briefing-card{" wide" if wide else ""}" id="{anchor}"><h3>{head}</h3>{content}</section>'
                     for anchor, _, head, wide, content in cards)
    owner = f"© {now.year} {esc(USER_NAME)} · " if USER_NAME else ""
    return f"""<!DOCTYPE html>
<html lang="{esc(LANG)}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<link rel="icon" href="/static/portal/logo.png" type="image/png">
<link rel="stylesheet" href="/blog/style.css">
<script src="/blog/site-header.js" defer></script>
<style>{CSS}</style>
</head>
<body data-page="briefing">
<div id="site-header"></div>
<section class="hero">
<h2>📰 {title}</h2>
<p>{tr("Dein Tagesüberblick · erzeugt um", "Your daily overview · generated at")} {now:%H:%M}</p>
</section>
<main>
<article class="post full"><div class="content">
<nav class="briefing-toc"><strong>📌 {tr("Sprungmarken", "Jump to")}:</strong><ul>{toc}</ul></nav>
<div class="briefing-grid">
{body}
</div>
</div></article>
</main>
<footer><p>{owner}{tr("generiert von", "generated by")} {esc(AGENT_NAME)}</p></footer>
</body>
</html>
"""


# ─── Telegram ─────────────────────────────────────────────────────────
TELEGRAM_LIMIT = 3900   # Telegram erlaubt 4096 Zeichen


def telegram_text(now: datetime.datetime, d: dict) -> str:
    def anchor(item: dict) -> str:
        return f'<a href="{esc(item["url"])}">{esc(item["title"][:200])}</a>'

    def prices(rows: list[dict]) -> list[str]:
        return [f"• {esc(r['name'])}: {number(r['price'])} €" + (
            f" ({'▲' if r['change'] >= 0 else '▼'} {number(abs(r['change']))} %)" if r["change"] is not None else "") for r in rows]

    blocks = [[f"<b>📰 {tr('Tägliches Briefing', 'Daily briefing')} – {long_date(now.date())}</b>"]]
    w = d["weather"]
    if w:
        blocks.append([f"{w['icon']} <b>{tr('Wetter', 'Weather')}{' ' + esc(PLACE) if PLACE else ''}</b>: {esc(w['label'])}",
                       f"{show(w['temp'], ' °C')} ({show(w['min'])} – {show(w['max'], ' °C')}) | "
                       f"Wind {show(w['wind'], ' km/h')} | UV {show(w['uv'])}"])
    if d["news"]:
        # Reihum aus jedem Feed eine Meldung, sonst käme nur der erste Feed vor
        by_source: dict[str, list[dict]] = {}
        for item in d["news"]:
            by_source.setdefault(item["source"], []).append(item)
        mixed = [group[i] for i in range(NEWS_PER_FEED) for group in by_source.values() if i < len(group)]
        blocks.append(["<b>📰 News</b>"] + [f"• {anchor(n)}" for n in mixed[:max(8, len(by_source))]])
    if d["crypto"]:
        blocks.append([f"<b>💰 {tr('Krypto', 'Crypto')}</b>"] + prices(d["crypto"]))
    if d["metals"]:
        blocks.append([f"<b>💎 {tr('Edelmetalle', 'Precious metals')}</b>"] + prices(d["metals"]))
    if d["forum"]:
        blocks.append(["<b>📢 Forum</b>"] + [f"• {anchor(f)} ({age(f['date'])})" for f in d["forum"][:5]])
    ha = d["hass"]
    if ha and any(ha.values()):
        lines = ["<b>🏠 Home Assistant</b>"]
        if ha["errors"]:
            lines.append(f"⚠️ {tr('Fehler', 'Errors')}: {esc(', '.join(ha['errors'])[:800])}")
        if ha["warnings"]:
            lines.append(f"⚠️ {tr('Warnungen', 'Warnings')}: {esc(', '.join(ha['warnings'])[:800])}")
        if ha["updates"]:
            lines.append(f"🔄 {len(ha['updates'])} {tr('Updates verfügbar', 'updates available')}")
        blocks.append(lines)
    if d["joke"]:
        blocks.append(["<b>🎉 Tech-Fun</b>", esc(d["joke"][:1000])])
    return "\n\n".join("\n".join(block) for block in blocks)


def split_message(text: str) -> list[str]:
    """An Zeilenenden teilen, damit kein HTML-Tag zerschnitten wird."""
    chunks, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > TELEGRAM_LIMIT:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    return [c for c in chunks + [current] if c.strip()]


def send_telegram(text: str) -> bool:
    token = SECRETS.get("TELEGRAM_BOT_TOKEN")
    chat = SECRETS.get("TELEGRAM_CHAT_ID") or SECRETS.get("TELEGRAM_HOME_CHANNEL")
    if not token or not chat:
        print("  ⚠️  Telegram: TELEGRAM_BOT_TOKEN oder TELEGRAM_CHAT_ID fehlt", file=sys.stderr)
        return False
    for chunk in split_message(text):
        body = json.dumps({"chat_id": chat, "text": chunk, "parse_mode": "HTML",
                           "disable_web_page_preview": True}).encode("utf-8")
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read()
        except urllib.error.HTTPError as ex:
            detail = ex.read().decode("utf-8", "replace")[:200]
            print(f"  ⚠️  Telegram: HTTP {ex.code} {detail}", file=sys.stderr)
            return False
        except OSError as ex:   # die URL enthält das Token und darf nicht ins Log
            print(f"  ⚠️  Telegram: {type(ex).__name__}", file=sys.stderr)
            return False
    return True


# ─── Ablauf ───────────────────────────────────────────────────────────
def main() -> int:
    now = datetime.datetime.now()
    feeds, origin = load_feeds()
    print(f"☕ Briefing {now:%d.%m.%Y %H:%M}\n📡 {len(feeds)} News-Feeds aus: {origin}")
    data = {
        "weather": weather(),
        "news": news(feeds),
        "hn": hacker_news(),
        "github": github_stats() if GITHUB_USER else None,
        "crypto": crypto_prices() if CRYPTO else [],
        "metals": metal_prices() if METALS else [],
        "bvg": bvg_departures() if BVG_STOP else [],
        "forum": parse_feed(FORUM_RSS, 10) if FORUM_RSS else [],
        "hass": home_assistant() if HASS_URL else None,
        "joke": joke(),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build_page(now, data), encoding="utf-8")
    print(f"✅ {OUTPUT}")
    if TELEGRAM:
        if not send_telegram(telegram_text(now, data)):
            return 1
        print("✅ Telegram gesendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
