"""Kanban: Bedienung über die CLI, auch mit Versionen, die Fehler nur als Text melden."""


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
    assert (t["title"], t["preview"], t["status"], t["actions"]) == ("--Titel", "- Liste", "triage", ["specify", "archive"])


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
