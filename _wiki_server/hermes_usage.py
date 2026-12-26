#!/usr/bin/env python3
"""Hermes Portal – Token-Verbrauch für den Usage-Tab.

Zwei Quellen werden kombiniert:

* **agent.log** (inkl. der rotierten Dateien ``agent.log.1`` … ``.N``) –
  jede Zeile ``API call #N: model=… in=… out=… total=…`` ist ein exakter
  Modell-Aufruf mit Uhrzeit. Hermes rotiert das Log aber bei 5 MB und hält
  nur wenige Backups. Auf einem aktiven Agenten reicht das oft nur für
  ein bis zwei Tage – deshalb zeigte der Usage-Tab früher für „7 Tage“ und
  „30 Tage“ dieselben Werte.
* **state.db** – Hermes speichert pro Session die Token-Summen
  (``input_tokens``, ``output_tokens``, ``cache_read_tokens`` …). Diese
  Daten bleiben dauerhaft erhalten, sind aber nur pro Session bekannt und
  werden dem Starttag der Session zugeordnet.

Für Tage, die das Log vollständig abdeckt, gelten die Log-Werte (genau, mit
Stundenverlauf). Ältere Tage kommen aus state.db. Beide Quellen werden auf
dem Agent-Host ausgewertet (lokal oder per SSH), übertragen wird nur das
kleine Ergebnis.
"""
from __future__ import annotations

import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List

from config import get_config
from hermes_chat import run_host_script

MAX_DAYS = 92

_USAGE_SCRIPT = r'''
import glob, gzip, json, os, re, sqlite3, sys
from datetime import datetime, timedelta

logs_dir, db_path, days = sys.argv[1], sys.argv[2], int(sys.argv[3])
today = datetime.now().date()
start = (today - timedelta(days=days - 1)).strftime("%Y-%m-%d")

TOKEN = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}):\d{2}:\d{2}.*?API call #\d+: model=(\S+) provider=(\S+) "
                   r"in=(\d+) out=(\d+) total=(\d+)(?: latency=([\d.]+)s)?(?:.*?cache=(\d+)/\d+)?")
FAILED = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}):\d{2}:\d{2}.*?API call (?:failed|Retrying).*?provider=(\S+) .*?model=(\S+)")
CONVO = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}):\d{2}:\d{2}.*?conversation turn:.*?model=(\S+) provider=(\S+)")
SESSION = re.compile(r"\[(\S+?)\]")
LOCAL = ("lmstudio", "omlx", "ollama", "ollama-cloud")


def short(model):
    model = (model or "?").split("/")[-1]
    return model.split()[0] if model.split() else "?"


def bucket():
    return {"in": 0, "out": 0, "total": 0, "calls": 0, "cache": 0, "timed_out": 0, "secs": 0.0}


def add(store, day, hour, model, i=0, o=0, t=0, c=0, cache=0, secs=0.0):
    d = store.setdefault(day, dict(bucket(), hours={}, models={}))
    for b in (d, d["hours"].setdefault(hour, bucket()), d["models"].setdefault(short(model), bucket())):
        b["in"] += i; b["out"] += o; b["total"] += t; b["calls"] += c; b["cache"] += cache
        if o and secs > 0:      # nur Aufrufe mit Antwort und gemessener Dauer
            b["timed_out"] += o; b["secs"] += secs


def log_files():
    base = os.path.join(logs_dir, "agent.log")
    files = [base] if os.path.exists(base) else []
    rotated = []
    for p in glob.glob(base + ".*"):
        m = re.search(r"\.(\d+)(\.gz)?$", p)
        if m:
            rotated.append((int(m.group(1)), p))
    return files + [p for _, p in sorted(rotated)]


def read_log():
    store, first, seen = {}, None, set()
    for path in log_files():
        try:
            opener = gzip.open if path.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if len(line) < 20 or line[4] != "-" or line[10] != " ":
                        continue
                    day = line[:10]
                    if first is None or day < first:
                        first = day
                    if day < start or "API call" not in line and "conversation turn" not in line:
                        continue
                    m = TOKEN.match(line)
                    if m:
                        add(store, day, m.group(2), m.group(3), int(m.group(5)), int(m.group(6)),
                            int(m.group(7)), 1, int(m.group(9) or 0), float(m.group(8) or 0))
                        s = SESSION.search(line)
                        if s:
                            seen.add(s.group(1))
                        continue
                    m = FAILED.match(line)
                    if m:
                        add(store, day, m.group(2), m.group(4), c=1)
                        continue
                    m = CONVO.match(line)
                    if m and m.group(4).lower() in LOCAL:
                        s = SESSION.search(line)
                        sid = s.group(1) if s else None
                        if sid not in seen:
                            add(store, day, m.group(2), m.group(3), c=1)
                            if sid:
                                seen.add(sid)
        except (OSError, EOFError):
            continue
    return {"first_date": first, "days": store, "files": len(log_files())}


def read_db():
    if not os.path.exists(db_path):
        return {"days": {}, "error": "state.db nicht gefunden"}
    con = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True, timeout=5)
    have = set(r[1] for r in con.execute("PRAGMA table_info(sessions)"))
    if "input_tokens" not in have:
        return {"days": {}, "error": "state.db ohne Token-Spalten (Hermes zu alt)"}

    def c(name):
        return "COALESCE(%s, 0)" % name if name in have else "0"
    since = datetime.strptime(start, "%Y-%m-%d").timestamp()
    rows = con.execute(
        "SELECT id, started_at, %s, %s, %s, %s, %s, %s FROM sessions WHERE started_at >= ?" % (
            "model" if "model" in have else "NULL", c("input_tokens"), c("output_tokens"),
            c("cache_read_tokens"), c("cache_write_tokens"), c("api_call_count")), (since,)).fetchall()
    # Feinere Modell-Aufteilung, falls Hermes sie führt
    per_model = {}
    try:
        mu = set(r[1] for r in con.execute("PRAGMA table_info(session_model_usage)"))
        if {"session_id", "model", "input_tokens"} <= mu:
            def cm(name):
                return "COALESCE(%s, 0)" % name if name in mu else "0"
            for r in con.execute("SELECT session_id, model, %s, %s, %s, %s, %s FROM session_model_usage" % (
                    cm("input_tokens"), cm("output_tokens"), cm("cache_read_tokens"),
                    cm("cache_write_tokens"), cm("api_call_count"))):
                per_model.setdefault(r[0], []).append(r[1:])
    except sqlite3.Error:
        pass
    store = {}
    for sid, started, model, i, o, cr, cw, calls in rows:
        dt = datetime.fromtimestamp(started)
        day, hour = dt.strftime("%Y-%m-%d"), dt.strftime("%H")
        parts = per_model.get(sid) or [(model, i, o, cr, cw, calls)]
        for m, pi, po, pcr, pcw, pcalls in parts:
            # Wie im Log: total = Prompt (inkl. Cache) + Antwort
            prompt = pi + pcr + pcw
            add(store, day, hour, m, prompt, po, prompt + po, pcalls, pcr)
        store[day]["sessions"] = store[day].get("sessions", 0) + 1
    return {"days": store}


res = {"today": today.strftime("%Y-%m-%d"), "start": start}
try:
    res["log"] = read_log()
except Exception as ex:
    res["log"] = {"days": {}, "first_date": None, "error": str(ex)}
try:
    res["db"] = read_db()
except Exception as ex:
    res["db"] = {"days": {}, "error": str(ex)}
print(json.dumps(res))
'''

_CACHE: Dict[str, Any] = {"at": 0.0, "data": None}
_LOCK = threading.Lock()


def _raw(force: bool = False) -> Dict[str, Any]:
    with _LOCK:
        if not force and _CACHE["data"] and time.time() - _CACHE["at"] < 60:
            return _CACHE["data"]
        cfg = get_config()
        data = run_host_script(_USAGE_SCRIPT, cfg.hermes_path("logs"), cfg.hermes_path("state.db"),
                               str(MAX_DAYS), timeout=90, what="die Verbrauchsdaten")
        if not data.get("error"):
            _CACHE.update(at=time.time(), data=data)
        return data


def _speed(b: Dict[str, Any]) -> Any:
    """Ø Antwort-Tokens pro Sekunde, oder ``None`` ohne gemessene Dauer.

    ``latency`` im agent.log ist die Dauer des ganzen Aufrufs, also samt Wartezeit bis zum
    ersten Token und etwaigen Wiederholungen. Die reine Schreibgeschwindigkeit des Modells
    liegt darüber. Gerechnet wird Summe durch Summe, damit kurze Aufrufe nicht überwiegen.
    """
    return round(b["timed_out"] / b["secs"], 1) if b.get("secs") else None


def _empty_day() -> Dict[str, Any]:
    return {"in": 0, "out": 0, "total": 0, "calls": 0, "cache": 0, "hours": {}, "models": {}}


def daily(force: bool = False) -> Dict[str, Any]:
    """Liefert pro Tag den besten verfügbaren Datensatz (Log oder Sessions)."""
    raw = _raw(force)
    if raw.get("error"):
        return {"error": raw["error"], "days": {}}
    log = raw.get("log") or {}
    db = raw.get("db") or {}
    log_days = log.get("days") or {}
    db_days = db.get("days") or {}
    first = log.get("first_date")
    today = datetime.strptime(raw["today"], "%Y-%m-%d").date()
    out: Dict[str, Any] = {}
    for n in range(MAX_DAYS):
        day = (today - timedelta(days=n)).strftime("%Y-%m-%d")
        lg, dbd = log_days.get(day), db_days.get(day)
        if first and day > first:
            rec, src = lg or _empty_day(), "log"
        elif first and day == first and lg and (not dbd or lg["total"] >= dbd["total"]):
            rec, src = lg, "log"      # erster Log-Tag: unvollständig, nur wenn er mehr zeigt
        elif dbd:
            rec, src = dbd, "sessions"
        else:
            rec, src = lg or _empty_day(), ("log" if lg else "none")
        rec = dict(rec)
        rec["source"] = src
        out[day] = rec
    return {"today": raw["today"], "days": out, "log_first_date": first,
            "log_error": log.get("error"), "db_error": db.get("error")}


def day_detail(day: str) -> Dict[str, Any]:
    data = daily()
    if data.get("error"):
        return {"error": data["error"]}
    rec = data["days"].get(day) or dict(_empty_day(), source="none")
    hours = {}
    for h in range(24):
        hk = f"{h:02d}"
        b = rec.get("hours", {}).get(hk) or {"in": 0, "out": 0, "total": 0, "calls": 0}
        hours[f"{hk}:00"] = {"in": b["in"], "out": b["out"], "total": b["total"], "calls": b["calls"]}
    return {
        "source": rec.get("source"),
        "total_in": rec["in"], "total_out": rec["out"], "total": rec["total"],
        "total_calls": rec["calls"], "total_cache_hits": rec.get("cache", 0),
        # Anteil des Inputs, der aus dem Prompt-Cache kam. "in" enthält die
        # Cache-Tokens bereits (Log und state.db), deshalb reicht cache / in.
        "cache_efficiency": (round(100.0 * min(rec.get("cache", 0), rec["in"]) / rec["in"], 1)
                             if rec["in"] else None),
        "sessions": rec.get("sessions"),
        "by_model": {m: {"in": b["in"], "out": b["out"], "total": b["total"], "calls": b["calls"],
                         "tok_s": _speed(b)}
                     for m, b in (rec.get("models") or {}).items()},
        "hourly": hours,
    }


def range_summary(days: int) -> Dict[str, Any]:
    days = max(1, min(int(days), MAX_DAYS))
    data = daily()
    if data.get("error"):
        return {"error": data["error"], "days": days}
    today = datetime.strptime(data["today"], "%Y-%m-%d").date()
    seq: List[Dict[str, Any]] = []
    models: Dict[str, Dict[str, Any]] = {}
    for n in range(days - 1, -1, -1):
        day = (today - timedelta(days=n)).strftime("%Y-%m-%d")
        rec = data["days"].get(day) or dict(_empty_day(), source="none")
        seq.append({"date": day, "in": rec["in"], "out": rec["out"], "total": rec["total"],
                    "calls": rec["calls"], "cache": rec.get("cache", 0), "source": rec.get("source")})
        for m, b in (rec.get("models") or {}).items():
            agg = models.setdefault(m, {"in": 0, "out": 0, "total": 0, "calls": 0, "timed_out": 0, "secs": 0.0})
            for k in agg:
                agg[k] += b.get(k, 0)
    return {
        "days": days,
        "start": seq[0]["date"], "end": seq[-1]["date"],
        "total_in": sum(d["in"] for d in seq), "total_out": sum(d["out"] for d in seq),
        "total_tokens": sum(d["total"] for d in seq), "total_calls": sum(d["calls"] for d in seq),
        "daily": seq,
        "by_model": {m: {"in": b["in"], "out": b["out"], "total": b["total"], "calls": b["calls"],
                         "tok_s": _speed(b)} for m, b in models.items()},
        "log_first_date": data.get("log_first_date"),
        "sources": sorted({d["source"] for d in seq if d["total"] or d["calls"]}),
    }


def available_dates() -> List[str]:
    data = daily()
    days = data.get("days") or {}
    today = data.get("today") or date.today().strftime("%Y-%m-%d")
    found = sorted((d for d, r in days.items() if r.get("total") or r.get("calls")), reverse=True)
    if today not in found:
        found.insert(0, today)
    return found


# ---- Tempo einer Session (v1.5.6) ------------------------------------
# Liest nur das Ende von agent.log (und bei Bedarf agent.log.1).
_SPEED_SCRIPT = r"""
import json, os, re, sys
logs_dir, sid, tail = sys.argv[1], sys.argv[2], 6 * 1024 * 1024
CALL = re.compile(r"API call #\d+: .*?in=(\d+) out=(\d+) total=\d+ latency=([\d.]+)s(?:.*? ttft=([\d.]+)s)?")
calls = []
for name in ("agent.log.1", "agent.log"):
    try:
        with open(os.path.join(logs_dir, name), "rb") as f:
            f.seek(max(0, os.path.getsize(f.name) - tail))
            for raw in f:
                if b"API call #" not in raw:
                    continue
                line = raw.decode("utf-8", "replace")
                m = CALL.search(line) if "[" + sid + "]" in line else None
                if m:
                    calls.append([int(m.group(1)), int(m.group(2)), float(m.group(3)), float(m.group(4) or 0)])
    except OSError:
        continue
print(json.dumps({"calls": calls[-10:]}))
"""


def session_speed(session_id: str) -> Dict[str, Any]:
    """Tempo der letzten Aufrufe: ``{tok_s, avg_tok_s, calls, exact, context_used}``.

    Neuere Hermes-Versionen nennen die Zeit bis zum ersten Token (``ttft``). Ohne sie zählt
    die Wartezeit mit, der Wert ist dann zu niedrig (``exact: False``).
    """
    data = run_host_script(_SPEED_SCRIPT, get_config().hermes_path("logs"), session_id, what="das Tempo")
    if data.get("error"):
        return data
    calls = data.get("calls") or []
    if not calls:
        return {"calls": 0}
    exact = all(ttft > 0 for _, _, _, ttft in calls)
    # Sehr kurze Aufrufe (nur ein Tool-Name) sagen nichts über das Tempo aus
    timed = [(out, secs - (ttft if exact else 0)) for _, out, secs, ttft in calls]
    timed = [(out, secs) for out, secs in timed if out >= 20 and secs >= 0.3]
    res: Dict[str, Any] = {"calls": len(timed), "context_used": calls[-1][0] + calls[-1][1]}
    if timed:
        res.update(exact=exact, tok_s=round(timed[-1][0] / timed[-1][1], 1),
                   avg_tok_s=round(sum(o for o, _ in timed) / sum(t for _, t in timed), 1))
    return res
