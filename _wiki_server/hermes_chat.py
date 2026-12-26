#!/usr/bin/env python3
"""Hermes Portal – Chat über die echten Hermes-Sessions.

Der Chat im Portal zeigt die Sessions, die Hermes selbst in ``state.db``
speichert (dieselben, die auch ``hermes sessions list`` und die Hermes-
Desktop-App anzeigen). Neue Nachrichten gehen über die Hermes-CLI
(``hermes chat -Q -q … --resume <id>``), sodass Verlauf, Tools, Memory und
Skills exakt wie in der CLI funktionieren.

Aufbau:

* **Lesen** – ein kleines Python-Skript läuft *auf dem Agent-Host* (lokal
  oder per SSH) und liest ``state.db`` read-only. So muss die Datenbank
  nicht übers Netz kopiert werden und das Schema darf zwischen Hermes-
  Versionen variieren (Spalten werden per ``PRAGMA table_info`` erkannt).
* **Schreiben** – jede Nachricht startet einen Hermes-Prozess im Hintergrund
  (:class:`ChatJob`). Das Frontend pollt den Status, der Prozess kann
  jederzeit gestoppt werden (SIGINT → SIGTERM).
* **Verwalten** – Umbenennen und Löschen laufen über ``hermes sessions
  rename`` / ``hermes sessions delete``, damit Hermes seine eigene
  Konsistenz (FTS-Index, Lineage) selbst pflegt.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from config import DATA_DIR, get_config
import hermes_live
from hermes_client import get_client


# ---------------------------------------------------------------------------
# Remote-Leseskript (läuft auf dem Agent-Host, Python >= 3.6, nur stdlib)
# ---------------------------------------------------------------------------

_READER_SCRIPT = r'''
import json, os, sqlite3, sys, time

HIDDEN_SOURCES = {"cron", "webhook", "push", "kanban", "tool", "oneshot",
                  "subagent", "delegate", "delegation"}
# Messenger-Gateways: Kind-Sessions entstehen dort durch /new, /reset oder den
# automatischen Tages-/Leerlauf-Reset und sind echte Unterhaltungen.
GATEWAY_SOURCES = {"telegram", "discord", "whatsapp", "signal", "slack", "matrix",
                   "mattermost", "email", "sms", "homeassistant", "dingtalk", "feishu",
                   "wecom", "weixin", "qq", "line", "teams", "bluebubbles", "imessage"}
LIVE_SECONDS = 15 * 60


def compressed(reason):
    return bool(reason) and "compress" in str(reason).lower()


def connect(db):
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def cols(con, table):
    return set(r[1] for r in con.execute("PRAGMA table_info(%s)" % table))


def col(name, have, alias="s"):
    return ("%s.%s" % (alias, name)) if name in have else "NULL"


def session_rows(con, where="", params=(), limit=1000):
    sc = cols(con, "sessions")
    join = ""
    pend = "NULL"
    psrc = "NULL"
    if "parent_session_id" in sc:
        join = "LEFT JOIN sessions p ON p.id = s.parent_session_id"
        if "end_reason" in sc:
            pend = "p.end_reason"
        if "source" in sc:
            psrc = "p.source"
    sql = """
        SELECT s.id AS id,
               %(source)s AS source, %(title)s AS title,
               %(started)s AS started_at, %(ended)s AS ended_at,
               %(reason)s AS end_reason, %(mc)s AS message_count,
               %(model)s AS model, %(parent)s AS parent_id,
               %(archived)s AS archived, %(pinned)s AS pinned, %(cwd)s AS cwd,
               %(pend)s AS parent_end_reason, %(psrc)s AS parent_source,
               %(mcfg)s AS model_config, %(csrc)s AS created_source,
               %(tin)s AS input_tokens, %(tout)s AS output_tokens,
               %(tcr)s AS cache_read_tokens, %(tcw)s AS cache_write_tokens,
               %(trs)s AS reasoning_tokens, %(calls)s AS api_call_count,
               %(cost)s AS estimated_cost_usd,
               (SELECT MAX(m.timestamp) FROM messages m WHERE m.session_id = s.id) AS last_active,
               (SELECT substr(m.content, 1, 200) FROM messages m
                 WHERE m.session_id = s.id AND m.role = 'user'
                 ORDER BY m.id LIMIT 1) AS preview
          FROM sessions s %(join)s
          %(where)s
         ORDER BY COALESCE((SELECT MAX(m.timestamp) FROM messages m WHERE m.session_id = s.id),
                           %(started)s) DESC
         LIMIT %(limit)d
    """ % {
        "source": col("source", sc), "title": col("title", sc),
        "started": col("started_at", sc), "ended": col("ended_at", sc),
        "reason": col("end_reason", sc), "mc": col("message_count", sc),
        "model": col("model", sc), "parent": col("parent_session_id", sc),
        "archived": col("archived", sc), "pinned": col("pinned", sc),
        "cwd": col("cwd", sc), "pend": pend, "join": join, "where": where,
        "psrc": psrc, "mcfg": col("model_config", sc), "csrc": col("created_source", sc),
        "tin": col("input_tokens", sc), "tout": col("output_tokens", sc),
        "tcr": col("cache_read_tokens", sc), "tcw": col("cache_write_tokens", sc),
        "trs": col("reasoning_tokens", sc), "calls": col("api_call_count", sc),
        "cost": col("estimated_cost_usd", sc),
        "limit": int(limit),
    }
    rows = [dict(r) for r in con.execute(sql, params)]
    now = time.time()
    for r in rows:
        mc = r.pop("model_config", None)
        try:
            mc = json.loads(mc) if isinstance(mc, str) and mc.strip().startswith("{") else {}
        except Exception:
            mc = {}
        r["_mc"] = mc if isinstance(mc, dict) else {}
        try:
            last = float(r.get("last_active") or r.get("started_at") or 0)
        except (TypeError, ValueError):
            last = 0
        r["live"] = bool(not r.get("ended_at") and last and now - last < LIVE_SECONDS)
        r["channel"] = channel(r)
    return rows


def channel(row):
    src = (row.get("source") or "").lower()
    if src in GATEWAY_SOURCES:
        return src
    if src in HIDDEN_SOURCES:
        return "auto"
    return "direct"


def is_delegate(row):
    mc = row.get("_mc") or {}
    if mc.get("_reset_from") or mc.get("_branched_from") or mc.get("_chat_adopted"):
        return False
    return bool(mc.get("_delegate_from")) or (row.get("created_source") or "").lower() == "subagent"


def visible(row):
    src = (row.get("source") or "").lower()
    if src in HIDDEN_SOURCES:
        return False
    if row.get("archived"):
        return False
    if compressed(row.get("end_reason")):
        return False  # lebt in der Folge-Session weiter
    if is_delegate(row):
        return False  # Subagent / Delegation
    if row.get("parent_id"):
        mc = row.get("_mc") or {}
        # Wie Hermes selbst: Folge-Sessions nach Komprimierung, /new, /reset,
        # Leerlauf-/Tages-Reset oder /branch bleiben sichtbar – nur Kinder einer
        # noch laufenden Session ohne solchen Marker gelten als Subagent.
        reset_child = bool(mc.get("_reset_from") or mc.get("_branched_from")
                           or row.get("parent_end_reason"))
        gateway_child = src in GATEWAY_SOURCES and src == (row.get("parent_source") or "").lower()
        if not (reset_child or gateway_child):
            return False
    if not row.get("last_active") and not row.get("message_count"):
        return False  # leere Session
    return True


def act_list(con, limit, show_all):
    rows = session_rows(con, limit=max(limit * 5, 200))
    out = [r for r in rows if show_all or visible(r)]
    for r in rows:
        r.pop("_mc", None)
    return {"sessions": out[:limit], "total": len(out)}


def lineage(con, sid):
    sc = cols(con, "sessions")
    chain = [sid]
    if "parent_session_id" not in sc:
        return chain
    cur = sid
    for _ in range(50):
        row = con.execute("SELECT parent_session_id FROM sessions WHERE id = ?", (cur,)).fetchone()
        if not row or not row[0]:
            break
        parent = con.execute("SELECT id, %s FROM sessions WHERE id = ?" % (
            "end_reason" if "end_reason" in sc else "NULL"), (row[0],)).fetchone()
        if not parent or not compressed(parent[1]):
            break
        chain.insert(0, parent[0])
        cur = parent[0]
    return chain


def act_messages(con, sid, limit):
    mc = cols(con, "messages")
    chain = lineage(con, sid)
    fields = ["id", "session_id", "role", "content"]
    for f in ("tool_name", "tool_calls", "tool_call_id", "timestamp", "reasoning", "finish_reason"):
        fields.append(f if f in mc else "NULL AS %s" % f)
    marks = ",".join("?" * len(chain))
    rows = con.execute(
        "SELECT %s FROM messages WHERE session_id IN (%s) ORDER BY id DESC LIMIT %d"
        % (", ".join(fields), marks, int(limit) + 1), chain).fetchall()
    truncated = len(rows) > limit
    rows = [dict(r) for r in rows[:limit]][::-1]
    order = dict((s, i) for i, s in enumerate(chain))
    rows.sort(key=lambda r: (order.get(r["session_id"], 0), r["id"]))
    out = []
    for r in rows:
        role = r.get("role") or ""
        if role == "system":
            continue
        content = r.get("content")
        if isinstance(content, bytes):
            content = content.decode("utf-8", "replace")
        content = content or ""
        steer = ""
        if role in ("tool", "user"):
            content, steer = split_steer(content, role)
            if role == "user" and steer:
                role = "steer"      # keine neue Frage, gehört zur laufenden Antwort
        if role == "tool" and len(content) > 4000:
            content = content[:4000] + "\n…(gekürzt)"
        calls = []
        raw = r.get("tool_calls")
        if raw:
            try:
                data = json.loads(raw)
                for c in data if isinstance(data, list) else []:
                    fn = c.get("function") if isinstance(c, dict) else None
                    if isinstance(fn, dict):
                        args = fn.get("arguments") or ""
                        if not isinstance(args, str):
                            args = json.dumps(args, ensure_ascii=False)
                        calls.append({"name": fn.get("name") or "?", "args": args[:2000],
                                      "id": c.get("id") or c.get("call_id")})
                    elif isinstance(c, dict):
                        calls.append({"name": c.get("name") or "?",
                                      "args": json.dumps(c.get("arguments") or c.get("input") or "",
                                                         ensure_ascii=False)[:2000],
                                      "id": c.get("id") or c.get("call_id")})
            except Exception:
                calls.append({"name": "?", "args": str(raw)[:2000]})
        reasoning = r.get("reasoning") or ""
        out.append({
            "id": r["id"], "session_id": r["session_id"], "role": role,
            "content": content, "tool_name": r.get("tool_name"), "tool_call_id": r.get("tool_call_id"),
            "tool_calls": calls, "timestamp": r.get("timestamp"),
            "reasoning": reasoning[:6000] if isinstance(reasoning, str) else "",
            "steer": steer,
        })
    meta = session_rows(con, where="WHERE s.id = ?", params=(sid,), limit=1)
    for r in meta:
        r.pop("_mc", None)
    return {"session": meta[0] if meta else None, "messages": out,
            "truncated": truncated, "lineage": chain}


def split_steer(content, role):
    """Trennt einen Hinweis ab, den der Nutzer in die laufende Antwort gegeben hat.

    Hermes hängt ihn an ein Tool-Ergebnis (bis 0.19) oder legt ihn als eigene
    Nutzernachricht mit derselben Markierung ab (neuere Versionen).
    """
    start = content.rfind("[OUT-OF-BAND USER MESSAGE")
    end = content.rfind("[/OUT-OF-BAND USER MESSAGE]")
    if start >= 0 and end > start and (role == "tool" or not content[:start].strip()):
        body = content[start:end]
        return content[:start].rstrip(), body[body.find("]") + 1:].strip()
    if role == "tool":
        pos = content.rfind("\n\nUser guidance: ")       # Hermes 0.16
        if pos >= 0:
            return content[:pos], content[pos + 17:].strip()
    return content, ""


def act_search(con, query, limit):
    """Sucht in allen Nachrichten; je Session der neueste Treffer mit Textausschnitt."""
    words = [w for w in query.split() if w][:8]
    if not words:
        return {"hits": []}
    rows, need = None, "m.role IN ('user', 'assistant') AND m.content IS NOT NULL"
    order = " ORDER BY m.id DESC LIMIT 600"
    try:
        # Volltextindex von Hermes: schnell, und Groß-/Kleinschreibung samt Umlauten egal
        match = " ".join('"%s"*' % w.replace('"', '""') for w in words)
        rows = con.execute("SELECT m.id, m.session_id, m.role, m.content, m.timestamp FROM messages m WHERE m.id IN "
                           "(SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?) AND " + need + order,
                           ("{content} : (" + match + ")",)).fetchall()
    except sqlite3.Error:
        rows = None
    if not rows:
        # Kein Index oder Treffer nur mitten im Wort. LIKE kennt bei Umlauten keine Kleinschreibung.
        con.create_function("hp_low", 1, lambda v: v.lower() if isinstance(v, str) else v)
        tests, args = [], []
        for w in words:
            tests.append(("m.content" if w.isascii() else "hp_low(m.content)") + " LIKE ? ESCAPE '\\'")
            args.append("%" + w.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        rows = con.execute("SELECT m.id, m.session_id, m.role, m.content, m.timestamp FROM messages m WHERE "
                           + need + " AND " + " AND ".join(tests) + order, args).fetchall()
    hits, count = {}, {}
    for r in rows:
        sid = r["session_id"]
        count[sid] = count.get(sid, 0) + 1
        if sid in hits or len(hits) >= limit * 3:
            continue
        text = r["content"]
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        text = " ".join(text.split())
        pos = max(0, min([p for p in (text.lower().find(w.lower()) for w in words) if p >= 0] or [0]) - 50)
        hits[sid] = {"message_id": r["id"], "role": r["role"], "timestamp": r["timestamp"],
                     "snippet": ("…" if pos else "") + text[pos:pos + 180] + ("…" if len(text) > pos + 180 else "")}
    if not hits:
        return {"hits": []}
    marks = ",".join("?" * len(hits))
    out = []
    for s in session_rows(con, where="WHERE s.id IN (%s)" % marks, params=tuple(hits), limit=len(hits)):
        sid = s["id"]
        if compressed(s.get("end_reason")):      # Verlauf lebt in der Folge-Session weiter
            s = follow_up(con, s) or s
        if any(o["id"] == s["id"] for o in out):
            continue
        s.pop("_mc", None)
        out.append(dict(s, hit=dict(hits[sid], count=count[sid])))
    out.sort(key=lambda s: s["hit"]["timestamp"] or 0, reverse=True)
    return {"hits": out[:limit]}


def follow_up(con, row):
    """Jüngste Session, in der ein komprimierter Verlauf weitergeht."""
    if "parent_session_id" not in cols(con, "sessions"):
        return None
    for _ in range(50):
        kids = session_rows(con, where="WHERE s.parent_session_id = ?", params=(row["id"],), limit=20)
        kids = [k for k in kids if not is_delegate(k)]
        if not kids:
            return row
        row = kids[0]
        if not compressed(row.get("end_reason")):
            return row
    return row


def act_find(con, prompt_head, max_age):
    rows = session_rows(con, limit=15)
    for r in rows:
        if max_age and (r.get("started_at") or 0) < time.time() - max_age:
            continue    # alte Session mit zufällig gleicher erster Nachricht
        if (r.get("preview") or "").strip()[:60] == prompt_head.strip()[:60]:
            return {"id": r["id"]}
    return {"id": None}


def main():
    action, db = sys.argv[1], sys.argv[2]
    if not os.path.exists(db):
        print(json.dumps({"error": "state.db nicht gefunden: %s" % db, "code": "nodb"}))
        return
    con = connect(db)
    if action == "list":
        res = act_list(con, int(sys.argv[3]), sys.argv[4] == "1")
    elif action == "messages":
        res = act_messages(con, sys.argv[3], int(sys.argv[4]))
    elif action == "search":
        res = act_search(con, sys.argv[3], int(sys.argv[4]))
    elif action == "find":
        res = act_find(con, sys.argv[3], int(sys.argv[4]))
    else:
        res = {"error": "unbekannte Aktion"}
    print(json.dumps(res, ensure_ascii=False, default=str))


try:
    main()
except Exception as ex:
    print(json.dumps({"error": "%s: %s" % (type(ex).__name__, ex)}))
'''

_SESSION_ID_RE = re.compile(r"\b(\d{8}_\d{6}_[0-9a-f]{4,})\b")
_PYTHON_CACHE: Dict[str, str] = {}


def _db_path() -> str:
    return get_config().hermes_path("state.db")


def _python_candidates(hermes_python_first: bool = False) -> List[str]:
    if hermes_python_first:
        return hermes_live._hermes_pythons() + ["python"]
    home = get_config().hermes_home.rstrip("/")
    return [
        "python3",
        f"{home}/hermes-agent/venv/bin/python",
        f"{home}/hermes-agent/.venv/bin/python",
        "python",
    ]


def run_host_script(script: str, *args: str, timeout: int = 30,
                    hermes_python_first: bool = False, what: str = "Hermes-Daten") -> Dict[str, Any]:
    """Führt ein kleines Python-Skript auf dem Agent-Host aus und liefert sein JSON.

    Das Skript muss als letzte Zeile genau ein JSON-Objekt ausgeben. Mit
    ``hermes_python_first`` wird zuerst das Python aus Hermes' eigener Umgebung
    probiert (nötig, wenn das Skript Hermes-Module importiert). Meldet das Skript
    ``"code": "noimport"``, war es das falsche Python und das nächste ist dran.
    """
    client = get_client()
    key = f"{client.mode}:{get_config().agent_host}:{int(hermes_python_first)}"
    last_err = ""
    noimport: Optional[Dict[str, Any]] = None
    tried = set()

    def attempts():
        # Das gemerkte Python kann nach einem Hermes-Update fehlen, dann neu suchen
        if key in _PYTHON_CACHE:
            yield _PYTHON_CACHE[key]
        yield from _python_candidates(hermes_python_first)

    for py in attempts():
        if py in tried:
            continue
        tried.add(py)
        res = client.run([py, "-c", script, *args], timeout=timeout)
        out = (res.stdout or "").strip()
        last = out.splitlines()[-1] if out else ""
        if last.startswith("{"):
            try:
                data = json.loads(last)
            except ValueError as ex:
                return {"error": f"Ungültige Antwort vom Agent-Host: {ex}"}
            if data.get("code") == "noimport":
                noimport = noimport or data     # der erste Kandidat ist der wahrscheinlichste
                continue
            _PYTHON_CACHE[key] = py
            return data
        if res.returncode == -1 and "Timeout nach" in (res.stderr or ""):
            return {"error": f"Zeitüberschreitung nach {timeout} s beim Zugriff auf {what}.", "code": "timeout"}
        last_err = (res.stderr or res.stdout or "").strip()[-300:]
    _PYTHON_CACHE.pop(key, None)
    if noimport:
        return noimport
    return {"error": f"Konnte {what} nicht lesen (kein passendes Python 3 auf dem "
                     f"Agent-Host gefunden?) {last_err}".strip(), "code": "nopython"}


def _run_reader(*args: str, timeout: int = 30) -> Dict[str, Any]:
    """Führt das Leseskript für ``state.db`` auf dem Agent-Host aus."""
    return run_host_script(_READER_SCRIPT, *args, timeout=timeout, what="Hermes-Sessions")


def list_sessions(limit: int = 100, show_all: bool = False) -> Dict[str, Any]:
    data = _run_reader("list", _db_path(), str(int(limit)), "1" if show_all else "0")
    pins = _portal_pins()
    for s in data.get("sessions") or []:
        s["pinned"] = bool(s.get("pinned")) or s.get("id") in pins
    return data


def search_messages(query: str, limit: int = 40) -> Dict[str, Any]:
    """Volltextsuche über alle Sessions."""
    return _run_reader("search", _db_path(), query[:200], str(int(limit)))


def _portal_pins() -> set:
    with _SETTINGS_LOCK:
        return {sid for sid, v in _load_settings().items() if isinstance(v, dict) and v.get("pinned")}


def pin_session(session_id: str, pinned: bool) -> Dict[str, Any]:
    """Heftet eine Session an. Neuere Hermes-Versionen merken sich das selbst (dann auch in
    der Desktop-App sichtbar), für ältere merkt es sich das Portal."""
    res = get_client().hermes(["sessions", "pin" if pinned else "unpin", session_id], timeout=30)
    known = "invalid choice" not in (res.stderr or "").lower()
    if not res.ok and known:
        return {"ok": False, "error": (res.stderr or res.stdout or "Anheften fehlgeschlagen").strip()[-400:]}
    update_session_settings(session_id, {"pinned": True if pinned and not known else None})
    return {"ok": True}


def get_messages(session_id: str, limit: int = 400) -> Dict[str, Any]:
    return _run_reader("messages", _db_path(), session_id, str(int(limit)))


def find_session_for_prompt(prompt: str, started: float) -> Optional[str]:
    """Sucht die Session, die seit ``started`` mit dieser Nachricht begonnen hat."""
    age = time.time() - started + 10
    res = _run_reader("find", _db_path(), prompt[:200], str(int(age)), timeout=20)
    return res.get("id") if isinstance(res, dict) else None


def valid_session_id(session_id: str) -> bool:
    return bool(session_id) and bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:\-]{2,127}", session_id))


def rename_session(session_id: str, title: str) -> Dict[str, Any]:
    res = get_client().hermes(["sessions", "rename", session_id, title], timeout=30)
    if res.ok:
        return {"ok": True}
    return {"ok": False, "error": (res.stderr or res.stdout or "Umbenennen fehlgeschlagen").strip()[:400]}


def delete_session(session_id: str) -> Dict[str, Any]:
    res = get_client().hermes(["sessions", "delete", session_id, "--yes"], timeout=30)
    if res.ok:
        return {"ok": True}
    return {"ok": False, "error": (res.stderr or res.stdout or "Löschen fehlgeschlagen").strip()[:400]}


# ---------------------------------------------------------------------------
# Hintergrund-Jobs (eine Nachricht = ein Hermes-Prozess)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Modell-Auswahl (/model) und Session-Einstellungen
# ---------------------------------------------------------------------------
#
# Hermes kennt im One-Shot-Modus (``chat -Q -q``) keine Slash-Befehle – der
# Text würde wörtlich ans Modell gehen. Das Portal setzt die wichtigsten
# Befehle deshalb selbst um:
#
# * Modellliste und Auflösung („glm“ → ``z-ai/glm-5.2`` bei OpenRouter) über
#   Hermes' eigene Funktionen (``hermes_cli.model_switch``) – exakt dieselbe
#   Liste wie der /model-Picker in Telegram.
# * ``/model <name>`` gilt wie in Telegram nur für die aktuelle Session: das
#   Portal merkt es sich und übergibt bei jeder Nachricht ``-m``/``--provider``.
# * ``/model <name> --global`` schreibt ``model.default``/``model.provider``
#   per ``hermes config set`` in die config.yaml.

_MODEL_SCRIPT = r"""
import inspect, json, os, sys
home = sys.argv[2]
os.environ.setdefault("HERMES_HOME", home)
for p in (os.path.join(home, "hermes-agent"),):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
# Hermes' .env (API-Keys) laden, damit erkannt wird, welche Provider nutzbar sind
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(home, ".env"), override=False)
except Exception:
    pass


def out(obj):
    sys.stdout.write("\n" + json.dumps(obj, ensure_ascii=False, default=str) + "\n")


def load_cfg():
    path = os.path.join(home, "config.yaml")
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    except Exception:
        cfg = {}
    m = cfg.get("model") or {}
    if isinstance(m, str):
        m = {"default": m}
    return cfg, m


def call(fn, **kw):
    # Nur die Argumente übergeben, die die installierte Hermes-Version kennt
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return fn(**kw)
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return fn(**kw)
    return fn(**dict((k, v) for k, v in kw.items() if k in params))


def custom(cfg):
    try:
        from hermes_cli.config import get_compatible_custom_providers
        return get_compatible_custom_providers(cfg)
    except Exception:
        return cfg.get("custom_providers")


def norm(p):
    return {"slug": p.get("slug") or p.get("id"), "name": p.get("name") or p.get("label") or p.get("slug") or p.get("id"),
            "models": [str(x[0] if isinstance(x, (list, tuple)) else x) for x in (p.get("models") or [])][:80],
            "total_models": p.get("total_models") or len(p.get("models") or []),
            "is_current": bool(p.get("is_current"))}


def from_config(cfg, m):
    # Letzte Stufe: nur was in config.yaml steht (aktuelles Modell, eigene Endpunkte)
    res = []
    cur = m.get("default") or ""
    if cur:
        res.append({"slug": m.get("provider") or "auto", "name": (m.get("provider") or "Aktuell") + " (config.yaml)",
                    "models": [cur], "total_models": 1, "is_current": True})
    for c in (cfg.get("custom_providers") or []):
        if not isinstance(c, dict):
            continue
        name = c.get("name") or c.get("base_url") or "custom"
        models = c.get("models") or ([c.get("model")] if c.get("model") else [])
        if isinstance(models, dict):
            models = list(models.keys())
        res.append({"slug": "custom:" + str(name).strip().lower().replace(" ", "-"), "name": str(name),
                    "models": [str(x) for x in models if x], "total_models": len(models), "is_current": False})
    provs = cfg.get("providers")
    if isinstance(provs, dict):
        for slug, pc in provs.items():
            models = (pc or {}).get("models") if isinstance(pc, dict) else None
            if isinstance(models, dict):
                models = list(models.keys())
            if models:
                res.append({"slug": str(slug), "name": str(slug), "models": [str(x) for x in models],
                            "total_models": len(models), "is_current": False})
    return res


# Bekannte API-Key-Variablen je Provider (Rückfall, falls hermes_cli.auth fehlt)
KEY_ENV = {"openrouter": ["OPENROUTER_API_KEY"], "anthropic": ["ANTHROPIC_API_KEY"],
           "deepseek": ["DEEPSEEK_API_KEY"], "xai": ["XAI_API_KEY"], "gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
           "zai": ["GLM_API_KEY", "ZAI_API_KEY", "Z_AI_API_KEY"], "kimi-coding": ["KIMI_API_KEY"],
           "minimax": ["MINIMAX_API_KEY"], "nous": ["NOUS_API_KEY"], "huggingface": ["HF_TOKEN"],
           "ai-gateway": ["AI_GATEWAY_API_KEY"], "groq": ["GROQ_API_KEY"], "mistral": ["MISTRAL_API_KEY"]}
LLM_SECTIONS = ("model", "fallback_model", "fallback_providers", "delegation", "auxiliary",
                "smart_model_routing", "model_aliases", "compression", "moa", "routing", "subagents")
SKIP_PROVIDERS = ("", "auto", "custom", "local", "main", "none", "default")
LABELS = {"openrouter": "OpenRouter", "anthropic": "Anthropic", "deepseek": "DeepSeek", "xai": "xAI",
          "gemini": "Google Gemini", "zai": "Z.AI / GLM", "nous": "Nous Portal", "lmstudio": "LM Studio"}


def read_env_file():
    vals = {}
    try:
        with open(os.path.join(home, ".env"), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.replace("export ", "").strip()
                v = v.strip().strip('"').strip("'")
                if v:
                    vals[k] = v
    except Exception:
        pass
    return vals


def config_refs(cfg):
    # Alle Stellen in config.yaml, die einen Provider nennen (Fallback, Delegation,
    # Hilfsaufgaben, providers:-Block …) – mit den dort genannten Modellen.
    refs = {}

    def add(prov, model=None):
        prov = str(prov or "").strip().lower()
        if prov in SKIP_PROVIDERS or prov.startswith("custom:") or len(prov) > 60:
            return
        lst = refs.setdefault(prov, [])
        if model and isinstance(model, str) and model.strip() and model.strip() not in lst:
            lst.append(model.strip())

    def walk(node, depth=0):
        if depth > 8:
            return
        if isinstance(node, dict):
            prov = node.get("provider")
            if isinstance(prov, str):
                add(prov, node.get("model") or node.get("default"))
            for v in node.values():
                walk(v, depth + 1)
        elif isinstance(node, list):
            for v in node:
                walk(v, depth + 1)
    # Nur Abschnitte, die Sprachmodelle betreffen (nicht TTS/STT/Bilder …)
    for key in LLM_SECTIONS:
        if key in cfg:
            walk({key: cfg[key]} if key != "model" else cfg[key])
    provs = cfg.get("providers")
    if isinstance(provs, dict):
        for slug, pc in provs.items():
            if isinstance(pc, dict) and pc.get("enabled") is False:
                continue
            add(slug)
    return refs


def keyed_providers(cfg):
    # Provider mit API-Key in .env/Umgebung oder Eintrag in auth.json
    env = read_env_file()
    have = lambda k: bool(env.get(k) or os.environ.get(k))
    found = set()
    table = dict(KEY_ENV)
    try:
        from hermes_cli.auth import PROVIDER_REGISTRY
        for pid in list(dict.keys(PROVIDER_REGISTRY)):
            pc = PROVIDER_REGISTRY.get(pid)
            evs = list(getattr(pc, "api_key_env_vars", None) or [])
            if evs and getattr(pc, "auth_type", "api_key") == "api_key":
                table[str(pid)] = evs
    except Exception:
        pass
    for pid, evs in table.items():
        if any(have(k) for k in evs):
            found.add(pid)
    try:
        with open(os.path.join(home, "auth.json"), encoding="utf-8") as f:
            auth = json.load(f) or {}
        for sect in ("providers", "credential_pool"):
            val = auth.get(sect)
            if isinstance(val, dict):
                for pid, entry in val.items():
                    if entry:
                        found.add(str(pid).strip().lower())
    except Exception:
        pass
    return found


def models_for(pid):
    try:
        import hermes_cli.models as hm
    except Exception:
        hm = None
    if hm is not None:
        for fname in ("provider_model_ids", "curated_models_for_provider"):
            fn = getattr(hm, fname, None)
            if fn is None:
                continue
            try:
                res = fn(pid)
                res = [str(x[0] if isinstance(x, (list, tuple)) else x) for x in (res or [])]
                if res:
                    return res
            except Exception:
                pass
        if pid == "openrouter" and getattr(hm, "OPENROUTER_MODELS", None):
            return [str(x[0] if isinstance(x, (list, tuple)) else x) for x in hm.OPENROUTER_MODELS]
        pm = getattr(hm, "_PROVIDER_MODELS", None)
        try:
            if pm and pm.get(pid):
                return [str(x) for x in pm.get(pid)]
        except Exception:
            pass
    if pid == "openrouter":
        # Letzter Versuch: öffentliche Modellliste von OpenRouter
        try:
            import urllib.request
            with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=8) as r:
                data = json.loads(r.read().decode("utf-8")).get("data") or []
            return [str(d.get("id")) for d in data if d.get("id")]
        except Exception:
            pass
    return []


def add_configured(provs, cfg, m, notes):
    # Provider ergänzen, die in Hermes eingerichtet sind, aber in der Picker-Liste
    # fehlen (z. B. OpenRouter als Fallback oder mit Key, aber leerem Katalog).
    known = set(str(p.get("slug") or "").lower() for p in provs)
    refs = config_refs(cfg)
    wanted = list(refs.keys())
    for pid in sorted(keyed_providers(cfg)):
        if pid not in wanted:
            wanted.append(pid)
    for p in provs:
        # Platzhalter aus config.yaml (nur das aktuelle Modell) um die bekannten
        # Modelle des Providers ergänzen, z. B. „openrouter (config.yaml)“.
        pid = str(p.get("slug") or "").lower()
        if len(p.get("models") or []) <= 1 and pid not in SKIP_PROVIDERS and not pid.startswith("custom"):
            more = models_for(pid)
            if more:
                p["models"] = list(dict.fromkeys(list(p.get("models") or []) + more))[:80]
                p["total_models"] = max(len(p["models"]), len(more))
                p["name"] = LABELS.get(pid, p.get("name") or pid)
    for pid in wanted:
        if pid in known or pid in SKIP_PROVIDERS:
            continue
        models = list(dict.fromkeys(refs.get(pid, []) + models_for(pid)))
        # Auch ohne bekannte Modelle aufnehmen: dann steht der Provider zumindest
        # in der Auswahl für eigene Modellnamen.
        provs.append({"slug": pid, "name": LABELS.get(pid, pid), "models": models[:80],
                      "total_models": len(models), "is_current": pid == (m.get("provider") or ""),
                      "added": True})
        known.add(pid)
        notes.append("%s aus der Hermes-Konfiguration ergänzt" % LABELS.get(pid, pid))
    # Modelle aus der config auch bei bereits gelisteten Providern sichtbar machen
    for p in provs:
        for mod in refs.get(str(p.get("slug") or "").lower(), []):
            if mod not in p["models"]:
                p["models"].append(mod)
    return provs


def act_list(refresh):
    cfg, m = load_cfg()
    notes = []
    kw = dict(current_provider=m.get("provider", "") or "", current_base_url=m.get("base_url", "") or "",
              current_model=m.get("default", "") or "", user_providers=cfg.get("providers"),
              custom_providers=custom(cfg), max_models=80)
    excl = (cfg.get("model_catalog") or {}).get("excluded_providers")
    if isinstance(excl, list):
        kw["excluded_providers"] = excl
    if refresh:
        try:
            from hermes_cli.models import clear_provider_models_cache
            clear_provider_models_cache()
        except Exception:
            pass
    provs, source = None, ""
    try:
        import hermes_cli.model_switch as ms
    except Exception as ex:
        ms = None
        notes.append("hermes_cli.model_switch: %s" % ex)
    # Stufe 1/2: Picker-Liste (Hermes >= 0.13) bzw. authentifizierte Provider
    for fname in ("list_picker_providers", "list_authenticated_providers"):
        fn = getattr(ms, fname, None) if ms else None
        if fn is None:
            continue
        try:
            provs = [norm(p) for p in call(fn, **kw) or []]
            source = fname
            break
        except Exception as ex:
            notes.append("%s: %s" % (fname, ex))
    # Stufe 3: ältere Hermes-Versionen – Providerliste + kuratierte Modelle
    if provs is None:
        try:
            import hermes_cli.models as hm
            lister = getattr(hm, "list_available_providers", None)
            ids = getattr(hm, "provider_model_ids", None) or getattr(hm, "curated_models_for_provider", None)
            if lister and ids:
                provs = []
                for p in lister() or []:
                    pid = p.get("id") or p.get("slug")
                    if not pid or (p.get("authenticated") is False and pid != (m.get("provider") or "")):
                        continue
                    try:
                        models = call(ids, provider=pid) if "provider" in str(inspect.signature(ids)) else ids(pid)
                    except Exception:
                        models = []
                    provs.append(norm({"slug": pid, "name": p.get("label") or pid, "models": models or [],
                                       "is_current": pid == m.get("provider")}))
                provs = [p for p in provs if p["models"] or p["slug"] == "custom"]
                source = "list_available_providers"
        except Exception as ex:
            notes.append("hermes_cli.models: %s" % ex)
    # Eigene Endpunkte aus config.yaml ergänzen bzw. als letzte Stufe nutzen
    extra = from_config(cfg, m)
    if not provs:
        provs, source = extra, "config.yaml"
    else:
        known = set(p["slug"] for p in provs)
        provs += [p for p in extra[1:] if p["slug"] not in known and p["models"]]
        cur = m.get("default") or ""
        if cur and not any(cur in p["models"] for p in provs) and extra:
            same = [p for p in provs if p["slug"] == (m.get("provider") or "")]
            if same:
                same[0]["models"].insert(0, cur)   # aktuelles Modell oben einreihen
            else:
                provs.insert(0, extra[0])
    try:
        provs = add_configured(provs, cfg, m, notes)
    except Exception as ex:
        notes.append("Konfigurierte Provider: %s" % ex)
    out({"providers": provs, "source": source, "notes": notes[:5],
         "current": {"model": m.get("default", ""), "provider": m.get("provider", "")}})


def act_resolve(model, provider, cur_model, cur_provider):
    cfg, m = load_cfg()
    unchecked = {"ok": True, "model": model, "provider": provider, "unchecked": True}
    try:
        from hermes_cli.model_switch import switch_model
    except Exception:
        out(unchecked)
        return
    try:
        params = inspect.signature(switch_model).parameters
    except (TypeError, ValueError):
        params = {}
    raw = model
    if provider and "explicit_provider" not in params and not model.startswith(provider + ":"):
        raw = "%s:%s" % (provider, model)   # ältere Versionen: provider:model-Syntax
    try:
        r = call(switch_model, raw_input=raw, current_provider=cur_provider or m.get("provider", "") or "",
                 current_model=cur_model or m.get("default", "") or "",
                 current_base_url=m.get("base_url", "") or "", explicit_provider=provider or "",
                 user_providers=cfg.get("providers"), custom_providers=custom(cfg))
    except Exception as ex:
        unchecked["warning"] = "Konnte nicht vorab geprüft werden: %s" % ex
        out(unchecked)
        return
    if not getattr(r, "success", False):
        out({"ok": False, "error": getattr(r, "error_message", "") or "Modell nicht gefunden"})
        return
    out({"ok": True, "model": getattr(r, "new_model", "") or model,
         "provider": getattr(r, "target_provider", "") or provider,
         "base_url": getattr(r, "base_url", "") or "", "api_mode": getattr(r, "api_mode", "") or "",
         "label": getattr(r, "provider_label", "") or "", "warning": getattr(r, "warning_message", "") or ""})


try:
    a = sys.argv[1]
    if a == "list":
        act_list(len(sys.argv) > 3 and sys.argv[3] == "1")
    elif a == "resolve":
        act_resolve(*sys.argv[3:7])
    else:
        out({"error": "unbekannte Aktion"})
except Exception as ex:
    out({"error": "%s: %s" % (type(ex).__name__, ex)})
"""

_MODEL_LIST_CACHE: Dict[str, Any] = {"at": 0.0, "data": None}
_SETTINGS_FILE = DATA_DIR / "chat_session_settings.json"
_SETTINGS_LOCK = threading.Lock()
REASONING_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")


def current_model() -> Dict[str, str]:
    """Liest das Standardmodell aus ``config.yaml`` des Agent-Hosts."""
    import yaml
    raw = get_client().read_text(get_config().hermes_path("config.yaml"))
    try:
        cfg = yaml.safe_load(raw or "") or {}
    except yaml.YAMLError:
        cfg = {}
    m = cfg.get("model") if isinstance(cfg, dict) else None
    if isinstance(m, str):
        m = {"default": m}
    m = m if isinstance(m, dict) else {}
    agent = cfg.get("agent") if isinstance(cfg, dict) else None
    return {
        "model": str(m.get("default") or ""),
        "provider": str(m.get("provider") or ""),
        "reasoning": _reasoning_level((agent or {}).get("reasoning_effort")) if isinstance(agent, dict) else "",
    }


def _reasoning_level(raw: Any) -> str:
    """Wert aus config.yaml als Stufe (YAML-``false`` bedeutet bei Hermes „aus“)."""
    if raw is False:
        return "none"
    lvl = str(raw or "").strip().lower()
    if lvl in ("false", "disabled"):
        return "none"
    return lvl if lvl in REASONING_LEVELS else ""


_REASONING_SUPPORT: Dict[str, Any] = {"at": 0.0, "key": "", "value": None}


def reasoning_flag_supported() -> Optional[bool]:
    """Kennt die installierte Hermes-Version ``hermes chat --reasoning``?

    Die Option gibt es seit Hermes 2026.8.3. Ältere Versionen lesen die
    Denkstufe nur aus ``agent.reasoning_effort`` in config.yaml.
    ``None`` = nicht feststellbar (Agent nicht erreichbar).
    """
    cfg = get_config()
    client = get_client()
    key = f"{client.mode}:{cfg.agent_host}:{cfg.hermes_bin}"
    cache = _REASONING_SUPPORT
    if cache["key"] == key and cache["value"] is not None and time.time() - cache["at"] < 600:
        return cache["value"]
    res = client.hermes(["chat", "--help"], timeout=30)
    if not res.ok or not res.stdout:
        return None
    cache.update(at=time.time(), key=key, value="--reasoning" in res.stdout)
    return cache["value"]


def set_global_reasoning(level: str) -> Dict[str, Any]:
    """Schreibt die Denkstufe als Standard in config.yaml (leer = Hermes-Standard)."""
    client = get_client()
    if level:
        res = client.hermes(["config", "set", "agent.reasoning_effort", level], timeout=30)
    else:
        res = client.hermes(["config", "unset", "agent.reasoning_effort"], timeout=30)
        if not res.ok:  # ältere Versionen ohne „config unset“
            res = client.hermes(["config", "set", "agent.reasoning_effort", ""], timeout=30)
    if not res.ok:
        return {"ok": False, "error": (res.stderr or res.stdout or "config set fehlgeschlagen").strip()[:400]}
    return {"ok": True}


# ---- Sprachaufnahme → Text (v1.4.7) ---------------------------------
# Nutzt dieselbe Spracherkennung wie Hermes bei Telegram-Sprachnachrichten
# (``stt`` in config.yaml, ohne Einstellung meist lokales Whisper).
_TRANSCRIBE_SCRIPT = r"""
import json, os, sys
path, home, lang = sys.argv[1], sys.argv[2], sys.argv[3]
os.environ.setdefault("HERMES_HOME", home)
p = os.path.join(home, "hermes-agent")
if os.path.isdir(p) and p not in sys.path:
    sys.path.insert(0, p)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(home, ".env"), override=False)
except Exception:
    pass
# Kurze Sätze ordnet das lokale Whisper sonst leicht der falschen Sprache zu.
# Eine Sprache aus Hermes' Konfiguration hat Vorrang.
if lang:
    os.environ.setdefault("HERMES_LOCAL_STT_LANGUAGE", lang)


def out(obj):
    sys.stdout.write("\n" + json.dumps(obj, ensure_ascii=False, default=str) + "\n")


try:
    import importlib.util
    # Neuer Ort seit Hermes 1.0. Fehlt dort nur eine Abhängigkeit, soll genau das gemeldet werden.
    if importlib.util.find_spec("speech") and importlib.util.find_spec("speech.transcription"):
        from speech.transcription.transcriber import transcribe_audio
    else:
        from tools.transcription_tools import transcribe_audio
except Exception as ex:
    out({"error": "Die Spracherkennung von Hermes lässt sich nicht laden (%s, Python: %s)" % (ex, sys.executable),
         "code": "noimport"})
    sys.exit(0)
try:
    r = transcribe_audio(path) or {}
    if r.get("success"):
        out({"text": (r.get("transcript") or "").strip(), "provider": r.get("provider") or ""})
    else:
        out({"error": str(r.get("error") or "Spracherkennung fehlgeschlagen")[:600]})
except Exception as ex:
    out({"error": "%s: %s" % (type(ex).__name__, ex)})
finally:
    try:
        os.remove(path)
    except OSError:
        pass
"""


def transcribe(data: bytes, ext: str, lang: str = "") -> Dict[str, Any]:
    """Wandelt eine kurze Browser-Aufnahme auf dem Agent-Host in Text um."""
    cfg = get_config()
    client = get_client()
    path = f"/tmp/hermes-portal-voice-{uuid.uuid4().hex}.{ext}"
    if client.mode == "local":
        import tempfile
        path = os.path.join(tempfile.gettempdir(), os.path.basename(path))
    if not client.write_bytes(path, data):
        return {"error": "Die Aufnahme konnte nicht zum Agent-Host übertragen werden."}
    try:
        res = run_host_script(_TRANSCRIBE_SCRIPT, path, cfg.hermes_home, lang, timeout=170,
                              hermes_python_first=True, what="die Sprachaufnahme")
        if res.get("code") == "timeout":
            res["error"] = ("Hermes hat nach 170 Sekunden noch keinen Text geliefert. Beim ersten Mal lädt die lokale "
                            "Spracherkennung eventuell noch ihr Modell. Versuche es in ein paar Minuten noch einmal.")
        return res
    finally:
        client.remove(path)


def list_models(refresh: bool = False) -> Dict[str, Any]:
    now = time.time()
    if not refresh and _MODEL_LIST_CACHE["data"] and now - _MODEL_LIST_CACHE["at"] < 300:
        return _MODEL_LIST_CACHE["data"]
    res = run_host_script(_MODEL_SCRIPT, "list", get_config().hermes_home, "1" if refresh else "0",
                          timeout=60, hermes_python_first=True, what="die Modellliste")
    if not res.get("error"):
        _MODEL_LIST_CACHE.update(at=now, data=res)
    return res


def resolve_model(model: str, provider: str = "", base: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Löst Kurznamen/Aliase wie Hermes' /model auf (ohne etwas zu speichern)."""
    base = base or {}
    res = run_host_script(_MODEL_SCRIPT, "resolve", get_config().hermes_home, model, provider or "",
                          base.get("model", ""), base.get("provider", ""),
                          timeout=60, hermes_python_first=True, what="das Modell")
    if res.get("code") in ("noimport", "nopython"):
        # Hermes-Interna nicht erreichbar → Eingabe unverändert übernehmen,
        # Hermes prüft sie dann beim nächsten Aufruf selbst.
        return {"ok": True, "model": model, "provider": provider, "unchecked": True}
    return res


def set_global_model(resolved: Dict[str, Any]) -> Dict[str, Any]:
    """Schreibt das Modell als Standard in Hermes' config.yaml."""
    client = get_client()
    steps = [["config", "set", "model.default", resolved["model"]]]
    if resolved.get("provider"):
        steps.append(["config", "set", "model.provider", resolved["provider"]])
    if not resolved.get("unchecked"):
        if resolved.get("base_url"):
            steps.append(["config", "set", "model.base_url", resolved["base_url"]])
        else:
            steps.append(["config", "unset", "model.base_url"])
        if resolved.get("api_mode"):
            steps.append(["config", "set", "model.api_mode", resolved["api_mode"]])
        else:
            steps.append(["config", "unset", "model.api_mode"])
    for args in steps:
        res = client.hermes(args, timeout=30)
        if not res.ok and args[1] == "set":
            return {"ok": False, "error": (res.stderr or res.stdout or "config set fehlgeschlagen").strip()[:400]}
    _MODEL_LIST_CACHE.update(at=0.0, data=None)
    return {"ok": True}


def _load_settings() -> Dict[str, Dict[str, Any]]:
    try:
        data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def session_settings(session_id: Optional[str]) -> Dict[str, Any]:
    """Portal-seitige Einstellungen einer Session (Modell, Provider, Reasoning)."""
    if not session_id:
        return {}
    with _SETTINGS_LOCK:
        return dict(_load_settings().get(session_id) or {})


def update_session_settings(session_id: str, patch: Dict[str, Any]) -> Dict[str, Any]:
    with _SETTINGS_LOCK:
        data = _load_settings()
        cur = dict(data.get(session_id) or {})
        for k, v in patch.items():
            if v in (None, ""):
                cur.pop(k, None)
            else:
                cur[k] = v
        if cur:
            cur["updated"] = time.time()
            data[session_id] = cur
        else:
            data.pop(session_id, None)
        # Alte Einträge begrenzen, Angeheftetes bleibt
        if len(data) > 2000:
            loose = [k for k in data if not data[k].get("pinned")]
            for sid in sorted(loose, key=lambda k: data[k].get("updated", 0))[:len(data) - 2000]:
                data.pop(sid, None)
        tmp = _SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_SETTINGS_FILE)
        return cur


def clean_settings(raw: Any) -> Dict[str, str]:
    """Prüft die vom Browser gesendeten Einstellungen für eine neue Session."""
    out: Dict[str, str] = {}
    if not isinstance(raw, dict):
        return out
    for key in ("model", "provider"):
        val = str(raw.get(key) or "").strip()
        if val and len(val) <= 200 and not val.startswith("-"):
            out[key] = val
    lvl = str(raw.get("reasoning") or "").strip().lower()
    if lvl in REASONING_LEVELS:
        out["reasoning"] = lvl
    return out


class ChatJob:
    def __init__(self, message: str, session_id: Optional[str], cwd: Optional[str],
                 settings: Optional[Dict[str, str]] = None, title: str = ""):
        self.id = uuid.uuid4().hex[:12]
        self.settings = dict(settings or {})
        self.title = title
        self.notices: List[str] = []
        self.message = message
        self.session_id = session_id
        self.is_new = session_id is None
        self.cwd = cwd
        self.status = "running"          # running | done | error | stopped
        self.reply = ""
        self.error = ""
        self.started = time.time()
        self.finished: Optional[float] = None
        self.live = hermes_live.LiveLog()   # Abschnitte der laufenden Antwort (v1.4.9)
        self.live_pending = False           # Live-Verbindung im Aufbau, Session-ID kommt von dort
        self.transport = "cli"              # cli | stdio | ws
        self._turn: Optional[hermes_live.Turn] = None
        self._handle = None
        self._stop_requested = False
        self._stop_at = 0.0
        self._last_find = 0.0
        self._last_message: Optional[int] = 0 if self.is_new else None
        self.context: Optional[Dict[str, int]] = None   # {used, max} nach dieser Antwort (v1.5.4)
        self.steers: List[Dict[str, Any]] = []          # Hinweise in die laufende Antwort: {text, read, at}

    def remember_last_message(self) -> None:
        """Merkt sich im Hintergrund, wo der Verlauf vor dieser Nachricht endete."""
        if self._last_message is not None or not self.session_id:
            return

        def _load():
            data = get_messages(self.session_id, limit=20)
            if not data.get("error"):
                self._last_message = max([int(m["id"]) for m in data.get("messages") or []], default=0)
        threading.Thread(target=_load, daemon=True, name=f"chat-last-{self.id}").start()

    def stored_answer(self) -> Optional[Dict[str, Any]]:
        """Fertige Antwort auf diese Nachricht aus Hermes' Datenbank, falls sie dort steht."""
        if self._last_message is None or not self.session_id:
            return None
        msgs = get_messages(self.session_id, limit=20).get("messages") or []
        last = msgs[-1] if msgs else None
        if last and last["role"] == "assistant" and not last["tool_calls"] and last["content"].strip() \
                and int(last["id"]) > self._last_message:
            return last
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.id, "status": self.status, "session_id": self.session_id,
            "is_new": self.is_new, "reply": self.reply, "error": self.error,
            "message": self.message, "elapsed": round((self.finished or time.time()) - self.started, 1),
            "model": self.settings.get("model", ""),
            "notices": list(self.notices), "transport": self.transport,
            "waiting": bool(self._turn and self._turn.waiting()),
            "context": self.context, "steers": [dict(s) for s in self.steers],
        }

    def check_steers(self) -> None:
        """Welche Hinweise hat das Modell nicht mehr gesehen?

        Bis Hermes 0.19 liest das Modell einen Hinweis erst nach dem nächsten Tool. Läuft
        keines mehr, geht er verloren; der Browser sendet ihn dann als normale Nachricht.
        Neuere Versionen (ws) reihen ihn selbst ein. ``read`` setzt schon das nächste
        ``tool.complete``; hier zählt zusätzlich, was in der Datenbank steht (0.19 speichert
        den Hinweis dort nicht mit).
        """
        if self.transport == "ws":
            for s in self.steers:
                s["read"] = True
        if all(s["read"] for s in self.steers) or not self.session_id:
            return
        msgs = get_messages(self.session_id, limit=400).get("messages") or []
        seen = "\n".join(m.get("steer") or "" for m in msgs if int(m["id"]) > (self._last_message or 0))
        for s in self.steers:
            s["read"] = s["read"] or s["text"] in seen

    def to_dict_live(self, since: int = 0) -> Dict[str, Any]:
        """Wie :meth:`to_dict`, dazu die seit ``since`` geänderten Abschnitte."""
        # Erst der Status, dann der Verlauf: So fehlt beim fertigen Job nie etwas.
        return {**self.to_dict(), "live": self.live.since(since)}


_JOBS: Dict[str, ChatJob] = {}
_JOBS_LOCK = threading.Lock()

# ---------------------------------------------------------------------------
# Gemeinsames Job-Verzeichnis (v1.4.5)
#
# Läuft das Portal mit mehreren Prozessen (z. B. gunicorn --workers 2), landet
# die Statusabfrage oft in einem anderen Prozess als dem, der Hermes gestartet
# hat. Früher kam dann „Job nicht mehr bekannt“ und die Antwort ging verloren.
# Jeder Job legt deshalb einen kleinen Status-Schnappschuss in DATA_DIR ab,
# den alle Prozesse lesen können; Stopp-Wünsche laufen über eine Marker-Datei.
# ---------------------------------------------------------------------------
_JOB_DIR = DATA_DIR / "chat_jobs"
HEARTBEAT_EVERY = 10.0       # so oft meldet ein Job in seinem Schnappschuss „ich lebe“ (v1.5.3)
HEARTBEAT_LIMIT = 90.0       # ohne Lebenszeichen gilt der Job eines anderen Prozesses als beendet
STOP_LIMIT = 20.0            # spätestens dann ist der Chat nach „Stopp“ wieder frei
_JOB_ID_RE = re.compile(r"^[0-9a-f]{12}$")


def _job_file(job_id: str):
    return _JOB_DIR / (job_id + ".json")


def _pid_alive(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False


def _persist(job: "ChatJob") -> None:
    try:
        _JOB_DIR.mkdir(parents=True, exist_ok=True)
        data = job.to_dict()
        data.update(pid=os.getpid(), started=job.started, finished=job.finished,
                    live=job.live.since(0))
        tmp = _JOB_DIR / (job.id + ".tmp%d" % os.getpid())
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(_job_file(job.id)))
    except Exception:
        pass  # nur ein Komfort-Spiegel, darf den Chat nie stören


class _SharedJob:
    """Job eines anderen Portal-Prozesses (aus dem Schnappschuss gelesen)."""

    def __init__(self, data: Dict[str, Any], age: float = 0.0):
        self.data = data
        self.id = data.get("job_id", "")
        self.status = data.get("status", "error")
        self.session_id = data.get("session_id")
        self.message = data.get("message", "")
        self.started = float(data.get("started") or time.time())
        self._last_find = 0.0
        # Die PID allein reicht nicht: Im Container bekommt das Portal nach einem Neustart
        # oft dieselbe wieder. Eigene Jobs stehen in _JOBS und kommen nie hier an.
        pid = data.get("pid")
        if self.status == "running" and (pid == os.getpid() or age > HEARTBEAT_LIMIT or not _pid_alive(pid)):
            self.status = "error"
            self.data["error"] = ("⚠️ Das Portal wurde neu gestartet, während Hermes gearbeitet hat. "
                                  "Was Hermes fertiggestellt hat, steht im Verlauf.")

    def to_dict(self) -> Dict[str, Any]:
        d = {k: v for k, v in self.data.items() if k not in ("pid", "started", "finished")}
        d.update(status=self.status, session_id=self.session_id)
        if self.status == "running":
            d["elapsed"] = round(time.time() - self.started, 1)
        d.pop("live", None)
        return d

    def to_dict_live(self, since: int = 0) -> Dict[str, Any]:
        live = self.data.get("live") or {"rev": 0, "segments": []}
        return {**self.to_dict(), "live": {
            "rev": live["rev"], "segments": [s for s in live["segments"] if s.get("rev", 0) > since]}}


def _load_shared(job_id: str) -> Optional[_SharedJob]:
    if not _JOB_ID_RE.match(job_id or ""):
        return None
    try:
        f = _job_file(job_id)
        age = time.time() - f.stat().st_mtime
        return _SharedJob(json.loads(f.read_text(encoding="utf-8")), age)
    except (OSError, ValueError):
        return None


def _shared_running() -> List[_SharedJob]:
    out = []
    try:
        files = list(_JOB_DIR.glob("*.json"))
    except OSError:
        return out
    with _JOBS_LOCK:
        own = set(_JOBS.keys())
    for f in files:
        if f.stem in own:
            continue
        j = _load_shared(f.stem)
        if j and j.status == "running":
            out.append(j)
    return out


def _cleanup_jobs() -> None:
    with _JOBS_LOCK:
        done = sorted((j for j in _JOBS.values() if j.status != "running"),
                      key=lambda j: j.finished or 0)
        for j in done[:-50]:
            _JOBS.pop(j.id, None)
    # Alte Schnappschüsse (> 1 Tag) aufräumen
    try:
        cutoff = time.time() - 86400
        for f in _JOB_DIR.glob("*"):
            if f.stat().st_mtime < cutoff:
                f.unlink()
    except OSError:
        pass


def running_job_for(session_id: str):
    with _JOBS_LOCK:
        for j in _JOBS.values():
            if j.status == "running" and j.session_id == session_id:
                return j
    for j in _shared_running():
        if j.session_id == session_id:
            return j
    return None


def running_jobs() -> List[Dict[str, Any]]:
    with _JOBS_LOCK:
        res = [j.to_dict() for j in _JOBS.values() if j.status == "running"]
    return res + [j.to_dict() for j in _shared_running()]


def get_job(job_id: str):
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
    if job is None:
        job = _load_shared(job_id)
    if job and job.status == "running" and job.session_id is None and not getattr(job, "live_pending", False):
        # Neue Session: ID so früh wie möglich ermitteln, damit das Frontend
        # den Live-Verlauf und die Seitenleiste aktualisieren kann.
        now = time.time()
        if now - job.started > 3 and now - job._last_find > 5:
            job._last_find = now
            sid = find_session_for_prompt(job.message, job.started)
            if sid and job.session_id is None:
                job.session_id = sid
                if isinstance(job, ChatJob):
                    _persist(job)
    return job


def stop_job(job_id: str) -> bool:
    job = get_job(job_id)
    if not job or job.status != "running":
        return False
    if isinstance(job, _SharedJob):
        # Läuft in einem anderen Portal-Prozess → per Marker-Datei stoppen
        try:
            (_JOB_DIR / (job_id + ".stop")).write_text("1", encoding="utf-8")
            return True
        except OSError:
            return False
    if not job._stop_requested:
        job._stop_at = time.time()
    job._stop_requested = True
    handle = job._handle
    if handle is not None:
        def _stop():        # eigener Thread: über SSH kann das dauern
            try:
                handle.stop()
            except Exception:
                pass
        threading.Thread(target=_stop, daemon=True, name=f"chat-kill-{job.id}").start()
    return True


def answer_job(job_id: str, ask_id: str, answer: Dict[str, Any]) -> Optional[str]:
    """Antwort auf eine Rückfrage von Hermes. Liefert einen Fehlertext oder ``None``."""
    job = get_job(job_id)
    turn = getattr(job, "_turn", None)
    if job is None or job.status != "running" or turn is None:
        return "Diese Antwort läuft nicht mehr."
    return turn.answer(ask_id, answer)


def steer_job(job_id: str, text: str) -> Optional[str]:
    """Gibt der laufenden Antwort einen Hinweis mit. Liefert einen Fehlertext oder ``None``."""
    job = get_job(job_id)
    turn = getattr(job, "_turn", None)
    if job is None or job.status != "running" or turn is None:
        return "Diese Antwort läuft nicht mehr."
    return turn.steer(text)


def _build_argv(job: ChatJob, skip: frozenset = frozenset()) -> List[str]:
    cfg = get_config()
    argv = [cfg.hermes_bin]
    if cfg.get("chat_yolo", False):
        argv.append("--yolo")
    argv += ["chat", "-Q", "-q", job.message]
    if "--source" not in skip:
        source = str(cfg.get("chat_session_source") or "cli").strip()
        if source:
            argv += ["--source", source]
    st = job.settings
    if st.get("model") and "--model" not in skip:
        argv += ["-m", st["model"]]
        if st.get("provider") and "--provider" not in skip:
            argv += ["--provider", st["provider"]]
    if st.get("reasoning") and "--reasoning" not in skip:
        argv += ["--reasoning", st["reasoning"]]
    if job.session_id:
        argv += ["--resume", job.session_id]
    return argv


def _clean_reply(text: str) -> str:
    lines = []
    for line in (text or "").splitlines():
        s = line.strip()
        if s.lower().startswith(("session_id:", "session:")) or s.startswith("↻ Resumed"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _friendly_error(job: ChatJob, rc: int, err: str, timeout: int) -> str:
    cfg = get_config()
    client = get_client()
    low = err.lower()
    if rc == 127 or "no such file or directory" in low or "befehl nicht gefunden" in low \
            or "command not found" in low:
        if client.mode == "local":
            return (
                "⚠️ Das Portal läuft im **local-Mode**, aber die `hermes`-CLI ist auf diesem "
                "Host nicht installiert.\n\n**Lösung:** In [Settings → 🛰️ App](/settings/) auf "
                "**SSH** umstellen, Host/IP der Hermes-VM eintragen und die Verbindung testen."
            )
        return (
            "⚠️ Der `hermes`-Befehl wurde auf der Hermes-VM nicht gefunden "
            f"(konfiguriert: `{cfg.hermes_bin}`). Prüfe in **Settings → 🛰️ App** den Wert "
            "*Hermes-Binary* (z.B. `/root/.local/bin/hermes`)."
        )
    if rc == -1 and "timeout" in low:
        return (
            f"⏱ Hermes hat länger als {timeout}s gebraucht, die Anfrage wurde abgebrochen. "
            "Den Timeout kannst du unter **Settings → 🛰️ App → Chat-Timeout** erhöhen."
        )
    return f"⚠️ Hermes meldet einen Fehler (Exit-Code {rc}): {err[:600]}"


def _run_job(job: ChatJob) -> None:
    cfg = get_config()
    client = get_client()
    timeout = cfg.chat_timeout_sec
    attempts = 0
    skip: set = set()
    try:
        if hermes_live.run_turn(job, timeout, on_open=lambda: _mirror_live(job)):
            return
        while True:
            attempts += 1
            try:
                job._handle = client.spawn(_build_argv(job, frozenset(skip)), cwd=job.cwd)
            except FileNotFoundError as ex:
                job.status, job.error = "error", _friendly_error(job, 127, str(ex), timeout)
                return
            except Exception as ex:
                job.status, job.error = "error", f"⚠️ Hermes konnte nicht gestartet werden: {ex}"
                return
            if job._stop_requested:
                job._handle.stop()
            res = job._handle.wait(timeout)
            out = res.stdout or ""
            err = (res.stderr or "").strip()
            if job.session_id is None:
                m = _SESSION_ID_RE.search(err) or _SESSION_ID_RE.search(out)
                if m:
                    job.session_id = m.group(1)
            if job._stop_requested:
                job.status = "stopped"
                job.reply = _clean_reply(out)
                return
            if res.returncode != 0 and attempts <= 5:
                low = err.lower()
                # Ältere Hermes-Versionen kennen manche Optionen noch nicht.
                if "unrecognized" in low or "no such option" in low:
                    unknown = [o for o in ("--source", "--reasoning", "--model", "--provider")
                               if o in err and o not in skip]
                    if unknown:
                        skip.update(unknown)
                        job.notices.append("Diese Hermes-Version kennt " + ", ".join(
                            "`%s`" % o for o in unknown) + " noch nicht – die Option wurde weggelassen.")
                        continue
                # Ältere Versionen erlauben bei --provider nur eine feste Liste
                if "invalid choice" in low and "--provider" in err and "--provider" not in skip:
                    skip.add("--provider")
                    job.notices.append("Diese Hermes-Version kennt den Provider `%s` als Startoption "
                                       "nicht – Hermes wählt den Provider selbst." % job.settings.get("provider", ""))
                    continue
                # Abgebrochener Turn blockiert das Fortsetzen (Exit 3) → quittieren, neu versuchen.
                if res.returncode == 3 and job.session_id and not job.is_new:
                    client.hermes(["sessions", "discard", job.session_id, "--yes"], timeout=30)
                    continue
            reply = _clean_reply(out)
            if res.returncode == 0 or (reply and res.returncode not in (-1, 127)):
                job.status = "done"
                job.reply = reply
            else:
                job.status = "error"
                job.error = _friendly_error(job, res.returncode, err or out or "keine Ausgabe", timeout)
            return
    except Exception as ex:
        job.status, job.error = "error", f"⚠️ Fehler im Portal: {type(ex).__name__}: {str(ex)[:300]}"
    finally:
        if job.status == "running":     # darf nicht vorkommen, wäre aber ein ewiges „arbeitet“
            job.status, job.error = "error", "⚠️ Die Antwort wurde ohne Ergebnis beendet."
        if job.session_id is None and job.status in ("done", "stopped"):
            job.session_id = find_session_for_prompt(job.message, job.started)
        if job.is_new and job.session_id:
            # Einstellungen und Titel (/new <titel>) an die neue Session hängen
            try:
                if job.settings:
                    update_session_settings(job.session_id, job.settings)
                if job.title:
                    rename_session(job.session_id, job.title)
            except Exception:
                pass
        if job.context and job.session_id:
            try:
                update_session_settings(job.session_id, {"context": job.context})
            except Exception:
                pass
        job.finished = time.time()
        job._handle = None
        _persist(job)
        _cleanup_jobs()


def _mirror_live(job: ChatJob) -> None:
    """Spiegelt den Live-Verlauf höchstens alle 2 s in den Schnappschuss."""
    def _loop():
        rev = -1
        while job.status == "running":
            if job.live.rev != rev:
                rev = job.live.rev
                _persist(job)
            time.sleep(2.0)
    _persist(job)
    threading.Thread(target=_loop, daemon=True, name=f"chat-live-{job.id}").start()


def start_job(message: str, session_id: Optional[str], cwd: Optional[str],
              settings: Optional[Dict[str, str]] = None, title: str = "") -> ChatJob:
    if session_id and settings is None:
        settings = {k: v for k, v in session_settings(session_id).items()
                    if k in ("model", "provider", "reasoning")}
    job = ChatJob(message, session_id, cwd, settings=settings, title=title)
    with _JOBS_LOCK:
        _JOBS[job.id] = job
    _persist(job)
    threading.Thread(target=_run_job, args=(job,), daemon=True, name=f"chat-{job.id}").start()
    threading.Thread(target=_watch_stop_marker, args=(job,), daemon=True, name=f"chat-stop-{job.id}").start()
    return job


def _watch_stop_marker(job: ChatJob) -> None:
    """Begleitet jeden Job: Lebenszeichen, Stopp-Wünsche anderer Prozesse, Obergrenze für Stopp."""
    marker = _JOB_DIR / (job.id + ".stop")
    beat = time.time()
    while job.status == "running":
        time.sleep(1.0)
        if job._stop_requested and time.time() - job._stop_at > STOP_LIMIT and job.status == "running":
            job.status, job.finished = "stopped", time.time()
            job.notices.append("Hermes hat auf „Stopp“ nicht reagiert. Der Chat ist wieder frei; "
                               "ob Hermes noch arbeitet, zeigt der Verlauf.")
            _persist(job)
            return
        if time.time() - beat > HEARTBEAT_EVERY:
            beat = time.time()
            try:
                os.utime(str(_job_file(job.id)))
            except OSError:
                _persist(job)
        try:
            if marker.exists():
                marker.unlink()
                stop_job(job.id)
        except OSError:
            pass
