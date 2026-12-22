"""Live-Antworten: Erkennung, beide Protokollwege, Rückfragen, Stopp und Rückfall."""
import base64
import hashlib
import json
import socket
import struct
import threading
import time

import pytest

from fake_gateway import Script


def run(web, text, **body):
    r = web.post("/api/chat/send", json={"message": text, **body})
    assert r.status_code == 200, r.json
    return r.json["job_id"]


def wait(web, job, until=lambda j: j["status"] != "running", timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        j = web.get(f"/api/chat/jobs/{job}?since=0").json
        if until(j):
            return j
        time.sleep(0.05)
    raise AssertionError(f"Zeit abgelaufen: {j}")


def open_ask(j):
    return next((s for s in j["live"]["segments"] if s["kind"] == "ask" and s["open"]), None)


class WsServer:
    """Kleiner WebSocket-Server, zerlegt Nachrichten absichtlich in Teile und schickt Pings."""

    def __init__(self):
        self.script = Script(ws=True)
        self.request = ""
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.url = "ws://127.0.0.1:%d/api/ws" % self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                self._client(conn)
            except (OSError, struct.error):
                pass
            conn.close()

    @staticmethod
    def _frame(conn, op, data, fin=True):
        n = len(data)
        head = bytes([(0x80 if fin else 0) | op])
        head += bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n)
        conn.sendall(head + data)

    def _client(self, conn):
        f = conn.makefile("rb")
        lines = []
        while (line := f.readline().strip()):
            lines.append(line.decode())
        self.request = "\n".join(lines)
        key = next(ln.split(": ")[1] for ln in lines if ln.startswith("Sec-WebSocket-Key"))
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        while True:
            b0, b1 = f.read(2)
            assert b1 & 0x80, "Client muss maskieren"
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", f.read(2))[0]
            mask = f.read(4)
            data = bytes(c ^ mask[i % 4] for i, c in enumerate(f.read(n)))
            if b0 & 0x0F == 8:
                return
            if b0 & 0x0F != 1:
                continue
            for out in self.script.handle(json.loads(data)):
                if out is None:
                    return
                raw = json.dumps(out).encode()
                self._frame(conn, 9, b"ping")
                self._frame(conn, 1, raw[:20], fin=False)
                self._frame(conn, 0, raw[20:])


@pytest.fixture(params=["stdio", "ws"])
def live(request, hermes, web):
    if request.param == "ws":
        server = WsServer()
        hermes.set(mode="ws", url=server.url)
        yield request.param, hermes, web, server
        server.sock.close()
    else:
        hermes.add_python()
        yield request.param, hermes, web, None


def test_streamt_und_filtert_fremde_sessions(live):
    kind, hermes, web, server = live
    assert web.get("/api/chat/live").json["transport"] == kind
    j = wait(web, run(web, "hallo"))
    assert (j["status"], j["reply"], j["transport"]) == ("done", "Hallo Welt", kind)
    assert [s["text"] for s in j["live"]["segments"]] == ["Hallo Welt"]
    assert j["session_id"] == "20260101_000000_live01"
    assert not any('"chat"' in c for c in hermes.log())
    if server:
        assert "ticket.abc" in server.request


def test_since_liefert_nur_aenderungen(live):
    web = live[2]
    j = wait(web, run(web, "hallo"))
    assert web.get(f"/api/chat/jobs/{j['job_id']}?since={j['live']['rev']}").json["live"]["segments"] == []


@pytest.mark.parametrize("choice", ["once", "deny"])
def test_rueckfrage_beantworten(live, choice):
    kind, _, web, server = live
    job = run(web, "gefahr")
    j = wait(web, job, open_ask)
    ask = open_ask(j)
    assert j["waiting"] and ask["command"] == "rm -rf x" and ask["choices"] == ["once", "deny"]
    url = f"/api/chat/jobs/{job}/answer"
    assert web.post(url, json={"ask": ask["ask"], "choice": "always"}).status_code == 409   # nicht angeboten
    assert web.post(url, json={"ask": "a99", "choice": "once"}).status_code == 409
    assert web.post(url, json={"ask": ask["ask"], "choice": choice}).status_code == 200
    j = wait(web, job)
    assert j["reply"] == "Fertig: " + choice and open_ask(j) is None
    tool = next(s for s in j["live"]["segments"] if s["kind"] == "tool")
    assert tool["done"] and choice in tool["result"]
    assert web.post(url, json={"ask": ask["ask"], "choice": choice}).status_code == 409      # nur einmal
    if server:
        sent = dict(server.script.log)["approval.respond"]
        assert sent["prompt_id"] == "p1" and sent["execution_generation"] == 7


def test_frage_als_server_anfrage(live):
    web = live[2]
    job = run(web, "frage")
    ask = open_ask(wait(web, job, open_ask))
    url = f"/api/chat/jobs/{job}/answer"
    assert web.post(url, json={"ask": ask["ask"], "answers": {}}).status_code == 409
    assert web.post(url, json={"ask": ask["ask"], "answers": {"q1": "grün"}}).status_code == 200
    assert wait(web, job)["reply"] == "Farbe grün"


def test_stopp(live):
    web = live[2]
    job = run(web, "lang")
    wait(web, job, lambda j: j["live"]["segments"])
    assert web.post(f"/api/chat/jobs/{job}/stop").status_code == 200
    assert wait(web, job)["status"] == "stopped"


def test_abbruch_fuehrt_nachricht_nicht_doppelt_aus(live):
    _, hermes, web, _ = live
    j = wait(web, run(web, "absturz"))
    assert j["status"] == "error" and "abgebrochen" in j["error"]
    assert not any('"chat"' in c for c in hermes.log())


def test_yolo_antwortet_selbst(live, monkeypatch):
    import config
    monkeypatch.setitem(config.get_config()._values, "chat_yolo", True)
    assert wait(live[2], run(live[2], "gefahr"))["reply"] == "Fertig: once"


def test_rueckfall_wenn_session_nicht_geht(live):
    """Vor dem Absenden abgelehnt: dieselbe Nachricht läuft genau einmal über die CLI."""
    _, hermes, web, _ = live
    j = wait(web, run(web, "hallo", session_id="weg_123"))
    assert (j["reply"], j["transport"]) == ("Antwort per CLI", "cli")
    assert sum('"chat"' in c for c in hermes.log()) == 1


def test_alte_version_nutzt_cli(hermes, web):
    hermes.add_python(gateway=False)
    d = web.get("/api/chat/live").json
    assert d["transport"] == "cli" and d["reason"]
    assert wait(web, run(web, "hallo"))["reply"] == "Antwort per CLI"


def test_abschaltbar(hermes, web, monkeypatch):
    import config
    hermes.add_python()
    monkeypatch.setitem(config.get_config()._values, "chat_live", False)
    assert wait(web, run(web, "hallo"))["transport"] == "cli"


def test_ticket_steht_nie_in_der_meldung(hermes, web):
    hermes.set(mode="ws", attach_error="kein Gateway")
    assert wait(web, run(web, "hallo"))["transport"] == "cli"
    reason = web.get("/api/chat/live").json["reason"]
    assert "kein Gateway" in reason and "GEHEIM" not in reason


def test_stdio_modell_und_arbeitsordner(hermes, web):
    """Modellwahl kommt an, und Dateien im Arbeitsordner werden nie als Modul geladen."""
    hermes.add_python()
    (hermes.work / "json.py").write_text("raise SystemExit('untergeschoben')")
    j = wait(web, run(web, "hallo", settings={"model": "modell-b", "provider": "x"}))
    assert j["transport"] == "stdio"
    line = next(c for c in hermes.log() if c.startswith("stdio"))
    assert "model=modell-b" in line and f"home={hermes.home}" in line


def test_stdio_denkstufe_nutzt_cli(hermes, web):
    hermes.add_python()
    j = wait(web, run(web, "hallo", settings={"reasoning": "high"}))
    assert j["transport"] == "cli" and any("--reasoning" in c for c in hermes.log())


def test_gleiche_erste_nachricht_landet_nicht_in_alter_session(hermes, web):
    """Eine neue Session wird nur unter denen gesucht, die seit dem Absenden entstanden sind."""
    import sqlite3

    import hermes_chat
    con = sqlite3.connect(hermes.home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT, source TEXT, title TEXT, started_at REAL, message_count INT)")
    con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, timestamp REAL)")
    now = time.time()
    for sid, ts in (("alt_1", now - 900), ("neu_1", now)):
        con.execute("INSERT INTO sessions VALUES (?, 'cli', NULL, ?, 1)", (sid, ts))
        con.execute("INSERT INTO messages (session_id, role, content, timestamp) VALUES (?, 'user', 'hallo', ?)", (sid, ts))
        con.commit()
        if sid == "alt_1":
            assert hermes_chat.find_session_for_prompt("hallo", now) is None
    con.close()
    assert hermes_chat.find_session_for_prompt("hallo", now) == "neu_1"
