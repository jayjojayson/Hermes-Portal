#!/usr/bin/env python3
"""Hermes Portal – Kanban-Board von Hermes anzeigen und bedienen (seit v1.4.9).

Alles läuft über die offizielle CLI ``hermes kanban … --json`` auf dem Hermes-Host.
Das Portal schreibt nie selbst in ``kanban.db``; so gelten immer die Regeln der
installierten Hermes-Version. Geprüft mit Hermes 0.16, 0.19 und 1.0.8.

Ältere Versionen melden auch bei abgelehnten Aktionen Exit-Code 0. Deshalb liest das
Portal den Status nach jeder Aktion neu und vergleicht.

Einzige Ausnahme von der CLI: Warum eine Karte nach einem Lauf nicht unter „Erledigt“
steht, sagt ``list`` nicht. Diesen Grund liest das Portal nur lesend aus ``task_runs``.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Tuple

from hermes_chat import run_host_script
from hermes_client import CmdResult, get_client

STATUSES = ("triage", "todo", "scheduled", "ready", "running", "blocked", "review", "done")

# Status → Aktionen, die Hermes dort annimmt
ACTIONS: Dict[str, Tuple[str, ...]] = {
    "triage":    ("specify", "archive", "delete"),
    "todo":      ("promote", "archive", "delete"),
    "scheduled": ("unblock", "archive", "delete"),
    "ready":     ("complete", "block", "archive", "delete"),
    "running":   ("complete", "block"),
    "blocked":   ("unblock", "complete", "archive", "delete"),
    "review":    ("complete", "reopen", "archive", "delete"),
    "done":      ("archive", "delete"),
    "archived":  ("delete",),
}
CLEAR_LIMIT = 200            # so viele Karten räumt ein Aufruf höchstens auf
_TASK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{1,63}$")
_BOARD_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,63}$")
_PROFILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")


# Letzter beendeter Lauf aller Karten, die nicht erledigt sind
_RUNS_SCRIPT = r'''
import json, sqlite3, sys
con = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True, timeout=5)
rows = con.execute(
    "SELECT r.task_id, r.outcome, r.error, r.summary FROM task_runs r JOIN tasks t ON t.id = r.task_id "
    "WHERE t.status NOT IN ('done', 'archived', 'running') AND r.id = "
    "(SELECT MAX(id) FROM task_runs WHERE task_id = r.task_id AND ended_at IS NOT NULL)").fetchall()
print(json.dumps({"runs": {r[0]: {"outcome": r[1], "error": (r[2] or "")[:2000], "summary": (r[3] or "")[:2000]}
                           for r in rows}}))
'''


class KanbanError(Exception):
    """Fehler mit verständlichem Text; ``code`` steuert die Anzeige im Browser."""

    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.code = code


def _check(pattern, value: Any, what: str) -> str:
    text = str(value or "").strip()
    if not pattern.match(text):
        raise KanbanError(f"Ungültige Angabe: {what}", "invalid")
    return text


def _last_line(res: CmdResult) -> str:
    lines = [ln.strip() for ln in ((res.stderr or "") + "\n" + (res.stdout or "")).splitlines() if ln.strip()]
    return re.sub(r"^(kanban|hermes kanban[^:]*): *(error: *)?", "", lines[-1])[:400] if lines else ""


def _run(args: List[str], board: str = "", timeout: int = 45) -> CmdResult:
    argv = ["kanban"]
    if board:
        argv += ["--board", _check(_BOARD_RE, board, "Board")]
    res = get_client().hermes(argv + args, timeout=timeout)
    if res.ok:
        return res
    low = (res.stderr or "").lower()
    if res.returncode == 127 or "befehl nicht gefunden" in low or "command not found" in low:
        raise KanbanError("Der hermes-Befehl wurde nicht gefunden.", "nohermes")
    if "ssh" in low and res.returncode == -1:
        raise KanbanError(res.stderr.strip(), "offline")
    if "invalid choice" in low and "'kanban'" in low:
        raise KanbanError("Diese Hermes-Version hat noch kein Kanban-Board.", "unsupported")
    raise KanbanError(_last_line(res) or f"Hermes meldet Exit-Code {res.returncode}")


def _json(res: CmdResult) -> Any:
    text = (res.stdout or "").strip()
    # Vor dem JSON können Hinweise von Hermes stehen
    for m in re.finditer(r"^[\[{]", text, re.M):
        try:
            return json.loads(text[m.start():])
        except ValueError:
            continue
    if "no such task" in ((res.stderr or "") + text).lower():
        raise KanbanError("Diese Karte gibt es nicht (mehr).", "invalid")
    raise KanbanError("Hermes hat keine lesbaren Daten geliefert: " + (_last_line(res) or "leer"))


def boards() -> List[Dict[str, Any]]:
    data = _json(_run(["boards", "list", "--json"]))
    keep = ("slug", "name", "description", "icon", "color", "is_current", "counts", "total", "db_path")
    return [{k: b.get(k) for k in keep} for b in data if isinstance(b, dict) and not b.get("archived")]


def _signature(db_path: str) -> str:
    """Billige Änderungserkennung: Zeitstempel der Datenbank und ihres WAL."""
    if not db_path:
        return ""
    client = get_client()
    return "|".join(str(client.mtime(db_path + ext) or 0) for ext in ("", "-wal"))


def _hint(status: Any, run: Any) -> Any:
    """Warum eine Karte nach ihrem letzten Lauf nicht erledigt ist, sonst ``None``.

    ``unreported``: Hermes hat gearbeitet und normal aufgehört, die Karte aber nicht als
    erledigt gemeldet. Hermes wertet das als Fehlschlag, startet die Karte neu und
    blockiert sie am Ende, auch wenn die Aufgabe längst erfüllt ist.
    """
    if status in ("done", "archived", "running", "review") or not isinstance(run, dict):
        return None
    error, outcome = str(run.get("error") or "").strip(), run.get("outcome")
    if "protocol violation" in error:
        return {"kind": "unreported", "text": error[:600]}
    if outcome == "blocked":
        return {"kind": "blocked", "text": str(run.get("summary") or error).strip()[:600]}
    return {"kind": "failed", "text": error[:600]} if error else None


def _last_runs(db_path: str) -> Dict[str, Any]:
    data = run_host_script(_RUNS_SCRIPT, db_path, timeout=20, what="die Kanban-Läufe")
    return data.get("runs") or {}       # ohne Grund ist das Board weiter benutzbar


def _tasks(board: str, archived: bool = False) -> List[Dict[str, Any]]:
    data = _json(_run(["list", "--json"] + (["--archived"] if archived else []), board))
    if isinstance(data, dict):
        data = data.get("tasks") or []
    return [t for t in data if isinstance(t, dict)]


def overview(board: str = "", sig: str = "", db_path: str = "", archived: bool = False) -> Dict[str, Any]:
    """Boards und Aufgaben. Hat sich seit ``sig`` nichts geändert: ``{"unchanged": True}``."""
    if sig and db_path.endswith(".db") and sig == _signature(db_path):
        return {"unchanged": True, "sig": sig}
    bs = boards()
    cur = next((b for b in bs if b["slug"] == board), None) \
        or next((b for b in bs if b.get("is_current")), None) or (bs[0] if bs else None)
    if cur is None:
        return {"boards": [], "board": "", "tasks": [], "sig": "", "statuses": STATUSES}
    # Vor der Liste lesen: Ändert sich danach etwas, fällt es bei der nächsten Abfrage auf
    new_sig = _signature(cur.get("db_path") or "")
    tasks = _tasks(cur["slug"], archived)
    keep = ("id", "title", "assignee", "status", "priority", "created_by", "created_at", "started_at",
            "completed_at", "scheduled_until")
    worked = any(t.get("started_at") and t.get("status") not in ("done", "running", "archived") for t in tasks)
    runs = _last_runs(cur["db_path"]) if worked and cur.get("db_path") else {}
    out = []
    for t in tasks:
        row = {k: t.get(k) for k in keep}
        row["preview"] = str(t.get("body") or "")[:160]
        row["actions"] = ACTIONS.get(str(t.get("status")), ())
        row["hint"] = _hint(t.get("status"), runs.get(t.get("id")))
        out.append(row)
    # Einen Status, den das Portal noch nicht kennt, trotzdem anzeigen
    extra = sorted({str(t.get("status")) for t in tasks} - set(STATUSES) - {"archived"})
    return {"boards": [{k: v for k, v in b.items() if k != "db_path"} for b in bs], "board": cur["slug"],
            "db_path": cur.get("db_path") or "", "tasks": out, "sig": new_sig,
            "statuses": [*STATUSES, *extra, *(["archived"] if archived else [])]}


def assignees(board: str = "") -> List[str]:
    try:
        data = _json(_run(["assignees", "--json"], board))
    except KanbanError:
        return []
    return [str(a.get("name")) for a in data if isinstance(a, dict) and a.get("name")]


def detail(task_id: str, board: str = "") -> Dict[str, Any]:
    tid = _check(_TASK_RE, task_id, "Aufgabe")
    data = _json(_run(["show", tid, "--json"], board))
    task = data.get("task") or {}
    task["actions"] = ACTIONS.get(str(task.get("status")), ())
    ended = [r for r in data.get("runs") or [] if isinstance(r, dict) and r.get("ended_at")]
    task["hint"] = _hint(task.get("status"), ended[-1] if ended else None)
    return {"task": task, "summary": data.get("latest_summary"), "parents": data.get("parents") or [],
            "children": data.get("children") or [], "comments": data.get("comments") or [],
            "runs": (data.get("runs") or [])[-20:], "events": (data.get("events") or [])[-60:]}


def log(task_id: str, board: str = "") -> str:
    """Ausgabe des letzten Laufs (höchstens 20 KB vom Ende)."""
    tid = _check(_TASK_RE, task_id, "Aufgabe")
    try:
        return (_run(["log", tid, "--tail", "20000"], board).stdout or "").strip()
    except KanbanError as ex:
        if ex.code != "error":
            raise
        return ""       # noch kein Lauf


def create_board(slug: str, name: str = "") -> None:
    slug = _check(_BOARD_RE, slug, "Kürzel des Boards (Kleinbuchstaben, Ziffern, Bindestrich)")
    args = ["boards", "create"]
    if name.strip():
        args.append("--name=" + name.strip()[:80])
    _run(args + [slug])
    if not any(b["slug"] == slug for b in boards()):
        raise KanbanError("Hermes hat das Board nicht angelegt.")


def create(title: str, body: str = "", assignee: str = "", triage: bool = False, priority: int = 0,
           board: str = "") -> Dict[str, Any]:
    title = re.sub(r"\s+", " ", title or "").strip()[:300]
    if not title:
        raise KanbanError("Bitte einen Titel angeben.", "invalid")
    args = ["create", "--json", "--created-by=Portal"]
    if body.strip():
        args.append("--body=" + body.strip()[:20000])
    if assignee:
        args.append("--assignee=" + _check(_PROFILE_RE, assignee, "Profil"))
    if priority:
        args.append(f"--priority={int(priority)}")
    if triage:
        args.append("--triage")
    return _json(_run(args + ["--", title], board))


def comment(task_id: str, text: str, board: str = "") -> None:
    tid = _check(_TASK_RE, task_id, "Aufgabe")
    text = (text or "").strip()[:20000]
    if not text:
        raise KanbanError("Bitte einen Kommentar eingeben.", "invalid")
    _run(["comment", "--author=Portal", "--", tid, text], board)


def assign(task_id: str, profile: str, board: str = "") -> None:
    tid = _check(_TASK_RE, task_id, "Aufgabe")
    want = _check(_PROFILE_RE, profile or "none", "Profil")
    res = _run(["assign", tid, want], board)
    now = detail(tid, board)["task"].get("assignee") or "none"
    if now != want:
        raise KanbanError(_last_line(res) or "Hermes hat die Zuordnung nicht geändert.")


def act(task_id: str, action: str, text: str = "", board: str = "") -> Dict[str, Any]:
    """Führt eine Aktion aus und prüft am neuen Status, ob Hermes sie angenommen hat."""
    tid = _check(_TASK_RE, task_id, "Aufgabe")
    task = detail(tid, board)["task"]
    before = str(task.get("status"))
    if action not in ACTIONS.get(before, ()):
        raise KanbanError(f"Das geht im Status „{before}“ nicht (mehr).", "state")
    if action == "delete":
        delete([tid], board)
        return {"status": "deleted"}
    text = (text or "").strip()[:4000]
    timeout = 45
    if action == "complete":
        # Neuere Versionen lehnen einen Abschluss ohne Ergebnis ab
        if not text and before != "review" and not task.get("result"):
            text = "Im Portal als erledigt markiert"
        args = ["complete"] + (["--result=" + text] if text else []) + ["--", tid]
    elif action == "block":
        args = ["block", "--", tid] + ([text] if text else [])
    elif action == "reopen":
        args = ["reopen-review"] + (["--reason=" + text] if text else []) + ["--", tid]
    elif action == "specify":
        args, timeout = ["specify", "--author=Portal", "--", tid], 240      # hier arbeitet das Modell
    else:
        args = [action, "--", tid]
    try:
        res = _run(args, board, timeout)
    except KanbanError as ex:
        if "invalid choice" in str(ex).lower():
            raise KanbanError("Diese Aktion kennt deine Hermes-Version noch nicht.", "unsupported")
        raise
    after = str(detail(tid, board)["task"].get("status"))
    if after == before:
        raise KanbanError(_last_line(res) or "Hermes hat die Aktion nicht ausgeführt.")
    return {"status": after}


def delete(task_ids: List[str], board: str = "") -> int:
    """Löscht Karten endgültig, samt Kommentaren und Läufen. Dateien, die Hermes angelegt hat, bleiben.

    Hermes löscht nur archivierte Karten, deshalb zwei Schritte. Eine Karte, an der gerade
    gearbeitet wird, bleibt liegen. Liefert, wie viele Karten wirklich weg sind.
    """
    ids = {_check(_TASK_RE, t, "Aufgabe") for t in task_ids}
    found = {str(t.get("id")): t.get("status") for t in _tasks(board, archived=True)}
    ids = {t for t in ids if found.get(t, "running") != "running"}
    if not ids:
        raise KanbanError("Diese Karte gibt es nicht mehr, oder Hermes arbeitet gerade daran.", "state")
    fail = ""
    for args, todo in ((["archive"], sorted(t for t in ids if found[t] != "archived")),
                       (["archive", "--rm"], sorted(ids))):
        if not todo:
            continue
        try:
            fail = _last_line(_run(args + todo, board, 90))
        except KanbanError as ex:       # eine von vielen kann scheitern: unten zählt, was weg ist
            fail = str(ex)
    left = {str(t.get("id")) for t in _tasks(board, archived=True)}
    gone = len(ids - left)
    if not gone:
        raise KanbanError(fail or "Hermes hat die Karte nicht gelöscht.")
    return gone


def clear(status: str, older_days: int = 0, board: str = "") -> Dict[str, int]:
    """Räumt „Erledigt“ oder das Archiv auf: alle Karten oder nur die älter als ``older_days`` Tage."""
    if status not in ("done", "archived"):
        raise KanbanError("Aufräumen geht nur bei erledigten und archivierten Karten.", "invalid")
    limit = time.time() - max(0, older_days) * 86400
    old = [str(t["id"]) for t in _tasks(board, archived=True) if t.get("status") == status
           and (not older_days or float(t.get("completed_at") or t.get("created_at") or 0) < limit)]
    if not old:
        return {"deleted": 0, "left": 0}
    return {"deleted": delete(old[:CLEAR_LIMIT], board), "left": max(0, len(old) - CLEAR_LIMIT)}
