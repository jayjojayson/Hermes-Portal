#!/usr/bin/env python3
"""Hermes Portal — News-Generator
=================================

Lädt die im Portal hinterlegten RSS-/Atom-Feeds, sortiert die Meldungen nach
Themen und schreibt pro Tagesabschnitt (Morgen, Mittag, Nachmittag, Abend)
einen Bericht nach ``<blog>/posts/``. Dazu kommen ``posts.json`` für die
News-Seite des Portals und ``feed.xml``.

Welche Feeds werden benutzt? In dieser Reihenfolge:
    1. ENV ``NEWS_RSS_FEEDS`` (JSON-Liste)
    2. ``portal_config.json`` neben diesem Skript. Das Portal schreibt sie bei
       jedem Speichern der Einstellungen (Settings → App → RSS-Feeds). So
       gelten deine Feeds auch dann, wenn Hermes das Skript per Cronjob startet.
    3. ``DEFAULT_FEEDS`` weiter unten, nur wenn beides fehlt.

Weitere Einstellungen (gleiche Namen als ENV oder in ``portal_config.json``):
    PORTAL_BLOG_DIR       Absoluter Pfad zu blog/ (Default: Ordner des Skripts)
    PORTAL_POSTS_SUBDIR   Unterordner für die Berichte (Default: posts)
    PORTAL_LANGUAGE       Sprache der Berichte und Ziel der Übersetzung
    NEWS_FILTER_POLITICS  1/0 – politische Schlagzeilen aussortieren
    NEWS_TRANSLATE        1/0 – fremdsprachige Meldungen übersetzen. Titel und
                          Kurztext gehen dafür an die MyMemory-API.

Eigenes Layout: Liegt in posts/ eine ``template.html`` mit den Platzhaltern
{{TITLE}}, {{DATE}}, {{CATEGORIES}}, {{TAGS}}, {{CONTENT}} und {{SOURCES}},
wird sie anstelle der eingebauten Vorlage benutzt.

Testen:  PORTAL_BLOG_DIR=/tmp/blog python3 blog_generator.py
Nur Python-Standardbibliothek nötig.
"""
from __future__ import annotations

import datetime
import email.utils
import html
import json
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
        return os.environ[name]
    value = _PORTAL.get(name)
    return default if value is None else str(value)


DEFAULT_FEEDS = [
    {"name": "Heise News",       "url": "https://www.heise.de/rss/heise-atom.xml"},
    {"name": "Heise KI",         "url": "https://www.heise.de/thema/Kuenstliche-Intelligenz.xml"},
    {"name": "Heise Smart Home", "url": "https://www.heise.de/thema/Smart-Home.xml"},
]


def load_feeds() -> tuple[list[dict], str]:
    """(Feeds, Herkunft) – Einträge ohne http(s)-URL fallen weg."""
    raw = setting("NEWS_RSS_FEEDS").strip()
    if raw:
        try:
            feeds = [{"name": str(f.get("name") or "").strip(), "url": str(f["url"]).strip()}
                     for f in json.loads(raw)
                     if isinstance(f, dict) and str(f.get("url") or "").strip().startswith(("http://", "https://"))]
        except (ValueError, TypeError):
            feeds = []
        if feeds:
            return feeds, "Umgebung" if "NEWS_RSS_FEEDS" in os.environ else "Portal-Einstellungen"
    return DEFAULT_FEEDS, "Standard-Feeds (keine Portal-Einstellungen gefunden)"


BLOG_DIR = Path(setting("PORTAL_BLOG_DIR") or HERE)
POSTS_SUBDIR = setting("PORTAL_POSTS_SUBDIR", "posts").strip("/") or "posts"
POSTS_DIR = BLOG_DIR / POSTS_SUBDIR
USED_FILE = POSTS_DIR / ".used_articles.json"
AGENT_NAME = setting("PORTAL_AGENT_NAME", "Hermes")
USER_NAME = setting("PORTAL_USER_NAME", "")
LANG = (setting("PORTAL_LANGUAGE", "de") or "de").lower()[:2]
FILTER_POLITICS = setting("NEWS_FILTER_POLITICS", "1") != "0"
TRANSLATE = setting("NEWS_TRANSLATE", "1") != "0"

MAX_PER_FEED = 5      # neue Meldungen pro Feed und Bericht
KEEP_USED_DAYS = 7    # so lange gilt eine Meldung als schon verwendet
KEEP_POSTS = 200      # Einträge in posts.json

# Viele Feeds weisen den Standard-User-Agent von urllib mit 403 ab.
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.5",
}


def tr(de: str, en: str) -> str:
    return de if LANG == "de" else en


# ─── Politik-Filter ───────────────────────────────────────────────────
# Ganze Wörter, bewusst knapp gehalten. Abschaltbar unter Settings → App.
POLITICAL_KEYWORDS = [
    "politik", "politisch", "bundestag", "wahlkampf", "bundestagswahl", "kanzler", "kanzlerin",
    "minister", "ministerium", "regierung", "bundesregierung", "landtag", "parlament",
    "abgeordnete", "fraktion", "partei", "cdu", "csu", "spd", "grüne", "afd", "fdp", "linke", "bsw",
    "ukraine", "russland", "putin", "selenskyj", "nato", "eu-kommission", "eu-parlament",
    "migration", "flüchtling", "asyl", "kundgebung", "terror", "israel", "palästina", "gaza",
    "nahost", "embargo", "trump", "biden", "weltpolitik",
]
_POLITICAL_RE = re.compile(r"\b(" + "|".join(map(re.escape, POLITICAL_KEYWORDS)) + r")\b", re.IGNORECASE)


def is_political(text: str) -> bool:
    return bool(FILTER_POLITICS and _POLITICAL_RE.search(text or ""))


# ─── Themen ───────────────────────────────────────────────────────────
# Reihenfolge = Reihenfolge im Bericht. Eine Meldung landet beim ersten
# passenden Thema. Passt keines, steht sie unter dem Namen ihres Feeds.
CATEGORIES = {
    "Home Assistant": ["home assistant", "home-assistant", "hass.io", "hacs", "lovelace"],
    "Homematic": ["homematic", "homematic ip", "eq-3", "ccu3"],
    "Shelly": ["shelly"],
    "Tasmota": ["tasmota", "sonoff"],
    "ESPHome": ["esp32", "esp8266", "esphome"],
    "Energie": ["solar", "photovoltaik", "pv-anlage", "batteriespeicher", "wechselrichter",
                "hausspeicher", "victron", "wallbox", "balkonkraftwerk", "solaranlage", "stromspeicher"],
    "Robotik": ["roboter", "robot", "robotics", "robotik", "lidar", "mähroboter", "saugroboter", "drohne"],
    "Mini-PCs": ["mini-pc", "mini pc", "raspberry pi", "raspberry", "orange pi", "banana pi",
                 "beelink", "minisforum"],
    "KI": ["künstliche intelligenz", "llm", "ollama", "llama", "mistral", "gguf", "lm studio",
           "hugging face", "sprachmodell", "language model", "openai", "chatgpt", "gpt",
           "gemini", "copilot", "chatbot", "ki", "ai"],
    "Smart Home": ["smarthome", "smart home", "smart-home", "iobroker", "zigbee", "z-wave",
                   "matter-standard", "alexa", "google home", "homekit"],
    "Hardware": ["cpu", "gpu", "mainboard", "arbeitsspeicher", "grafikkarte", "ssd", "nvme", "prozessor",
                 "netzteil", "monitor", "ryzen", "radeon", "geforce", "rtx", "nvidia", "amd", "intel",
                 "snapdragon", "apple silicon", "tsmc", "oled", "iphone", "ipad", "macbook", "pixel",
                 "playstation", "xbox", "nintendo"],
}
_CATEGORY_RE = {name: re.compile(r"\b(" + "|".join(map(re.escape, words)) + r")\b", re.IGNORECASE)
                for name, words in CATEGORIES.items()}


def categorize(item: dict) -> str:
    """Titel zählt vor dem Text, damit Randerwähnungen nicht das Thema bestimmen."""
    for text in (item["title"], item["summary"]):
        for name, pattern in _CATEGORY_RE.items():
            if pattern.search(text):
                return name
    return item["source"]


# ─── Feeds laden ──────────────────────────────────────────────────────
ATOM = "{http://www.w3.org/2005/Atom}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
RSS1 = "{http://purl.org/rss/1.0/}"


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def _is_http(url: str) -> bool:
    return (url or "").startswith(("http://", "https://"))


def _node_text(el) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def _first(entry, *tags: str) -> str:
    for tag in tags:
        text = _node_text(entry.find(tag))
        if text:
            return text
    return ""


def _entry_link(entry, base: str) -> str:
    link = _first(entry, "link", RSS1 + "link")
    if not link:
        links = [el for el in entry.findall(ATOM + "link") if el.get("href")]
        best = next((el for el in links if el.get("rel", "alternate") == "alternate"), links[0] if links else None)
        link = best.get("href") if best is not None else ""
    return urllib.parse.urljoin(base, link.strip()) if link else ""


def _entry_image(entry, raw_html: str) -> str:
    for el in list(entry.iter(MEDIA + "content")) + list(entry.iter(MEDIA + "thumbnail")):
        kind = el.get("medium") or el.get("type") or "image"
        if kind.startswith("image") and _is_http(el.get("url", "")):
            return el.get("url")
    for el in list(entry.iter("enclosure")) + [e for e in entry.iter(ATOM + "link") if e.get("rel") == "enclosure"]:
        url = el.get("url") or el.get("href") or ""
        if (el.get("type") or "").startswith("image") and _is_http(url):
            return url
    match = re.search(r"<img[^>]+src=[\"']([^\"']+)", raw_html or "")
    url = html.unescape(match.group(1)) if match else ""
    return url if _is_http(url) else ""


def _parse_date(raw: str) -> str:
    """Einheitliches Datum in Ortszeit; Unbekanntes bleibt, wie es ist."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    for parse in (email.utils.parsedate_to_datetime,
                  lambda s: datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))):
        try:
            return parse(raw).astimezone().strftime("%d.%m.%Y %H:%M")
        except (ValueError, TypeError, IndexError):
            continue
    return raw


def source_name(feed: dict) -> str:
    if feed.get("name") and not _is_http(feed["name"]):
        return feed["name"]
    host = urllib.parse.urlsplit(feed["url"]).hostname or feed["url"]
    return re.sub(r"^(www|rss|feeds?)\.", "", host)


def download(url: str) -> bytes | None:
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HTTP_HEADERS), timeout=15) as resp:
                return resp.read()
        except urllib.error.HTTPError as ex:
            if ex.code == 429 and attempt == 1:   # Google News drosselt gelegentlich
                time.sleep(4)
                continue
            print(f"  ⚠️  HTTP {ex.code}: {url}", file=sys.stderr)
        except (OSError, ValueError) as ex:
            print(f"  ⚠️  {url}: {ex}", file=sys.stderr)
        return None
    return None


def load_feed(url: str) -> ET.Element | None:
    """Lädt einen Feed. Zeigt die URL auf eine Webseite, wird der dort verlinkte Feed benutzt."""
    data = download(url)
    if data is None:
        return None
    if re.match(rb"\s*<(!doctype html|html)", data, re.IGNORECASE):
        for tag in re.findall(r"<link\b[^>]*>", data.decode("utf-8", "replace"), re.IGNORECASE):
            if re.search(r"application/(rss|atom)\+xml", tag, re.IGNORECASE):
                href = re.search(r"""href=["']([^"']+)""", tag, re.IGNORECASE)
                target = urllib.parse.urljoin(url, html.unescape(href.group(1))) if href else ""
                if _is_http(target) and target != url:
                    data = download(target)
                    break
        if data is None:
            return None
    try:
        return ET.fromstring(data.lstrip())
    except ET.ParseError as ex:
        print(f"  ⚠️  {url}: kein gültiges RSS/Atom ({ex})", file=sys.stderr)
        return None


def fetch_feed(feed: dict, used: set[str]) -> list[dict]:
    """Bis zu MAX_PER_FEED neue Meldungen eines RSS- oder Atom-Feeds."""
    name = source_name(feed)
    root = load_feed(feed["url"])
    if root is None:
        return []
    entries = list(root.iter("item")) or list(root.iter(RSS1 + "item")) or list(root.iter(ATOM + "entry"))
    lang = (root.get("{http://www.w3.org/XML/1998/namespace}lang")
            or _node_text(root.find("channel/language")) or "").lower()[:2]
    google = "news.google." in feed["url"]
    items, political, known = [], 0, 0
    for entry in entries:
        title = _strip_html(_first(entry, "title", RSS1 + "title", ATOM + "title"))
        link = _entry_link(entry, feed["url"])
        if not title or not _is_http(link):
            continue
        if google:   # „Titel - Quelle" → „Titel"
            title = re.sub(r"\s+-\s+[^-]+$", "", title)
        if link in used:
            known += 1
            continue
        teaser = _first(entry, "description", RSS1 + "description", ATOM + "summary")
        body = _first(entry, CONTENT + "encoded", ATOM + "content") or teaser
        full = _strip_html(body)
        summary = _strip_html(teaser) or full
        if is_political(f"{title} {summary}"):
            political += 1
            continue
        used.add(link)
        items.append({
            "title": title, "url": link, "source": name, "lang": lang,
            "summary": _shorten(summary, 300), "full": _shorten(full or summary, 2000),
            "date": _parse_date(_first(entry, "pubDate", ATOM + "published", ATOM + "updated",
                                       "{http://purl.org/dc/elements/1.1/}date")),
            "image": _entry_image(entry, body if "<img" in body else teaser),
        })
        if len(items) >= MAX_PER_FEED:
            break
    extra = "".join([f", {known} schon verwendet" if known else "", f", {political} politisch" if political else ""])
    print(f"  {'✓' if items else '○'} {name}: {len(items)} neu von {len(entries)}{extra}")
    return items


# ─── Übersetzung ──────────────────────────────────────────────────────
_STOPWORDS = {
    "de": {"der", "die", "das", "und", "ist", "mit", "für", "von", "ein", "eine", "nicht", "auf", "im", "den"},
    "en": {"the", "and", "is", "with", "for", "of", "a", "an", "not", "on", "in", "to", "you", "that"},
    "fr": {"le", "la", "les", "et", "est", "avec", "pour", "de", "une", "un", "des", "du", "dans"},
    "es": {"el", "la", "los", "y", "es", "con", "para", "de", "una", "un", "las", "del", "en"},
}
_translation_ok = True


def detect_language(item: dict) -> str:
    """Sprache aus dem Text, sonst aus den Feed-Angaben (die stimmen nicht immer)."""
    words = re.findall(r"[a-zäöüßàâçéèêëîïôûñáíóú]+", f"{item['title']} {item['full']}".lower())
    scores = {code: sum(w in stop for w in words) for code, stop in _STOPWORDS.items()}
    ranked = sorted(scores, key=scores.get, reverse=True)
    if scores[ranked[0]] >= 3 and scores[ranked[0]] > scores[ranked[1]]:
        return ranked[0]
    return item["lang"]


def translate(text: str, source: str) -> str | None:
    """MyMemory-API (kostenlos, höchstens 500 Bytes je Anfrage)."""
    global _translation_ok
    if not text or not _translation_ok:
        return None
    while len(text.encode("utf-8")) > 480:
        text = _shorten(text, len(text) - 40)
    query = urllib.parse.urlencode({"q": text, "langpair": f"{source}|{LANG}"})
    try:
        req = urllib.request.Request(f"https://api.mymemory.translated.net/get?{query}", headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        result = html.unescape((data.get("responseData") or {}).get("translatedText") or "")
        if str(data.get("responseStatus")) == "200" and result and "MYMEMORY WARNING" not in result:
            return result
        reason = data.get("responseDetails") or "Tageslimit erreicht"
    except (OSError, ValueError) as ex:
        reason = ex
    print(f"  ⚠️  Übersetzung ausgesetzt: {reason}", file=sys.stderr)
    _translation_ok = False   # nicht für jede weitere Meldung erneut warten
    return None


def translate_items(items: list[dict]) -> None:
    for item in items:
        source = detect_language(item)
        if not source or source == LANG:
            continue
        title, summary = translate(item["title"], source), translate(item["summary"], source)
        if title and summary:
            item.update(title=title, summary=summary, full=summary)


# ─── HTML ─────────────────────────────────────────────────────────────
DEFAULT_TEMPLATE = """<!DOCTYPE html>
<html lang="{{LANG}}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{TITLE}}</title>
<link rel="icon" href="/static/portal/logo.png" type="image/png">
<link rel="stylesheet" href="/blog/style.css">
<script src="/blog/site-header.js" defer></script>
</head>
<body data-page="news">
<div id="site-header"></div>
<main>
<article class="post full">
<h2>{{TITLE}}</h2>
<p class="meta">{{DATE}} | {{L_CATEGORIES}}: {{CATEGORIES}} | Tags: {{TAGS}}</p>
<div class="content">
{{CONTENT}}
</div>
<p class="meta">{{L_SOURCES}}: {{SOURCES}}</p>
<p class="back-link"><a href="/news/">← {{L_BACK}}</a></p>
</article>
</main>
<footer><p>{{FOOTER}}</p></footer>
</body>
</html>
"""


def render_item(item: dict) -> str:
    e = {key: html.escape(value) for key, value in item.items()}
    image = (f'<div class="news-img"><img src="{e["image"]}" alt="" loading="lazy" '
             'onerror="this.parentElement.remove()"></div>' if item["image"] else "")
    date = f' | {e["date"]}' if item["date"] else ""
    return f"""<div class="news-item">
{image}
<h4 class="news-title">{e["title"]}</h4>
<div class="news-summary">
<p class="news-desc">{e["summary"]}</p>
<button class="read-more-btn" onclick="toggleArticle(this)">{tr("Weiterlesen", "Read more")}</button>
</div>
<div class="news-full">
<p>{e["full"]}</p>
<a href="{e["url"]}" class="external-link" target="_blank" rel="noopener">{tr("Vollständigen Artikel lesen auf", "Read the full article on")} {e["source"]} →</a>
</div>
<p class="news-meta"><span class="source">{tr("Quelle", "Source")}: {e["source"]}</span>{date}</p>
</div>"""


def group_items(items: list[dict]) -> dict[str, list[dict]]:
    """Meldungen je Thema: erst die festen Themen, dann die Feed-Namen."""
    groups: dict[str, list[dict]] = {name: [] for name in CATEGORIES}
    for item in items:
        groups.setdefault(categorize(item), []).append(item)
    return {name: group for name, group in groups.items() if group}


def render_post(title: str, date: str, groups: dict[str, list[dict]], tags: list[str], sources: list[str]) -> str:
    content = "\n".join(
        f'<h3>{html.escape(name)}</h3>\n<div class="news-grid">\n'
        + "\n".join(render_item(item) for item in group) + "\n</div>"
        for name, group in groups.items())
    custom = POSTS_DIR / "template.html"
    template = custom.read_text(encoding="utf-8") if custom.is_file() else DEFAULT_TEMPLATE
    owner = f"© {date[:4]} {USER_NAME} · " if USER_NAME else ""
    values = {
        "LANG": LANG, "TITLE": html.escape(title), "DATE": date,
        "CATEGORIES": html.escape(", ".join(groups)), "TAGS": html.escape(", ".join(tags)),
        "SOURCES": html.escape(", ".join(sources)),
        "L_CATEGORIES": tr("Kategorien", "Categories"), "L_SOURCES": tr("Quellen", "Sources"),
        "L_BACK": tr("Zurück zur Übersicht", "Back to overview"),
        "FOOTER": html.escape(owner + tr("generiert von ", "generated by ") + AGENT_NAME),
        "CONTENT": content,
    }
    # In einem Durchgang ersetzen, damit Platzhalter in Meldungen nichts auslösen
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), template)


# ─── Übersichten ──────────────────────────────────────────────────────
def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def update_posts_json(post: dict) -> list[dict]:
    """Neuen Bericht oben einfügen; vorhandene Einträge bleiben erhalten."""
    path = BLOG_DIR / "posts.json"
    data = load_json(path, [])
    existing = data.get("posts", []) if isinstance(data, dict) else data
    keep = [p for p in existing if isinstance(p, dict)
            and p.get("slug") != post["slug"] and p.get("file") != post["file"]]
    posts = ([post] + keep)[:KEEP_POSTS]
    path.write_text(json.dumps({"posts": posts}, ensure_ascii=False, indent=2), encoding="utf-8")
    return posts


def write_rss(posts: list[dict]) -> None:
    entries = []
    for post in posts[:30]:
        # Ältere posts.json-Einträge kennen nur "file"
        rel = post.get("path") or (f"{POSTS_SUBDIR}/{post['file']}" if post.get("file") else "")
        try:
            day = datetime.datetime.strptime(str(post.get("date"))[:10], "%Y-%m-%d")
        except ValueError:
            continue
        entries.append(
            f"<item><title>{html.escape(str(post.get('title', '')))}</title>"
            f"<link>/blog/{html.escape(rel)}</link><guid isPermaLink=\"false\">{html.escape(rel)}</guid>"
            f"<pubDate>{email.utils.format_datetime(day)}</pubDate>"
            f"<description>{html.escape(str(post.get('summary', '')))}</description></item>")
    (BLOG_DIR / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{html.escape(AGENT_NAME)} News</title><link>/news/</link>"
        f"<description>{tr('Tagesberichte aus den Portal-Feeds', 'Daily reports from the portal feeds')}</description>"
        f"<language>{LANG}</language>\n" + "\n".join(entries) + "\n</channel></rss>\n", encoding="utf-8")


# ─── Ablauf ───────────────────────────────────────────────────────────
def time_slot(hour: int) -> tuple[str, str]:
    if hour < 11:
        return tr("morgen", "morning"), tr("Morgendlicher Tech-Überblick", "Morning tech overview")
    if hour < 15:
        return tr("mittag", "noon"), tr("Mittags-Update: Die wichtigsten News", "Midday update: the top news")
    if hour < 19:
        return tr("nachmittag", "afternoon"), tr("Nachmittags-Spotlight", "Afternoon spotlight")
    return tr("abend", "evening"), tr("Abend-Briefing: Was heute wichtig war", "Evening briefing: what mattered today")


def slugify(text: str) -> str:
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def main() -> int:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now()
    today = now.date().isoformat()
    slot, headline = time_slot(now.hour)
    title = f"{headline} – {now:%d.%m.%Y}"
    slug = f"{today}-{slugify(headline)}"
    post_path = POSTS_DIR / f"{slug}.html"

    feeds, origin = load_feeds()
    print(f"📰 {title}\n📡 {len(feeds)} Feeds aus: {origin}")

    cutoff = (now - datetime.timedelta(days=KEEP_USED_DAYS)).isoformat()
    stored = load_json(USED_FILE, {})
    used = {link: day for link, day in stored.items() if str(day) >= cutoff} if isinstance(stored, dict) else {}
    # Läuft derselbe Tagesabschnitt erneut, wird sein Bericht mit den aktuellen
    # Feeds neu gebaut. Seine eigenen Meldungen gelten dabei nicht als verwendet.
    if post_path.is_file():
        for link in re.findall(r'href="(https?://[^"]+)" class="external-link"', post_path.read_text(encoding="utf-8")):
            used.pop(html.unescape(link), None)

    seen = set(used)
    items: list[dict] = []
    for feed in feeds:
        items.extend(fetch_feed(feed, seen))
    if not items:
        print("ℹ️  Keine neuen Meldungen, es wurde kein Bericht geschrieben.")
        return 0

    groups = group_items(items)   # vor dem Übersetzen, die Stichwörter passen auf das Original
    if TRANSLATE:
        translate_items(items)
    sources = list(dict.fromkeys(item["source"] for item in items))
    tags = ["news", today, slot]
    post_path.write_text(render_post(title, today, groups, tags, sources), encoding="utf-8")

    ordered = [item for group in groups.values() for item in group]
    posts = update_posts_json({
        "title": title, "slug": slug, "file": post_path.name, "path": f"{POSTS_SUBDIR}/{post_path.name}",
        "date": today, "summary": _shorten("; ".join(item["title"] for item in ordered[:4]), 300),
        "categories": list(groups), "tags": tags, "source": ", ".join(sources),
        "image": next((item["image"] for item in ordered if item["image"]), ""),
    })
    write_rss(posts)
    used.update({item["url"]: today for item in items})
    USED_FILE.write_text(json.dumps(used, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ {post_path}\n📊 {len(items)} Meldungen aus {len(sources)} Quellen, {len(groups)} Themen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
