"""Hinweis in die laufende Antwort, Kontext, Suche, Anheften und Export (v1.5.4)."""
import sqlite3

import pytest

from test_live import live, run, wait  # noqa: F401  (live ist eine Fixture)

SID = "20260101_000000_aaaaaa"


@pytest.fixture
def history(hermes):
    con = sqlite3.connect(hermes.home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT, source TEXT, title TEXT, started_at REAL, message_count INT)")
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, tool_name TEXT, timestamp REAL)")
    con.execute("INSERT INTO sessions VALUES (?, 'cli', 'Garten / Plan', 1000, 3)", (SID,))
    con.executemany("INSERT INTO messages (session_id, role, content, tool_name, timestamp) VALUES (?, ?, ?, ?, ?)", [
        (SID, "user", "Plane den Garten", None, 1000),
        (SID, "tool", "Datei gelesen\n\nUser guidance: nimm Rosen", "read_file", 1001),
        (SID, "assistant", "Hier ist die **Übersicht** zu 100% fertig", None, 1002)])
    con.commit()
    con.close()


def steer(web, job, text):
    return web.post(f"/api/chat/jobs/{job}/steer", json={"text": text})


def test_hinweis_kommt_an(live):  # noqa: F811
    kind, _, web, server = live
    job = run(web, "lang")
    wait(web, job, lambda j: j["live"]["segments"])
    assert steer(web, job, "  ").status_code == 409
    assert steer(web, job, "nein").status_code == 409                  # Hermes lehnt ab
    assert steer(web, job, "nimm Blau, tool").status_code == 200
    j = wait(web, job)
    assert j["reply"] == "Mit Hinweis"
    assert [(s["text"], s["read"]) for s in j["steers"]] == [("nimm Blau, tool", True)]
    assert steer(web, job, "zu spät").status_code == 409
    if server:
        assert dict(server.script.log)["session.steer"]["execution_generation"] == 7


def test_ungelesener_hinweis_wird_gemeldet(live):  # noqa: F811
    """stdio verliert den Hinweis, wenn kein Tool mehr folgt: Das Portal schickt ihn dann selbst."""
    kind, _, web, _ = live
    job = run(web, "lang")
    wait(web, job, lambda j: j["live"]["segments"])
    assert steer(web, job, "später").status_code == 200
    assert wait(web, job)["steers"][0]["read"] is (kind == "ws")


def test_kontext(live):  # noqa: F811
    web = live[2]
    j = wait(web, run(web, "hallo"))
    assert j["context"] == {"used": 53000, "max": 128000}


@pytest.mark.parametrize("query, found", [("übersicht", 1), ("ÜBERSICHT", 1), ("100%", 1), ("_", 0), ("gibt es nicht", 0)])
def test_suche(web, history, query, found):
    hits = web.get("/api/chat/search", query_string={"q": query}).json["hits"]
    assert len(hits) == found
    if found:
        assert hits[0]["id"] == SID and hits[0]["hit"]["message_id"] == 3


def test_anheften(web, hermes, history):
    def pinned():
        return [bool(s.get("pinned")) for s in web.get("/api/chat/sessions").json["sessions"]]
    url = f"/api/chat/sessions/{SID}/pin"
    assert pinned() == [False]
    assert web.post(url, json={"pinned": True}).status_code == 200 and pinned() == [True]      # altes Hermes: merkt sich das Portal
    assert web.post(url, json={"pinned": False}).status_code == 200 and pinned() == [False]
    hermes.set(pins=True)                                              # neues Hermes merkt es sich selbst
    assert web.post(url, json={"pinned": True}).status_code == 200 and pinned() == [False]


def test_export(web, history):
    r = web.get(f"/api/chat/sessions/{SID}/export")
    text = r.get_data(as_text=True)
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    assert text.startswith("# Garten / Plan") and "Plane den Garten" in text and "**Übersicht**" in text
    assert web.get("/api/chat/sessions/--x/export").status_code == 400
