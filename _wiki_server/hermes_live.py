#!/usr/bin/env python3
"""Hermes Portal – Live-Antworten im Chat über das Hermes-Gateway (seit v1.4.9).

Bis v1.4.8 startete das Portal für jede Nachricht ``hermes chat -q`` und zeigte die
Antwort erst, wenn sie fertig war. Dieses Modul spricht stattdessen das Protokoll,
das auch die Hermes-Oberfläche im Terminal benutzt: Text, Tool-Aufrufe und Rückfragen
kommen, während Hermes arbeitet.

Je nach Hermes-Version gibt es drei Wege, die automatisch erkannt werden:

``ws``     Hermes ab 0.23: ``hermes gateway attach`` liefert eine WebSocket-Adresse mit
           Einmal-Ticket. Im SSH-Mode läuft die Verbindung durch den SSH-Kanal, auf der
           VM muss dafür nichts geöffnet werden.
``stdio``  Ältere Versionen (geprüft mit 0.16 und 0.19): Das Portal startet
           ``tui_gateway.entry`` und spricht über stdin/stdout.
``cli``    Alles andere: wie bisher ``hermes chat -q`` ohne Live-Anzeige.

Eine Nachricht wird nie doppelt ausgeführt: Auf den alten Weg wird nur gewechselt,
solange Hermes die Nachricht noch nicht angenommen hat.

Die Idee, das Gateway für den Portal-Chat zu nutzen, stammt aus dem Fork von
BWC4WIFE (https://github.com/BWC4WIFE/Hermes-Portal); der Code hier ist neu.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import queue
import re
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

from config import get_config
from hermes_client import get_client

RESULT_LIMIT = 4000          # Zeichen eines Tool-Ergebnisses in der Live-Ansicht
DETECT_TTL = 600             # Sekunden, die die Erkennung gültig bleibt
STOP_GRACE = 8.0             # so lange darf Hermes nach „Stopp“ noch aufräumen
QUIET_AFTER = 60.0           # so lange ohne Nachricht von Hermes, dann nachfragen (v1.5.3)
QUIET_EVERY = 30.0           # Abstand der Nachfragen, solange es still bleibt
LINGER = 15.0                # Prozess nach einer neuen Session offen halten (Titel)
START_TIMEOUT = 90.0         # erster Start des Gateways kann dauern


class LiveUnavailable(Exception):
    """Live geht gerade nicht; die Nachricht wurde Hermes noch NICHT übergeben."""


class LiveSkip(LiveUnavailable):
    """Nur diese Nachricht geht nicht live (die nächste vielleicht wieder)."""


class LiveClosed(Exception):
    """Verbindung zu Hermes ist abgebrochen."""


# ---------------------------------------------------------------------------
# WebSocket (nur das Nötigste, damit keine neue Abhängigkeit dazukommt)
# ---------------------------------------------------------------------------

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_WS_MAX = 32 * 1024 * 1024


class WebSocket:
    """Kleiner WebSocket-Client (RFC 6455) auf einem Socket oder SSH-Kanal."""

    def __init__(self, sock, host: str, path: str, protocols: List[str]):
        self.sock = sock
        self._buf = b""
        self._send_lock = threading.Lock()
        key = base64.b64encode(os.urandom(16)).decode()
        head = [f"GET {path} HTTP/1.1", f"Host: {host}", "Upgrade: websocket",
                "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
        if protocols:
            head.append("Sec-WebSocket-Protocol: " + ", ".join(protocols))
        sock.sendall(("\r\n".join(head) + "\r\n\r\n").encode("latin-1"))
        while b"\r\n\r\n" not in self._buf:
            self._fill()
            if len(self._buf) > 65536:
                raise LiveClosed("ungültige Antwort des Gateways")
        raw, self._buf = self._buf.split(b"\r\n\r\n", 1)
        lines = raw.decode("latin-1").split("\r\n")
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        expected = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode()).digest()).decode()
        if " 101" not in lines[0] or headers.get("sec-websocket-accept") != expected:
            raise LiveClosed("Gateway lehnt die Verbindung ab: " + lines[0][:120])

    def _fill(self) -> None:
        chunk = self.sock.recv(65536)
        if not chunk:
            raise LiveClosed("Verbindung beendet")
        self._buf += chunk

    def _take(self, n: int) -> bytes:
        while len(self._buf) < n:
            self._fill()
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _frame(self, opcode: int, data: bytes) -> None:
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        # XOR über große Zahlen ist deutlich schneller als Byte für Byte
        pad = (mask * (n // 4 + 1))[:n]
        body = (int.from_bytes(data, "big") ^ int.from_bytes(pad, "big")).to_bytes(n, "big") if n else b""
        with self._send_lock:
            self.sock.sendall(head + mask + body)

    def send(self, text: str) -> None:
        self._frame(0x1, text.encode("utf-8"))

    def recv(self) -> str:
        """Nächste vollständige Textnachricht; Ping/Pong wird nebenbei erledigt."""
        parts: List[bytes] = []
        while True:
            b0, b1 = self._take(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._take(8))[0]
            if n > _WS_MAX:
                raise LiveClosed("Nachricht des Gateways ist zu groß")
            mask = self._take(4) if b1 & 0x80 else b""
            data = self._take(n)
            if mask:
                data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
            op = b0 & 0x0F
            if op == 0x8:
                raise LiveClosed("Gateway hat die Verbindung geschlossen")
            if op == 0x9:
                self._frame(0xA, data)
                continue
            if op == 0xA:
                continue
            parts.append(data)
            if b0 & 0x80:
                return b"".join(parts).decode("utf-8", errors="replace")

    def close(self) -> None:
        try:
            self._frame(0x8, struct.pack(">H", 1000))
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Verbindung: JSON-RPC über stdio oder WebSocket
# ---------------------------------------------------------------------------


class Connection:
    """Nachrichten von/zu Hermes. ``get()`` liefert die nächste oder ``None``."""

    kind = ""

    def __init__(self) -> None:
        self._in: "queue.Queue[Any]" = queue.Queue()
        self._id = 0
        self._id_lock = threading.Lock()
        self.closed = False

    def _start_reader(self) -> None:
        threading.Thread(target=self._reader, daemon=True, name=f"live-{self.kind}").start()

    def _reader(self) -> None:
        reason = ""
        try:
            self._read_loop()
        except Exception as ex:
            reason = str(ex)
        self._in.put(LiveClosed(reason or self.close_reason()))

    def _feed(self, line: str) -> None:
        try:
            frame = json.loads(line)
        except ValueError:
            return
        if isinstance(frame, dict):
            self._in.put(frame)

    def call(self, method: str, params: Dict[str, Any], before: Optional[Callable[[int], None]] = None) -> int:
        """Schickt eine Anfrage. ``before(id)`` läuft vor dem Senden, falls ein anderer Thread die Antwort liest."""
        with self._id_lock:
            self._id += 1
            rid = self._id
        if before:
            before(rid)
        self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        return rid

    def get(self, timeout: float) -> Optional[Dict[str, Any]]:
        try:
            item = self._in.get(timeout=max(0.0, timeout))
        except queue.Empty:
            return None
        if isinstance(item, Exception):
            self._in.put(item)      # auch der nächste Aufruf soll es erfahren
            raise item
        return item

    # von den Unterklassen
    def _read_loop(self) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    def send(self, obj: Dict[str, Any]) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    def close(self, wait: bool = False) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    def close_reason(self) -> str:
        return "Verbindung zu Hermes beendet"


class WsConnection(Connection):
    kind = "ws"

    def __init__(self, ws: WebSocket):
        super().__init__()
        self.ws = ws
        self._start_reader()

    def _read_loop(self) -> None:
        while True:
            self._feed(self.ws.recv())

    def send(self, obj: Dict[str, Any]) -> None:
        try:
            self.ws.send(json.dumps(obj, ensure_ascii=False))
        except Exception as ex:
            raise LiveClosed(str(ex))

    def close(self, wait: bool = False) -> None:
        self.closed = True
        self.ws.close()


class StdioConnection(Connection):
    kind = "stdio"

    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self._write_lock = threading.Lock()
        self._start_reader()

    def _read_loop(self) -> None:
        buf = b""
        while True:
            chunk = self.stream.read()
            if not chunk:
                return
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for line in lines:
                self._feed(line.decode("utf-8", errors="replace"))

    def send(self, obj: Dict[str, Any]) -> None:
        try:
            with self._write_lock:
                self.stream.write(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")
        except Exception as ex:
            raise LiveClosed(str(ex))

    def close(self, wait: bool = False) -> None:
        self.closed = True
        self.stream.close(wait=wait)

    def close_reason(self) -> str:
        time.sleep(0.2)             # stderr läuft in einem eigenen Thread nach
        tail = self.stream.stderr_tail().splitlines()
        return tail[-1][:300] if tail else "Hermes hat sich beendet"


# ---------------------------------------------------------------------------
# Erkennung
# ---------------------------------------------------------------------------

# Läuft auf dem Hermes-Host mit dem Python aus Hermes' eigener Umgebung.
_PROBE = r"""
import os, sys
sys.path[:] = [p for p in sys.path if p not in ("", os.getcwd())]
import importlib.util as u, json
out = {"tui": False, "root": "", "version": ""}
cli = u.find_spec("hermes_cli")
if cli and cli.origin:
    root = os.path.dirname(os.path.dirname(cli.origin))
    if u.find_spec("tui_gateway") is None and os.path.isdir(os.path.join(root, "tui_gateway")):
        out["root"] = root
        sys.path.insert(0, root)
    out["tui"] = u.find_spec("tui_gateway") is not None and u.find_spec("tui_gateway.entry") is not None
    # Ab 0.19 lässt sich das Modell einer bestehenden Session umstellen, ohne den Standard zu ändern
    try:
        with open(os.path.join(os.path.dirname(cli.origin), "model_switch.py"), encoding="utf-8") as f:
            out["model_flag"] = "--session" in f.read()
    except OSError:
        pass
print(json.dumps(out))
"""

# Startet das stdio-Gateway. Der Arbeitsordner fliegt aus sys.path, damit dort
# liegende Dateien (z. B. json.py im Austausch-Ordner) nie als Modul geladen werden.
_BOOT = r"""
import os, sys
sys.path[:] = [p for p in sys.path if p not in ("", os.getcwd())]
import json, runpy
opts = json.loads(sys.argv[1])
if opts.get("root"):
    sys.path.insert(0, opts["root"])
    old = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = opts["root"] + (os.pathsep + old if old else "")
os.environ.update(opts.get("env") or {})
if opts.get("home") and os.path.isdir(opts["home"]):
    os.environ.setdefault("HERMES_HOME", opts["home"])
sys.argv = ["tui_gateway.entry"]
runpy.run_module("tui_gateway.entry", run_name="__main__", alter_sys=True)
"""

_DETECT: Dict[str, Any] = {"key": "", "at": 0.0, "value": None}
_DETECT_LOCK = threading.Lock()


def _host_key() -> str:
    cfg = get_config()
    return f"{get_client().mode}:{cfg.agent_host}:{cfg.hermes_bin}:{cfg.hermes_home}"


def _json_line(text: str) -> Optional[Dict[str, Any]]:
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
                return data if isinstance(data, dict) else None
            except ValueError:
                return None
    return None


# Gibt mögliche Python-Pfade zeilenweise aus: $1 = Hermes-Befehl, $2 = Hermes-Ordner.
# Neuere Hermes-Versionen (ab 1.0) haben kein venv mehr im Programmordner. Sie legen je
# Installation eine Umgebung unter installs/<Schlüssel>/environments/ an und notieren die
# gültige in facts.json. Der Schlüssel ist der SHA-256 des Programmordners.
_FIND_PYTHONS = r"""
recorded() {
  [ -f "$1" ] || return 0
  tr -d '\n' < "$1" | grep -o '"environment"[^"]*"[^"]*"' | sed 's/.*"\([^"]*\)"$/\1/' | while IFS= read -r e; do
    [ -x "$e/bin/python" ] && echo "$e/bin/python"
  done
}
root=$(cd "$2/hermes-agent" 2>/dev/null && pwd -P)
if [ -n "$root" ]; then
  key=$(printf %s "$root" | { sha256sum 2>/dev/null || shasum -a 256; } | cut -c1-16)
  recorded "$2/installs/$key/facts.json"
fi
p=$(command -v "$1")
if [ -n "$p" ]; then
  p=$(readlink -f "$p" 2>/dev/null || echo "$p")
  d=$(dirname "$p"); [ -x "$d/python" ] && echo "$d/python"
  # Das Startskript von pip/uv verrät das richtige Python in der ersten Zeile.
  head -c 300 "$p" | head -n 1 | sed -n "s/^#! *//p"
  sed -n "s/^ *exec *\"\{0,1\}\([^\" ]*\/\)hermes[\" ].*/\1python/p" "$p" 2>/dev/null | head -n 1
fi
for f in "$2"/installs/*/facts.json; do recorded "$f"; done
exit 0
"""


def _hermes_pythons() -> List[str]:
    """Mögliche Python-Pfade von Hermes, der wahrscheinlichste zuerst."""
    cfg = get_config()
    home = cfg.hermes_home.rstrip("/")
    found: List[str] = []
    res = get_client().run(["sh", "-c", _FIND_PYTHONS, "sh", cfg.hermes_bin, home], timeout=15)
    for line in (res.stdout or "").splitlines():
        cand = line.strip()
        if cand.startswith("/") and "python" in cand.rsplit("/", 1)[-1] and " " not in cand:
            found.append(cand)
    found += [f"{home}/hermes-agent/venv/bin/python", f"{home}/hermes-agent/.venv/bin/python", "python3"]
    return list(dict.fromkeys(found))


def _detect() -> Dict[str, Any]:
    client = get_client()
    res = client.hermes(["gateway", "tickets", "--probe", "--json"], timeout=30)
    if res.returncode == 127:
        return {"transport": "cli", "reason": "Hermes-Befehl nicht gefunden"}
    probe = _json_line(res.stdout) if res.ok else None
    if probe and "interactive" in (probe.get("purposes") or []):
        return {"transport": "ws", "reason": ""}
    for py in _hermes_pythons():
        info = _json_line(client.run([py, "-c", _PROBE], timeout=30).stdout)
        if info and info.get("tui"):
            return {"transport": "stdio", "reason": "", "python": py,
                    "root": info.get("root", ""), "model_flag": bool(info.get("model_flag"))}
    return {"transport": "cli", "reason": "Diese Hermes-Version bietet keine Live-Schnittstelle"}


def detect(refresh: bool = False) -> Dict[str, Any]:
    """Welchen Weg kann diese Hermes-Installation? Ergebnis wird 10 Minuten gemerkt."""
    if not get_config().get("chat_live", True):
        return {"transport": "cli", "reason": "In den Einstellungen ausgeschaltet"}
    with _DETECT_LOCK:
        key = _host_key()
        if (not refresh and _DETECT["key"] == key and _DETECT["value"]
                and time.time() - _DETECT["at"] < DETECT_TTL):
            return dict(_DETECT["value"])
        try:
            value = _detect()
        except Exception as ex:
            return {"transport": "cli", "reason": f"Prüfung fehlgeschlagen: {ex}"}
        _DETECT.update(key=key, at=time.time(), value=value)
        return dict(value)


def _mark_broken(reason: str) -> None:
    """Nach einem Fehlstart eine Weile direkt den alten Weg nehmen."""
    with _DETECT_LOCK:
        _DETECT.update(key=_host_key(), at=time.time(), value={"transport": "cli", "reason": reason})


# ---------------------------------------------------------------------------
# Verlauf eines laufenden Jobs für den Browser
# ---------------------------------------------------------------------------


class LiveLog:
    """Abschnitte der laufenden Antwort: Text, Gedanken, Tools, Rückfragen.

    Jeder Abschnitt trägt die Revision seiner letzten Änderung. Der Browser fragt
    mit ``since`` und bekommt nur, was sich seitdem geändert hat.
    """

    def __init__(self) -> None:
        self.rev = 0
        self.segments: List[Dict[str, Any]] = []
        self.lock = threading.RLock()

    def _touch(self, seg: Dict[str, Any]) -> None:
        self.rev += 1
        seg["rev"] = self.rev

    def add(self, kind: str, **data: Any) -> Dict[str, Any]:
        with self.lock:
            seg = {"i": len(self.segments), "kind": kind, **data}
            self.segments.append(seg)
            self._touch(seg)
            return seg

    def update(self, seg: Dict[str, Any], **data: Any) -> None:
        with self.lock:
            seg.update(data)
            self._touch(seg)

    def append(self, kind: str, text: str) -> None:
        if not text:
            return
        with self.lock:
            last = self.segments[-1] if self.segments else None
            if last is not None and last["kind"] == kind:
                last["text"] += text
                self._touch(last)
            else:
                self.add(kind, text=text)

    def since(self, rev: int) -> Dict[str, Any]:
        with self.lock:
            return {"rev": self.rev, "segments": [dict(s) for s in self.segments if s["rev"] > rev]}


# ---------------------------------------------------------------------------
# Eine Nachricht live ausführen
# ---------------------------------------------------------------------------

_LINGERING: Dict[str, Connection] = {}
_LINGER_LOCK = threading.Lock()


def _linger(session_id: str, conn: Connection) -> None:
    """Hält den Hermes-Prozess kurz offen, damit er der neuen Session noch einen Titel gibt."""
    with _LINGER_LOCK:
        _LINGERING[session_id] = conn

    def _wait():
        end = time.time() + LINGER
        try:
            while time.time() < end and not conn.closed:
                conn.get(min(1.0, max(0.05, end - time.time())))
        except LiveClosed:
            pass
        with _LINGER_LOCK:
            if _LINGERING.get(session_id) is conn:
                _LINGERING.pop(session_id, None)
        if not conn.closed:
            conn.close()
    threading.Thread(target=_wait, daemon=True, name="live-linger").start()


def _end_linger(session_id: Optional[str]) -> None:
    with _LINGER_LOCK:
        conn = _LINGERING.pop(session_id, None) if session_id else None
    if conn is not None and not conn.closed:
        conn.close(wait=True)


def _open_ws() -> Connection:
    client = get_client()
    res = client.hermes(["gateway", "attach", "--json", "--start"], timeout=int(START_TIMEOUT))
    info = _json_line(res.stdout) or {}
    url, protocols = info.get("url"), info.get("protocols") or []
    if info.get("state") != "ready" or not url:
        # Nur Felder ausgeben, in denen kein Ticket stehen kann
        raise LiveUnavailable("Gateway ist nicht bereit: " + str(
            info.get("detail") or info.get("reason_code") or info.get("state") or f"Exit-Code {res.returncode}")[:200])
    parts = urlsplit(str(url))
    if parts.scheme != "ws" or not parts.hostname:
        raise LiveUnavailable("Unbekannte Gateway-Adresse")
    port = parts.port or 80
    sock = client.open_tcp(parts.hostname, port, timeout=15)
    try:
        sock.settimeout(20)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        ws = WebSocket(sock, f"{parts.hostname}:{port}", path, [str(p) for p in protocols])
        sock.settimeout(None)
    except Exception:
        sock.close()
        raise
    return WsConnection(ws)


def _open_stdio(info: Dict[str, Any], job) -> Connection:
    env: Dict[str, str] = {}
    if job.settings.get("model"):
        env["HERMES_MODEL"] = job.settings["model"]
        if job.settings.get("provider"):
            env["HERMES_TUI_PROVIDER"] = job.settings["provider"]
    if get_config().get("chat_yolo", False):
        env["HERMES_YOLO_MODE"] = "1"       # dasselbe wie ``hermes --yolo``
    opts = json.dumps({"root": info.get("root", ""), "env": env, "home": get_config().hermes_home})
    stream = get_client().open_stream([info["python"], "-c", _BOOT, opts], cwd=job.cwd)
    return StdioConnection(stream)


class Turn:
    """Führt genau eine Nachricht über eine offene Verbindung aus."""

    def __init__(self, job, conn: Connection, info: Optional[Dict[str, Any]] = None):
        self.job = job
        self.info = info or {}
        self.conn = conn
        self.log: LiveLog = job.live
        self.sid = ""                    # Session-ID innerhalb der Verbindung
        self.admission: Optional[str] = None
        self.generation: Any = None
        self.accepted = False
        self.tools: Dict[str, Dict[str, Any]] = {}
        self.asks: Dict[str, Callable[[Dict[str, Any]], None]] = {}
        self._early: List[Dict[str, Any]] = []
        self._ask_no = 0
        self._ask_lock = threading.Lock()
        self._sent: Dict[int, str] = {}
        self._status_ids: set = set()    # offene Nachfragen „arbeitest du noch?“
        self._idle = 0                   # wie oft in Folge Hermes „nein“ gesagt hat
        self._answer: Optional[Dict[str, Any]] = None     # fertige Antwort laut Datenbank
        self._answer_seen = 0
        self._checking = False
        self._replies: Dict[int, Dict[str, Any]] = {}     # Antworten, auf die ein anderer Thread wartet

    # -- Aufbau ---------------------------------------------------------
    def _result(self, rid: int, timeout: float) -> Dict[str, Any]:
        """Wartet auf die Antwort zu ``rid``; Ereignisse dazwischen werden aufgehoben."""
        end = time.time() + timeout
        while time.time() < end:
            if self.job._stop_requested and not self.accepted:
                raise LiveClosed("gestoppt")
            frame = self.conn.get(min(0.5, end - time.time()))
            if frame is None:
                continue
            if frame.get("id") == rid and "method" not in frame:
                if frame.get("error"):
                    raise LiveUnavailable(_err_text(frame["error"]))
                res = frame.get("result")
                return res if isinstance(res, dict) else {}
            self._early.append(frame)
        raise LiveUnavailable("Hermes hat nicht rechtzeitig geantwortet")

    def _wait_ready(self) -> None:
        end = time.time() + START_TIMEOUT
        while time.time() < end:
            if self.job._stop_requested:
                raise LiveClosed("gestoppt")
            frame = self.conn.get(min(0.5, end - time.time()))
            if frame and (frame.get("params") or {}).get("type") == "gateway.ready":
                return
        raise LiveUnavailable("Hermes ist nicht rechtzeitig gestartet")

    def start(self) -> None:
        job, conn = self.job, self.conn
        ws = conn.kind == "ws"
        st = job.settings
        if not ws:
            self._wait_ready()
        if not job.is_new:
            rid = conn.call("session.resume", {"session_id": job.session_id})
        else:
            params: Dict[str, Any] = {}
            if job.cwd:
                params["cwd"] = job.cwd
            if ws:
                params["source"] = "tui"
                params.update({k: st[k] for k in ("model", "provider", "reasoning") if st.get(k)})
            rid = conn.call("session.create", params)
        res = self._result(rid, START_TIMEOUT)
        self.sid = str(res.get("session_id") or "")
        if not self.sid:
            raise LiveUnavailable("Hermes hat keine Session geöffnet")
        stored = str(res.get("stored_session_id") or res.get("session_key") or (self.sid if ws else ""))
        if job.is_new and stored:
            job.session_id = stored
        if not ws and not job.is_new and st.get("model"):
            self._ensure_model(res.get("info"), st)
        self._early.clear()             # alles davor gehört nicht zu dieser Nachricht

        params = {"session_id": self.sid, "text": job.message}
        if ws:
            params["submission_id"] = "portal-" + job.id
            if st.get("model") or st.get("reasoning"):
                params["model_override"] = {k: st[k] for k in ("model", "provider", "reasoning") if st.get(k)}
        # Ab hier darf nicht mehr auf den alten Weg gewechselt werden, außer Hermes
        # lehnt die Nachricht ausdrücklich ab.
        self.accepted = True
        rid = conn.call("prompt.submit", params)
        try:
            receipt = self._result(rid, 60)
        except LiveUnavailable as ex:
            if "rechtzeitig" not in str(ex):
                self.accepted = False
                raise
            receipt = {}                # keine Quittung, aber vielleicht läuft es schon
        self.admission = receipt.get("admission_id")

    def _ensure_model(self, info: Any, st: Dict[str, str]) -> None:
        """Neuere stdio-Versionen setzen Sessions mit ihrem gespeicherten Modell fort."""
        now = info.get("model") if isinstance(info, dict) else None
        if now == st["model"]:
            return
        if not self.info.get("model_flag"):
            raise LiveSkip("Modellwechsel in dieser Session geht nur über hermes chat")
        value = st["model"] + (f" --provider {st['provider']}" if st.get("provider") else "") + " --session"
        rid = self.conn.call("config.set", {"session_id": self.sid, "key": "model", "value": value})
        try:
            self._result(rid, 60)
        except LiveUnavailable as ex:
            raise LiveSkip(str(ex))

    # -- Ablauf ---------------------------------------------------------
    def run(self, timeout: float) -> None:
        job = self.job
        deadline = time.time() + timeout
        stop_at: Optional[float] = None
        early, self._early = self._early, []
        for frame in early:
            if self._handle(frame):
                return
        last = heard = checked = time.time()
        while True:
            if job._stop_requested and stop_at is None:
                stop_at = time.time() + STOP_GRACE
                # Eigener Thread: Hängt die Verbindung, darf das den Stopp nicht aufhalten
                threading.Thread(target=self.interrupt, daemon=True, name="live-interrupt").start()
            frame = self.conn.get(0.3)
            now = time.time()
            if frame is not None and self._is_progress(frame):
                heard = checked = now
                self._idle = self._answer_seen = 0
            elif self.asks:
                heard = checked = now           # Hermes wartet auf den Menschen
            elif now - heard > QUIET_AFTER and now - checked > QUIET_EVERY and not self._checking:
                checked = now
                self._checking = True
                threading.Thread(target=self._check, daemon=True, name="live-check").start()
            if self.asks:
                deadline += now - last          # Wartezeit auf den Menschen zählt nicht
            last = now
            if frame is not None and self._handle(frame):
                return
            if stop_at is None and (self._idle >= 2 or self._answer_seen >= 2):
                self._complete_missed()
                return
            if stop_at is not None and now > stop_at:
                job.status = "stopped"
                return
            if now > deadline:
                self.interrupt()
                job.status = "error"
                job.error = (f"⏱ Hermes hat länger als {int(timeout)}s gebraucht, die Anfrage wurde abgebrochen. "
                             "Den Timeout kannst du unter **Settings → 🛰️ App → Chat-Timeout** erhöhen.")
                return

    # -- Fertigmeldung verpasst? (v1.5.3) --------------------------------
    def _check(self) -> None:
        """Fragt nach, wenn es lange still ist. Läuft in einem eigenen Thread.

        Stille allein beendet nichts, ein Modell kann lange nachdenken. Beendet wird erst,
        wenn Hermes zweimal „arbeitet nicht“ meldet oder die fertige Antwort bei zwei
        Nachfragen in der Datenbank steht und dazwischen nichts mehr kam.
        """
        try:
            answer = self.job.stored_answer()
            if answer and self._answer and answer["id"] == self._answer["id"]:
                self._answer_seen += 1
            else:
                self._answer_seen = 1 if answer else 0
            self._answer = answer
            self._status_ids.add(self.conn.call("session.status", {"session_id": self.sid}))
        except Exception:
            pass                        # nur eine Nachfrage, der Chat läuft ohne sie weiter
        finally:
            self._checking = False

    def _is_progress(self, frame: Dict[str, Any]) -> bool:
        """Zeigt diese Nachricht, dass Hermes an unserer Antwort arbeitet?"""
        params = frame.get("params") if isinstance(frame.get("params"), dict) else {}
        return bool(frame.get("method")) and self._mine(params) and params.get("type") != "session.info"

    def _status_reply(self, frame: Dict[str, Any]) -> None:
        self._status_ids.discard(frame.get("id"))
        res = frame.get("result")
        m = re.search(r"Agent Running:\s*(Yes|No)\b", str(res.get("output") or "")) if isinstance(res, dict) else None
        if m:                           # andere Versionen antworten anders: dann zählt nur die Datenbank
            self._idle = self._idle + 1 if m.group(1) == "No" else 0

    def _complete_missed(self) -> None:
        text = (self._answer or {}).get("content") or ""
        self._complete(text, "complete", {})
        self.job.notices.append("Hermes war schon fertig, die Meldung darüber kam aber nicht an."
                                + ("" if text else " Eine Abschlussantwort hat Hermes nicht gespeichert."))

    def interrupt(self) -> None:
        params: Dict[str, Any] = {"session_id": self.sid}
        if self.conn.kind == "ws" and self.generation is not None:
            params["execution_generation"] = self.generation
        try:
            self.conn.call("session.interrupt", params)
        except Exception:
            pass

    def _mine(self, params: Dict[str, Any]) -> bool:
        sid = params.get("session_id")
        if sid and sid != self.sid:
            return False
        payload = params.get("payload") if isinstance(params.get("payload"), dict) else {}
        adm = params.get("admission_id") or payload.get("admission_id")
        return not (adm and self.admission and adm != self.admission)

    def _handle(self, frame: Dict[str, Any]) -> bool:
        """Verarbeitet eine Nachricht; ``True`` = Antwort ist fertig."""
        method = frame.get("method")
        params = frame.get("params") if isinstance(frame.get("params"), dict) else {}
        if method and method != "event":
            if "id" in frame:
                self._server_request(method, frame["id"], params)
            elif method in ("request.cancel", "approval.cancelled"):
                self._drop_asks()
            return False
        if not method:
            if frame.get("id") in self._status_ids:
                self._status_reply(frame)
                return False
            waiting = self._replies.get(frame.get("id"))
            if waiting is not None:
                waiting["frame"] = frame
                res = frame.get("result")
                if isinstance(res, dict) and res.get("status") == "queued":
                    # Hier, in der Reihenfolge der Ereignisse: Das nächste Tool oder die fertige
                    # Antwort folgt oft sofort und muss den Hinweis schon kennen.
                    self.job.steers.append({"text": waiting["text"], "read": False, "at": time.time()})
                    self.log.add("steer", text=waiting["text"])
                waiting["done"].set()
                return False
            if frame.get("error") and frame.get("id") in self._sent:
                self.log.add("note", text="⚠️ " + _err_text(frame["error"]))
            return False
        if not self._mine(params):
            return False
        if params.get("execution_generation") is not None:
            self.generation = params["execution_generation"]
        data = params.get("payload") if isinstance(params.get("payload"), dict) else {}
        return self._event(str(params.get("type") or ""), data)

    def _event(self, kind: str, data: Dict[str, Any]) -> bool:
        log, job = self.log, self.job
        text = str(data.get("text") or "")
        if kind == "message.delta":
            if self.asks:
                self._drop_asks()
            log.append("text", text)
        elif kind == "message.interim":
            if not data.get("already_streamed"):
                log.append("text", text)
        elif kind == "reasoning.delta":
            log.append("reasoning", text)
        elif kind == "tool.start":
            tid = str(data.get("tool_id") or len(self.tools))
            self.tools[tid] = log.add("tool", name=str(data.get("name") or "Tool"),
                                      info=str(data.get("context") or "")[:500], done=False, result="", seconds=None)
        elif kind == "tool.complete":
            tid = str(data.get("tool_id") or "")
            seg = self.tools.get(tid) or log.add("tool", name=str(data.get("name") or "Tool"), info="",
                                                 done=False, result="", seconds=None)
            result = data.get("result")
            if result is None:
                result = data.get("result_text") or data.get("summary") or ""
            if not isinstance(result, str):
                result = json.dumps(result, ensure_ascii=False)
            for s in job.steers:
                s["read"] = True        # nach jedem Tool gibt Hermes offene Hinweise weiter
            log.update(seg, done=True, result=result[:RESULT_LIMIT], seconds=data.get("duration_s"))
        elif kind == "approval.request":
            self._ask_approval(data, lambda choice: self._respond("approval.respond", data, {"choice": choice}))
        elif kind == "clarify.request":
            qid = str(data.get("prompt_id") or data.get("request_id") or "q0")
            self._ask_clarify([{"qid": qid, "question": data.get("question"), "choices": data.get("choices")}],
                              lambda ans: self._respond("clarify.respond", data, {"answer": ans.get(qid, "")}))
        elif kind in ("approval.settled", "clarify.settled"):
            self._drop_asks()
        elif kind == "sudo.request":
            self._respond("sudo.respond", data, {"password": ""})
            log.add("note", text="🔒 Hermes wollte ein sudo-Passwort. Das Portal gibt keine Passwörter weiter.")
        elif kind == "secret.request":
            self._respond("secret.respond", data, {"value": ""})
            log.add("note", text="🔒 Hermes wollte ein Geheimnis abfragen. Bitte hinterlege es direkt in Hermes "
                                 "(`hermes setup` oder `.env`).")
        elif kind == "error":
            job.status = "error"
            job.error = "⚠️ " + (str(data.get("message") or text) or "Hermes meldet einen Fehler")[:1500]
            return True
        elif kind == "message.complete":
            self._complete(text, str(data.get("status") or "complete"), data)
            return True
        return False

    def _complete(self, text: str, status: str, data: Dict[str, Any]) -> None:
        job, log = self.job, self.log
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        try:
            used, limit = int(usage.get("context_used") or 0), int(usage.get("context_max") or 0)
        except (TypeError, ValueError):
            used = limit = 0
        if used > 0 and limit > 0:
            job.context = {"used": used, "max": limit}
        if job.steers:
            job.check_steers()          # vor dem Status, der Browser fragt danach nicht mehr nach
        self._drop_asks()
        if status == "interrupted" or job._stop_requested:
            job.status, job.reply = "stopped", text
            return
        streamed = [s for s in log.segments if s["kind"] == "text"]
        if text and (not streamed or streamed[-1]["i"] < max((s["i"] for s in log.segments if s["kind"] == "tool"),
                                                             default=-1)):
            log.add("text", text=text)      # Anbieter ohne Streaming
        if status == "error":
            job.status = "error"
            job.error = "⚠️ " + (text or str(data.get("error") or "") or "Hermes meldet einen Fehler")[:1500]
            return
        job.status = "done"
        job.reply = text or (streamed[-1]["text"] if streamed else "")

    # -- Hinweis in die laufende Antwort (v1.5.4) ------------------------
    def steer(self, text: str) -> Optional[str]:
        """Hermes liest den Hinweis nach dem nächsten Tool, ohne die Arbeit abzubrechen.
        Liefert einen Fehlertext oder ``None``."""
        text = text.strip()[:20000]
        if not text:
            return "Bitte einen Text eingeben."
        if not self.accepted or self.job._stop_requested:
            return "Hermes nimmt gerade keinen Hinweis an."
        params: Dict[str, Any] = {"session_id": self.sid, "text": text}
        if self.conn.kind == "ws" and self.generation is not None:
            params["execution_generation"] = self.generation
        slot: Dict[str, Any] = {"done": threading.Event(), "text": text}
        try:
            rid = self.conn.call("session.steer", params, before=lambda n: self._replies.__setitem__(n, slot))
        except LiveClosed:
            return "Die Verbindung zu Hermes ist abgebrochen."
        try:
            if not slot["done"].wait(15):
                return "Hermes hat den Hinweis nicht bestätigt."
        finally:
            self._replies.pop(rid, None)
        frame = slot["frame"]
        result = frame.get("result") if isinstance(frame.get("result"), dict) else {}
        if frame.get("error") or result.get("status") != "queued":
            return "Hermes hat den Hinweis nicht angenommen" + (
                ": " + _err_text(frame["error"]) if frame.get("error") else ".")
        return None

    # -- Rückfragen -----------------------------------------------------
    def _respond(self, method: str, data: Dict[str, Any], extra: Dict[str, Any]) -> None:
        params: Dict[str, Any] = {"session_id": self.sid, **extra}
        for key in ("request_id", "prompt_id", "execution_generation"):
            if data.get(key) is not None:
                params[key] = data[key]
        if self.conn.kind == "ws" and "execution_generation" not in params and self.generation is not None:
            params["execution_generation"] = self.generation
        self._sent[self.conn.call(method, params)] = method

    def _server_request(self, method: str, rid: Any, params: Dict[str, Any]) -> None:
        """Zwischenversionen stellen Rückfragen als Anfrage an den Client."""
        def reply(result: Dict[str, Any]) -> None:
            self.conn.send({"jsonrpc": "2.0", "id": rid, "result": result})
        data = params.get("payload") if isinstance(params.get("payload"), dict) else params
        if method == "approval":
            self._ask_approval(data, lambda choice: reply({"choice": choice}))
        elif method == "clarify":
            self._ask_clarify([q for q in data.get("questions") or [] if isinstance(q, dict)],
                              lambda ans: reply({"answers": ans}))
        else:
            self.conn.send({"jsonrpc": "2.0", "id": rid,
                            "error": {"code": -32601, "message": "not supported by Hermes Portal"}})

    def _new_ask(self, send: Callable[[Dict[str, Any]], None], **seg: Any) -> None:
        with self._ask_lock:
            self._ask_no += 1
            ask_id = f"a{self._ask_no}"
            self.asks[ask_id] = send
        self.log.add("ask", ask=ask_id, open=True, answer="", **seg)

    def _ask_approval(self, data: Dict[str, Any], send: Callable[[str], None]) -> None:
        choices = [str(c) for c in data.get("choices") or [] if isinstance(c, str)] or ["once", "session", "always", "deny"]
        command = str(data.get("command") or "")
        if get_config().get("chat_yolo", False) and "once" in choices:
            send("once")
            self.log.add("note", text="⚡ Automatisch erlaubt (Yolo): `" + command[:200].replace("`", "'") + "`")
            return
        self._new_ask(lambda a: send(a["choice"]), type="approval", command=command[:4000],
                      text=str(data.get("description") or "")[:1000], choices=choices)

    def _ask_clarify(self, questions: List[Dict[str, Any]], send: Callable[[Dict[str, str]], None]) -> None:
        qs = []
        for n, q in enumerate(questions):
            opts = []
            for c in q.get("choices") or []:
                opts.append(str(c.get("label") or c.get("value") or "") if isinstance(c, dict) else str(c))
            qs.append({"qid": str(q.get("qid") or q.get("id") or f"q{n}"),
                       "question": str(q.get("question") or "")[:4000], "choices": [o for o in opts if o]})
        self._new_ask(lambda a: send(a["answers"]), type="clarify", questions=qs)

    def waiting(self) -> bool:
        return bool(self.asks)

    def _drop_asks(self) -> None:
        """Hermes arbeitet weiter → offene Rückfragen sind erledigt oder abgelaufen."""
        with self._ask_lock:
            self.asks.clear()
        for seg in self.log.segments:
            if seg["kind"] == "ask" and seg["open"]:
                self.log.update(seg, open=False, answer=seg["answer"] or "expired")

    def answer(self, ask_id: str, answer: Dict[str, Any]) -> Optional[str]:
        """Antwort aus dem Browser weitergeben. Liefert einen Fehlertext oder ``None``."""
        seg = next((s for s in self.log.segments if s.get("ask") == ask_id), None)
        if seg is None:
            return "Diese Rückfrage gibt es nicht."
        if seg["type"] == "approval":
            choice = str(answer.get("choice") or "")
            if choice not in seg["choices"]:
                return "Diese Auswahl ist hier nicht möglich."
            clean: Dict[str, Any] = {"choice": choice}
            shown = choice
        else:
            raw = answer.get("answers") if isinstance(answer.get("answers"), dict) else {}
            answers = {q["qid"]: str(raw.get(q["qid"]) or "").strip()[:4000] for q in seg["questions"]}
            if not any(answers.values()):
                return "Bitte eine Antwort eingeben."
            clean, shown = {"answers": answers}, " · ".join(a for a in answers.values() if a)
        with self._ask_lock:
            send = self.asks.pop(ask_id, None)
        if send is None:
            return "Diese Rückfrage ist schon erledigt oder abgelaufen."
        try:
            send(clean)
        except LiveClosed:
            return "Die Verbindung zu Hermes ist abgebrochen."
        self.log.update(seg, open=False, answer=shown)
        return None


def _err_text(err: Any) -> str:
    msg = str(err.get("message") or "") if isinstance(err, dict) else str(err)
    return re.sub(r"\s+", " ", msg).strip()[:400] or "unbekannter Fehler"


def run_turn(job, timeout: float, on_open: Optional[Callable[[], None]] = None) -> bool:
    """Führt ``job`` live aus. ``False`` = bitte den alten Weg (``hermes chat -q``) nehmen."""
    info = detect()
    if info["transport"] == "cli":
        return False
    if info["transport"] == "stdio" and job.settings.get("reasoning"):
        # Ältere Versionen kennen die Denkstufe hier nur global; die Session-Wahl
        # respektiert dort nur ``hermes chat --reasoning``.
        return False
    if job._stop_requested:
        job.status = "stopped"
        return True
    conn: Optional[Connection] = None
    turn: Optional[Turn] = None
    keep = False
    was_new = job.is_new
    job.live_pending = True
    try:
        if not was_new:
            _end_linger(job.session_id)
        conn = _open_ws() if info["transport"] == "ws" else _open_stdio(info, job)
        turn = Turn(job, conn, info)
        job._turn = turn
        job.remember_last_message()
        turn.start()
        job.transport = conn.kind
        if on_open:
            on_open()
        turn.run(timeout)
        keep = conn.kind == "stdio" and was_new and job.status == "done" and bool(job.session_id)
        return True
    except Exception as ex:
        if job._stop_requested:
            job.status = "stopped"
            return True
        if turn is not None and turn.accepted:
            job.status = "error"
            job.error = ("⚠️ Die Live-Verbindung zu Hermes ist abgebrochen (" + str(ex)[:300] + "). "
                         "Falls Hermes weiterarbeitet, erscheint die Antwort gleich hier im Verlauf.")
            return True
        if was_new:
            job.session_id = None
        if not isinstance(ex, LiveSkip):
            _mark_broken(f"Live-Verbindung fehlgeschlagen: {str(ex)[:300]}")
        if conn is not None:            # nie zwei Hermes-Prozesse gleichzeitig an einer Session
            conn.close(wait=True)
        return False
    finally:
        job._turn = None
        job.live_pending = False
        if turn is not None:
            turn._drop_asks()
        if conn is not None and not conn.closed:
            if keep:
                _linger(job.session_id, conn)
            else:
                conn.close()
