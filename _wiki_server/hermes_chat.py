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
import re
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from config import get_config
from hermes_client import get_client


# ---------------------------------------------------------------------------
# Remote-Leseskript (läuft auf dem Agent-Host, Python >= 3.6, nur stdlib)
# ---------------------------------------------------------------------------

_READER_SCRIPT = r'''
import json, os, sqlite3, sys

HIDDEN_SOURCES = {"cron", "webhook", "push", "kanban", "tool", "oneshot",
                  "subagent", "delegate", "delegation"}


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
    if "parent_session_id" in sc and "end_reason" in sc:
        join = "LEFT JOIN sessions p ON p.id = s.parent_session_id"
        pend = "p.end_reason"
    sql = """
        SELECT s.id AS id,
               %(source)s AS source, %(title)s AS title,
               %(started)s AS started_at, %(ended)s AS ended_at,
               %(reason)s AS end_reason, %(mc)s AS message_count,
               %(model)s AS model, %(parent)s AS parent_id,
               %(archived)s AS archived, %(pinned)s AS pinned, %(cwd)s AS cwd,
               %(pend)s AS parent_end_reason,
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
        "limit": int(limit),
    }
    return [dict(r) for r in con.execute(sql, params)]


def visible(row):
    src = (row.get("source") or "").lower()
    if src in HIDDEN_SOURCES:
        return False
    if row.get("archived"):
        return False
    if compressed(row.get("end_reason")):
        return False  # lebt in der Folge-Session weiter
    if row.get("parent_id") and not compressed(row.get("parent_end_reason")):
        return False  # Subagent / Delegation
    if not row.get("last_active") and not row.get("message_count"):
        return False  # leere Session
    return True


def act_list(con, limit, show_all):
    rows = session_rows(con, limit=max(limit * 5, 200))
    out = [r for r in rows if show_all or visible(r)]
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
                        calls.append({"name": fn.get("name") or "?", "args": args[:2000]})
                    elif isinstance(c, dict):
                        calls.append({"name": c.get("name") or "?",
                                      "args": json.dumps(c.get("arguments") or c.get("input") or "",
                                                         ensure_ascii=False)[:2000]})
            except Exception:
                calls.append({"name": "?", "args": str(raw)[:2000]})
        reasoning = r.get("reasoning") or ""
        out.append({
            "id": r["id"], "session_id": r["session_id"], "role": role,
            "content": content, "tool_name": r.get("tool_name"),
            "tool_calls": calls, "timestamp": r.get("timestamp"),
            "reasoning": reasoning[:6000] if isinstance(reasoning, str) else "",
        })
    meta = session_rows(con, where="WHERE s.id = ?", params=(sid,), limit=1)
    return {"session": meta[0] if meta else None, "messages": out,
            "truncated": truncated, "lineage": chain}


def act_find(con, prompt_head):
    rows = session_rows(con, limit=15)
    for r in rows:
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
    elif action == "find":
        res = act_find(con, sys.argv[3])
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


def _python_candidates() -> List[str]:
    home = get_config().hermes_home.rstrip("/")
    return [
        "python3",
        f"{home}/hermes-agent/venv/bin/python",
        f"{home}/hermes-agent/.venv/bin/python",
        "python",
    ]


def _run_reader(*args: str, timeout: int = 30) -> Dict[str, Any]:
    """Führt das Leseskript auf dem Agent-Host aus und liefert das JSON."""
    client = get_client()
    key = f"{client.mode}:{get_config().agent_host}"
    candidates = [_PYTHON_CACHE[key]] if key in _PYTHON_CACHE else _python_candidates()
    last_err = ""
    for py in candidates:
        res = client.run([py, "-c", _READER_SCRIPT, *args], timeout=timeout)
        out = (res.stdout or "").strip()
        if out.startswith("{"):
            _PYTHON_CACHE[key] = py
            try:
                return json.loads(out.splitlines()[-1] if "\n" in out else out)
            except ValueError as ex:
                return {"error": f"Ungültige Antwort vom Agent-Host: {ex}"}
        last_err = (res.stderr or res.stdout or "").strip()[:300]
    _PYTHON_CACHE.pop(key, None)
    return {"error": "Konnte Hermes-Sessions nicht lesen (kein Python 3 auf dem "
                     f"Agent-Host gefunden?) {last_err}".strip(), "code": "nopython"}


def list_sessions(limit: int = 100, show_all: bool = False) -> Dict[str, Any]:
    return _run_reader("list", _db_path(), str(int(limit)), "1" if show_all else "0")


def get_messages(session_id: str, limit: int = 400) -> Dict[str, Any]:
    return _run_reader("messages", _db_path(), session_id, str(int(limit)))


def find_session_for_prompt(prompt: str) -> Optional[str]:
    res = _run_reader("find", _db_path(), prompt[:200], timeout=20)
    return res.get("id") if isinstance(res, dict) else None


def valid_session_id(session_id: str) -> bool:
    return bool(session_id) and bool(re.fullmatch(r"[A-Za-z0-9_.:\-]{3,128}", session_id))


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


class ChatJob:
    def __init__(self, message: str, session_id: Optional[str], cwd: Optional[str]):
        self.id = uuid.uuid4().hex[:12]
        self.message = message
        self.session_id = session_id
        self.is_new = session_id is None
        self.cwd = cwd
        self.status = "running"          # running | done | error | stopped
        self.reply = ""
        self.error = ""
        self.started = time.time()
        self.finished: Optional[float] = None
        self._handle = None
        self._stop_requested = False
        self._last_find = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.id, "status": self.status, "session_id": self.session_id,
            "is_new": self.is_new, "reply": self.reply, "error": self.error,
            "message": self.message, "elapsed": round((self.finished or time.time()) - self.started, 1),
        }


_JOBS: Dict[str, ChatJob] = {}
_JOBS_LOCK = threading.Lock()


def _cleanup_jobs() -> None:
    with _JOBS_LOCK:
        done = sorted((j for j in _JOBS.values() if j.status != "running"),
                      key=lambda j: j.finished or 0)
        for j in done[:-50]:
            _JOBS.pop(j.id, None)


def running_job_for(session_id: str) -> Optional[ChatJob]:
    with _JOBS_LOCK:
        for j in _JOBS.values():
            if j.status == "running" and j.session_id == session_id:
                return j
    return None


def running_jobs() -> List[Dict[str, Any]]:
    with _JOBS_LOCK:
        return [j.to_dict() for j in _JOBS.values() if j.status == "running"]


def get_job(job_id: str) -> Optional[ChatJob]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
    if job and job.status == "running" and job.session_id is None:
        # Neue Session: ID so früh wie möglich ermitteln, damit das Frontend
        # den Live-Verlauf und die Seitenleiste aktualisieren kann.
        now = time.time()
        if now - job.started > 3 and now - job._last_find > 5:
            job._last_find = now
            sid = find_session_for_prompt(job.message)
            if sid and job.session_id is None:
                job.session_id = sid
    return job


def stop_job(job_id: str) -> bool:
    job = get_job(job_id)
    if not job or job.status != "running":
        return False
    job._stop_requested = True
    if job._handle is not None:
        try:
            job._handle.stop()
        except Exception:
            pass
    return True


def _build_argv(job: ChatJob, with_source: bool = True) -> List[str]:
    cfg = get_config()
    argv = [cfg.hermes_bin]
    if cfg.get("chat_yolo", False):
        argv.append("--yolo")
    argv += ["chat", "-Q", "-q", job.message]
    if with_source:
        source = str(cfg.get("chat_session_source") or "cli").strip()
        if source:
            argv += ["--source", source]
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
    with_source = True
    try:
        while True:
            attempts += 1
            try:
                job._handle = client.spawn(_build_argv(job, with_source), cwd=job.cwd)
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
            if res.returncode != 0 and attempts == 1:
                low = err.lower()
                # Ältere Hermes-Versionen kennen ``--source`` noch nicht.
                if with_source and "--source" in err and ("unrecognized" in low or "no such option" in low):
                    with_source = False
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
    finally:
        if job.session_id is None and job.status in ("done", "stopped"):
            job.session_id = find_session_for_prompt(job.message)
        job.finished = time.time()
        job._handle = None
        _cleanup_jobs()


def start_job(message: str, session_id: Optional[str], cwd: Optional[str]) -> ChatJob:
    job = ChatJob(message, session_id, cwd)
    with _JOBS_LOCK:
        _JOBS[job.id] = job
    threading.Thread(target=_run_job, args=(job,), daemon=True, name=f"chat-{job.id}").start()
    return job
