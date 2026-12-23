"""Eine Antwort darf nie für immer als „arbeitet“ stehen bleiben (v1.5.3)."""
import json
import os
import sqlite3
import time

import pytest

import hermes_chat
import hermes_live
from test_live import live, run, wait  # noqa: F401  (live ist eine Fixture)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(hermes_live, "QUIET_AFTER", 0.3)
    monkeypatch.setattr(hermes_live, "QUIET_EVERY", 0.3)
    monkeypatch.setattr(hermes_live, "STOP_GRACE", 0.5)
    monkeypatch.setattr(hermes_chat, "STOP_LIMIT", 2.0)


def snapshot(job_id="0123456789ab", **data):
    """Schnappschuss, wie ihn ein früherer Portal-Prozess hinterlässt."""
    hermes_chat._JOB_DIR.mkdir(parents=True, exist_ok=True)
    f = hermes_chat._job_file(job_id)
    f.write_text(json.dumps({"job_id": job_id, "status": "running", "session_id": "alt_1", "message": "hallo",
                             "transport": "ws", "started": time.time() - 6800, "pid": os.getpid(), **data}))
    return f


def database(hermes, *messages):
    con = sqlite3.connect(hermes.home / "state.db")
    con.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT, source TEXT, title TEXT, started_at REAL, message_count INT)")
    con.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT,"
                " tool_calls TEXT, timestamp REAL)")
    con.execute("INSERT INTO sessions VALUES ('20260101_000000_live01', 'tui', NULL, ?, 1)", (time.time(),))
    for role, content, calls in messages:
        con.execute("INSERT INTO messages (session_id, role, content, tool_calls, timestamp) VALUES "
                    "('20260101_000000_live01', ?, ?, ?, ?)", (role, content, calls, time.time()))
    con.commit()
    con.close()


def test_neustart_mit_gleicher_pid(web):
    """Im Container bekommt der neue Prozess oft dieselbe PID wie der alte."""
    f = snapshot()
    try:
        j = web.get("/api/chat/jobs/0123456789ab?since=0").json
        assert j["status"] == "error" and "neu gestartet" in j["error"]
        assert web.post("/api/chat/jobs/0123456789ab/stop").status_code == 404
        assert hermes_chat.running_job_for("alt_1") is None
    finally:
        f.unlink()


def test_fremder_prozess_ohne_lebenszeichen(web):
    """Die PID gehört inzwischen einem anderen Programm: entscheidend ist das Lebenszeichen."""
    f = snapshot(pid=os.getppid())
    try:
        assert web.get("/api/chat/jobs/0123456789ab").json["status"] == "running"
        old = time.time() - hermes_chat.HEARTBEAT_LIMIT - 5
        os.utime(f, (old, old))
        assert web.get("/api/chat/jobs/0123456789ab").json["status"] == "error"
    finally:
        f.unlink()


def test_laufender_job_gibt_lebenszeichen(live, monkeypatch):  # noqa: F811
    web = live[2]
    monkeypatch.setattr(hermes_chat, "HEARTBEAT_EVERY", 0.5)
    job = run(web, "lang")
    wait(web, job, lambda j: j["live"]["segments"])
    time.sleep(2.5)                      # so lange schreibt der Live-Spiegel nichts mehr
    old = time.time() - 500
    os.utime(hermes_chat._job_file(job), (old, old))
    time.sleep(2)
    assert time.time() - hermes_chat._job_file(job).stat().st_mtime < 5
    web.post(f"/api/chat/jobs/{job}/stop")
    wait(web, job)


def test_verlorene_fertigmeldung(live, quick):  # noqa: F811
    """Hermes ist fertig, die Meldung kam nie an: Die Antwort kommt aus der Datenbank."""
    _, hermes, web, _ = live
    database(hermes, ("user", "lang", None), ("assistant", "Alles erledigt.", None))
    j = wait(web, run(web, "lang"))
    assert (j["status"], j["reply"]) == ("done", "Alles erledigt.")


def test_ohne_abschlussantwort_zaehlt_der_status(live, quick):  # noqa: F811
    """Letzter Eintrag ist ein Tool-Aufruf, Hermes meldet aber: arbeitet nicht mehr."""
    _, hermes, web, _ = live
    database(hermes, ("user", "lang ruht", None), ("assistant", "", '[{"name": "patch"}]'), ("tool", "ok", None))
    j = wait(web, run(web, "lang ruht"))
    assert j["status"] == "done" and j["notices"]


def test_fremde_ereignisse_schieben_nichts_auf(quick):
    turn = hermes_live.Turn(hermes_chat.ChatJob("x", None, None), None)
    turn.sid = "s1"
    event = lambda kind, sid: {"method": "event", "params": {"type": kind, "session_id": sid}}   # noqa: E731
    assert turn._is_progress(event("tool.start", "s1"))
    assert not turn._is_progress(event("tool.start", "andere"))
    assert not turn._is_progress(event("session.info", "s1"))
    assert not turn._is_progress({"id": 5, "result": {}})


def test_stille_allein_beendet_nichts(live, quick):  # noqa: F811
    """Ein Modell, das lange nachdenkt, darf nicht abgeschnitten werden."""
    _, hermes, web, _ = live
    database(hermes, ("user", "lang", None), ("assistant", "", '[{"name": "patch"}]'), ("tool", "ok", None))
    job = run(web, "lang")
    time.sleep(3)
    assert web.get(f"/api/chat/jobs/{job}").json["status"] == "running"
    web.post(f"/api/chat/jobs/{job}/stop")
    assert wait(web, job)["status"] == "stopped"


def test_alte_antwort_gilt_nicht_als_neue(live, quick):  # noqa: F811
    """Zweimal dieselbe Nachricht: Die Antwort auf die erste beendet die zweite nicht."""
    _, hermes, web, _ = live
    database(hermes, ("user", "lang", None), ("assistant", "alte Antwort", None))
    job = run(web, "lang", session_id="20260101_000000_live01")
    time.sleep(3)
    assert web.get(f"/api/chat/jobs/{job}").json["status"] == "running"
    web.post(f"/api/chat/jobs/{job}/stop")
    wait(web, job)


def test_stopp_trotz_haengender_verbindung(live, quick, monkeypatch):  # noqa: F811
    web = live[2]
    job = run(web, "lang")
    wait(web, job, lambda j: j["live"]["segments"])
    monkeypatch.setattr(hermes_live.Connection, "call", lambda *a: time.sleep(60))
    web.post(f"/api/chat/jobs/{job}/stop")
    assert wait(web, job, timeout=5)["status"] == "stopped"


def test_stopp_hat_eine_obergrenze(hermes, web, quick, monkeypatch):
    """Auch wenn der Prozess gar nicht mehr reagiert, wird der Chat wieder frei."""
    import hermes_client

    class Dead:
        def wait(self, timeout):
            time.sleep(6)
            return hermes_client.CmdResult(0, "zu spät", "")

        def stop(self):
            time.sleep(60)

    hermes.add_python(gateway=False)
    monkeypatch.setattr(hermes_client.HermesClient, "spawn", lambda *a, **k: Dead())
    job = run(web, "hallo", session_id="20260101_000000_abcdef")
    time.sleep(1.5)
    t = time.time()
    web.post(f"/api/chat/jobs/{job}/stop")
    assert time.time() - t < 1
    assert wait(web, job, timeout=5)["status"] == "stopped"
    assert hermes_chat.running_job_for("20260101_000000_abcdef") is None
    time.sleep(5)
    assert web.get(f"/api/chat/jobs/{job}").json["status"] == "stopped"


def test_absturz_im_portal_laesst_keinen_job_offen(hermes, web, monkeypatch):
    import hermes_client

    class Broken:
        def wait(self, timeout):
            raise OSError("kaputt")

    hermes.add_python(gateway=False)
    monkeypatch.setattr(hermes_client.HermesClient, "spawn", lambda *a, **k: Broken())
    j = wait(web, run(web, "hallo", session_id="20260101_000000_abcdef"), timeout=5)
    assert j["status"] == "error" and "kaputt" in j["error"]
