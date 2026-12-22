"""CPU- und RAM-Verlauf des Hermes-Rechners für das Dashboard (v1.5.1).

Ein Hintergrund-Thread liest einmal pro Minute ``/proc/stat`` und
``/proc/meminfo`` über :mod:`hermes_client` (lokal oder per SSH) und merkt sich
die letzten 24 Stunden. Alle zehn Minuten wird der Stand gespeichert, damit er
einen Neustart des Portals übersteht, ohne eine SD-Karte ständig zu beschreiben.

Auf Rechnern ohne ``/proc`` (macOS, Windows) bleibt der Verlauf leer.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from typing import Optional, Tuple

from config import DATA_DIR, get_config
from hermes_client import get_client

INTERVAL = 60                 # Sekunden zwischen zwei Messungen
KEEP = 24 * 3600              # so weit reicht der Verlauf zurück
SAVE_EVERY = 600
MAX_PAUSE = 300               # Hermes-Rechner nicht erreichbar: höchstens so lange warten
MAX_POINTS = 240              # mehr Punkte löst das Diagramm nicht auf
HISTORY_FILE = DATA_DIR / "system_history.json"

_LOCK = threading.Lock()
_POINTS: deque = deque()      # (Zeit, CPU %, RAM %)
_STATE = {"host": None, "cpu": None, "ram_total_gb": None, "saved": 0.0, "thread": None}


def parse_cpu(raw: Optional[str]) -> Optional[Tuple[int, int]]:
    """(Leerlauf, gesamt) aus ``/proc/stat``; erst die Differenz zweier Werte ergibt Prozent."""
    try:
        vals = [int(x) for x in raw.splitlines()[0].split()[1:9]]
    except (AttributeError, IndexError, ValueError):
        return None
    if len(vals) < 4:
        return None
    return vals[3] + (vals[4] if len(vals) > 4 else 0), sum(vals)


def cpu_percent(before, after) -> Optional[float]:
    if not before or not after or after[1] <= before[1]:
        return None           # auch nach einem Neustart: Die Zähler beginnen wieder bei 0
    total = after[1] - before[1]
    return round(min(100.0, max(0.0, 100.0 * (total - (after[0] - before[0])) / total)), 1)


def parse_ram(raw: Optional[str]) -> Optional[Tuple[float, float, float]]:
    """(Prozent, belegt GB, gesamt GB) aus ``/proc/meminfo``."""
    info = {}
    for line in (raw or "").splitlines():
        key, _, rest = line.partition(":")
        value = rest.split()
        if value and value[0].isdigit():
            info[key] = int(value[0])
    total = info.get("MemTotal", 0)
    if not total:
        return None
    used = max(0, total - info.get("MemAvailable", info.get("MemFree", 0)))
    return round(100.0 * used / total, 1), round(used / 1024 / 1024, 1), round(total / 1024 / 1024, 1)


def _host() -> str:
    cfg = get_config()
    return "local" if cfg.connection_mode != "ssh" else f"ssh:{cfg.agent_host}"


def _load() -> None:
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        points = [(int(t), cpu, ram) for t, cpu, ram in data["points"]]
        host, total = data["host"], data.get("ram_total_gb")
    except (OSError, ValueError, KeyError, TypeError):
        return
    with _LOCK:
        _POINTS.clear()
        _POINTS.extend(points)
        _STATE.update(host=host, ram_total_gb=total)


def _save(now: float) -> None:
    with _LOCK:
        data = {"host": _STATE["host"], "ram_total_gb": _STATE["ram_total_gb"], "points": list(_POINTS)}
    tmp = HISTORY_FILE.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, HISTORY_FILE)
    except OSError:
        pass                  # Verlauf ist nicht kritisch
    _STATE["saved"] = now


def sample(now: Optional[float] = None) -> bool:
    """Eine Messung. ``False``, wenn der Hermes-Rechner keine Werte liefert."""
    now = time.time() if now is None else now
    host = _host()
    if host == "ssh:":
        return False          # noch nicht eingerichtet
    client = get_client()
    if host != _STATE["host"]:
        with _LOCK:           # anderer Rechner: Die alten Werte gehören nicht dazu
            _POINTS.clear()
            _STATE.update(host=host, cpu=None, ram_total_gb=None)
    before = _STATE["cpu"]
    after = parse_cpu(client.read_text("/proc/stat"))
    if after and not before:
        before = after
        time.sleep(0.5)
        after = parse_cpu(client.read_text("/proc/stat"))
    _STATE["cpu"] = after
    # Durchschnitt seit der letzten Messung, kein Zufallstreffer
    cpu = cpu_percent(before, after)
    ram = parse_ram(client.read_text("/proc/meminfo"))
    if cpu is None and ram is None:
        return False
    with _LOCK:
        if ram:
            _STATE["ram_total_gb"] = ram[2]
        _POINTS.append((int(now), cpu, ram[0] if ram else None))
        while _POINTS and _POINTS[0][0] < now - KEEP:
            _POINTS.popleft()
    if now - _STATE["saved"] >= SAVE_EVERY:
        _save(now)
    return True


def _run() -> None:
    _load()
    pause = INTERVAL
    while True:
        try:
            ok = sample()
        except Exception:
            ok = False
        if not ok:
            _STATE["cpu"] = None
        pause = INTERVAL if ok else min(MAX_PAUSE, pause * 2)
        time.sleep(pause)


def start() -> None:
    """Startet die Aufzeichnung einmal pro Prozess. ``HP_SYSTEM_HISTORY=0`` schaltet sie ab."""
    if _STATE["thread"] or os.environ.get("HP_SYSTEM_HISTORY") == "0":
        return
    _STATE["thread"] = threading.Thread(target=_run, name="system-history", daemon=True)
    _STATE["thread"].start()


def history(minutes: int, now: Optional[float] = None) -> dict:
    """Verlauf der letzten ``minutes`` Minuten, für das Diagramm zusammengefasst.

    Jeder Punkt enthält Durchschnitt und Spitze seines Abschnitts, damit kurze
    Lastspitzen in der 24-Stunden-Ansicht nicht verschwinden.
    """
    now = int(time.time() if now is None else now)
    minutes = max(5, min(KEEP // 60, minutes))
    start_ts = now - minutes * 60
    with _LOCK:
        same = _STATE["host"] == _host()
        points = [p for p in _POINTS if p[0] >= start_ts] if same else []
        total = _STATE["ram_total_gb"] if same else None
    # Ganze Vielfache des Messabstands, damit jeder Abschnitt gleich viele Werte enthält
    step = INTERVAL * -(-minutes * 60 // (MAX_POINTS * INTERVAL))
    buckets: dict = {}
    for p in points:
        buckets.setdefault((p[0] - start_ts) // step, []).append(p)

    def condense(values):
        values = [v for v in values if v is not None]
        return [round(sum(values) / len(values), 1), max(values)] if values else None

    def summary(col):
        known = [(p[col], p[0]) for p in points if p[col] is not None]
        if not known:
            return None
        peak = max(known)
        return {"now": known[-1][0], "avg": round(sum(v for v, _ in known) / len(known), 1),
                "max": peak[0], "max_ts": peak[1]}

    return {
        "start": start_ts, "end": now, "step": step, "ram_total_gb": total,
        "points": [{"ts": b[-1][0], "cpu": condense([p[1] for p in b]), "ram": condense([p[2] for p in b])}
                   for _, b in sorted(buckets.items())],
        "cpu": summary(1), "ram": summary(2),
    }
