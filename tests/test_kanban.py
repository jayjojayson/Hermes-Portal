"""Kanban: Bedienung über die CLI, auch mit Versionen, die Fehler nur als Text melden."""
import json
import sqlite3
import time

import pytest


def make(web, **data):
    r = web.post("/api/kanban/tasks", json={"title": "--Titel", "body": "- Liste", **data})
    assert r.status_code == 200, r.json
    return r.json["id"]


def act(web, tid, action, text=""):
    return web.post(f"/api/kanban/tasks/{tid}/action", json={"action": action, "text": text})


def test_anlegen_und_anzeigen(web):
    make(web, triage=True)
    d = web.get("/api/kanban").json
    assert d["board"] == "default" and "db_path" not in d["boards"][0]
    t = d["tasks"][0]
    assert (t["title"], t["preview"], t["status"], t["actions"]) == ("--Titel", "- Liste", "triage", ["specify", "archive", "delete"])


def test_unveraendert_spart_den_aufruf(web, hermes):
    d = web.get("/api/kanban").json
    before = len(hermes.log())
    r = web.get("/api/kanban", query_string={"sig": d["sig"], "db": d["db_path"]})
    assert r.json == {"unchanged": True, "sig": d["sig"]} and len(hermes.log()) == before


def test_aktionen(web):
    tid = make(web)
    assert act(web, tid, "block", "Grund").json == {"status": "blocked"}
    assert act(web, tid, "specify").status_code == 409              # passt nicht zum Status
    assert act(web, tid, "complete").json == {"status": "done"}
    assert web.post(f"/api/kanban/tasks/{tid}/comment", json={"text": "--hallo"}).status_code == 200
    assert web.get(f"/api/kanban/tasks/{tid}").json["comments"] == [{"author": "Portal", "body": "--hallo"}]


def test_loeschen(web, hermes):
    tid, other = make(web), make(web)
    act(web, tid, "complete")
    assert act(web, tid, "delete").json == {"status": "deleted"}
    assert [t["id"] for t in web.get("/api/kanban?archived=1").json["tasks"]] == [other]
    assert act(web, tid, "delete").status_code == 400                  # schon weg


def test_laufende_karte_bleibt(web, hermes):
    tid = make(web)
    tasks = json.loads(hermes.state.read_text())["tasks"]
    tasks[tid]["status"] = "running"
    hermes.set(tasks=tasks)
    assert act(web, tid, "delete").status_code == 409
    import hermes_kanban
    with pytest.raises(hermes_kanban.KanbanError):
        hermes_kanban.delete([tid])


def test_loeschen_meldet_wenn_hermes_nicht_will(web, hermes):
    tid = make(web)
    hermes.set(sticky=[tid])
    assert act(web, tid, "delete").status_code == 502


def test_aufraeumen(web, hermes):
    ids = [make(web) for _ in range(4)]
    for tid in ids[:3]:
        act(web, tid, "complete")
    tasks = json.loads(hermes.state.read_text())["tasks"]
    tasks[ids[1]]["completed_at"] = time.time()
    hermes.set(tasks=tasks)
    clear = lambda **d: web.post("/api/kanban/clear", json=d)          # noqa: E731
    assert clear(status="ready").status_code == 400                    # Offenes räumt niemand weg
    assert clear(status="done", older_days=7).json == {"deleted": 2, "left": 0}
    assert {t["id"] for t in web.get("/api/kanban").json["tasks"]} == {ids[1], ids[3]}
    assert clear(status="done").json["deleted"] == 1
    assert clear(status="done").json["deleted"] == 0


def test_archiv(web):
    tid = make(web)
    act(web, tid, "archive")
    assert web.get("/api/kanban").json["tasks"] == []
    d = web.get("/api/kanban?archived=1").json
    assert d["statuses"][-1] == "archived" and d["tasks"][0]["actions"] == ["delete"]


def test_abgelehnt_trotz_exit_code_0(web, hermes):
    tid = make(web)
    hermes.set(refuse=True)
    r = act(web, tid, "complete")
    assert r.status_code == 502 and "cannot complete" in r.json["error"]


def test_board_anlegen(web):
    assert web.post("/api/kanban/boards", json={"slug": "garten"}).status_code == 200
    assert [b["slug"] for b in web.get("/api/kanban?board=garten").json["boards"]] == ["default", "garten"]


def test_hermes_ohne_kanban(web, hermes):
    hermes.set(no_kanban=True)
    r = web.get("/api/kanban")
    assert r.status_code == 501 and r.json["code"] == "unsupported"


def test_ungueltige_angaben(web):
    assert web.get("/api/kanban/tasks/--help").status_code == 400
    assert web.get("/api/kanban?board=../x").status_code == 200          # unbekanntes Board → aktuelles
    assert web.post("/api/kanban/boards", json={"slug": "--x"}).status_code == 400
    assert web.get("/api/kanban/tasks/t_99").status_code == 400


def runs_db(hermes, tid, outcome, error=None, summary=None):
    """Legt die Läufe so ab, wie Hermes 0.16 bis 1.0 es tut (nur die gelesenen Spalten)."""
    con = sqlite3.connect(str(hermes.state) + ".db")
    con.execute("CREATE TABLE tasks (id TEXT, status TEXT)")
    con.execute("CREATE TABLE task_runs (id INTEGER PRIMARY KEY, task_id TEXT, outcome TEXT, error TEXT, summary TEXT, ended_at INT)")
    con.execute("INSERT INTO tasks VALUES (?, 'blocked')", (tid,))
    con.execute("INSERT INTO task_runs (task_id, outcome, error, ended_at) VALUES (?, 'crashed', 'alter Lauf', 1)", (tid,))
    con.execute("INSERT INTO task_runs (task_id, outcome, error, summary, ended_at) VALUES (?, ?, ?, ?, 2)", (tid, outcome, error, summary))
    con.commit()
    con.close()


@pytest.mark.parametrize("run, kind, text", [
    ({"outcome": "crashed", "error": "worker exited cleanly (rc=0) without … — protocol violation"}, "unreported", "protocol"),
    ({"outcome": "blocked", "summary": "Welches Konto?"}, "blocked", "Welches Konto?"),
    ({"outcome": "crashed", "error": "pid 1 not alive"}, "failed", "pid 1"),
])
def test_grund_wenn_nicht_erledigt(web, hermes, run, kind, text):
    tid = make(web)
    act(web, tid, "block")
    tasks = json.loads(hermes.state.read_text())["tasks"]
    tasks[tid]["started_at"] = 1
    hermes.set(tasks=tasks)
    runs_db(hermes, tid, **run)
    hint = web.get("/api/kanban").json["tasks"][0]["hint"]
    assert hint["kind"] == kind and text in hint["text"]
    act(web, tid, "complete")
    t = web.get("/api/kanban").json["tasks"][0]
    assert t["status"] == "done" and t["hint"] is None


def test_board_geht_auch_ohne_lesbare_laeufe(web, hermes):
    tid = make(web)
    tasks = json.loads(hermes.state.read_text())["tasks"]
    tasks[tid].update(started_at=1, status="neuartig")
    hermes.set(tasks=tasks)
    d = web.get("/api/kanban").json
    assert d["tasks"][0]["hint"] is None and d["statuses"][-1] == "neuartig"


def test_erledigen_ohne_notiz_mit_neuem_hermes(web, hermes):
    hermes.set(needs_result=True)
    assert act(web, make(web), "complete").json == {"status": "done"}
