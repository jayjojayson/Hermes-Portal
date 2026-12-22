#!/usr/bin/env python3
"""Hermes Portal – MCP-Server von Hermes verwalten (seit v1.4.9).

Hermes führt seine MCP-Server unter ``mcp_servers`` in ``config.yaml``. Dieses Modul
liest und ändert diesen Abschnitt auf dem Hermes-Host:

* Geheimnisse verlassen den Host nicht. Das Skript unten ersetzt sie schon dort durch
  Punkte; kommt ein solcher Wert unverändert zurück, bleibt der alte erhalten.
* Neue Tokens werden nur geschrieben, nie angezeigt. Sie landen wie bei
  ``hermes mcp add`` als ``MCP_<NAME>_API_KEY`` in ``.env``, in config.yaml steht nur
  ``Bearer ${MCP_<NAME>_API_KEY}``. Übergeben werden sie über stdin, damit sie nicht in
  der Prozessliste auftauchen.
* Geändert werden nur die betroffenen Zeilen. Kommentare und Reihenfolge der übrigen
  Datei bleiben, vorher entsteht ``config.yaml.portal-bak``. Ergibt die neue Datei nicht
  genau das Erwartete, wird nichts geschrieben.
"""
from __future__ import annotations

import json
import re
import threading
from typing import Any, Dict, List, Optional

from config import get_config
from hermes_client import get_client
from hermes_live import _hermes_pythons, _host_key

MASK = "••••••"

# Läuft auf dem Hermes-Host mit dem Python aus Hermes' Umgebung (dort gibt es PyYAML).
# Eine Zeile JSON auf stdin, eine Zeile JSON auf stdout.
_HOST_SCRIPT = r'''
import os, sys
sys.path[:] = [p for p in sys.path if p not in ("", os.getcwd())]
import json, re, tempfile
from urllib.parse import urlsplit, urlunsplit, parse_qsl
try:
    import yaml
except ImportError:
    sys.stdout.write("NOYAML\n"); sys.exit(3)

MASK = "\u2022" * 6
SECRET = re.compile(r"(key|token|secret|pass|pwd|auth|cred|cookie|session|private|bearer|jwt)", re.I)
REF = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*(:-)?\}")
DROP = object()

class Bad(Exception):
    pass

# ---- Verdecken --------------------------------------------------------------
def looks_random(s):
    return len(s) >= 20 and re.fullmatch(r"[A-Za-z0-9_\-+/=.~]+", s) is not None \
        and any(c.isdigit() for c in s) and any(c.isalpha() for c in s)

def mask_url(s):
    try:
        u = urlsplit(s)
    except ValueError:
        return MASK
    host = u.netloc.rsplit("@", 1)
    net = (MASK + "@" + host[1]) if len(host) == 2 else u.netloc
    path = "/".join(MASK if (p.startswith("private_") or looks_random(p)) and not REF.search(p) else p
                    for p in u.path.split("/"))
    query = "&".join(k + "=" + (v if REF.fullmatch(v) else MASK) for k, v in parse_qsl(u.query, True))
    return urlunsplit((u.scheme, net, path, query, MASK if looks_random(u.fragment) else u.fragment))

def mask_value(name, v):
    s = str(v)
    if REF.search(s) and not SECRET.search(REF.sub("", s)) and not looks_random(REF.sub("", s).strip()):
        return s
    if "://" in s:
        return mask_url(s)
    if REF.fullmatch(re.sub(r"^(Bearer|Basic|Token)\s+", "", s, flags=re.I)):
        return s
    if SECRET.search(name or "") or looks_random(s) or re.match(r"(Bearer|Basic|Token)\s", s, re.I):
        return MASK if s else ""
    return s

def mask_args(args):
    out, prev = [], ""
    for a in args:
        s = str(a)
        m = re.match(r"(--?[A-Za-z0-9_\-]+|[A-Za-z_][A-Za-z0-9_]*)=(.*)$", s, re.S)
        if m:
            out.append(m.group(1) + "=" + mask_value(m.group(1), m.group(2)))
        else:
            follows = prev if prev.startswith("-") and "=" not in prev and not s.startswith("-") else ""
            m = re.match(r"([A-Za-z\-]+):\s*(.+)$", s, re.S)      # z. B. --header "Authorization: Bearer x"
            if m and "://" not in s:
                out.append(m.group(1) + ": " + mask_value(m.group(1), m.group(2)))
            else:
                out.append(mask_value(follows, s))
        prev = s
    return out

# ---- YAML zeilengenau ändern ------------------------------------------------
def dump(key, value, indent):
    text = yaml.safe_dump({key: value}, default_flow_style=False, allow_unicode=True, sort_keys=False, width=10**6)
    return [" " * indent + ln if ln.strip() else ln for ln in text.splitlines()]

def find(node, key):
    for i, (k, v) in enumerate(node.value):
        if k.value == key:
            return i, k, v
    return None

def end_line(node, i, lines):
    k, v = node.value[i]
    if i + 1 < len(node.value):
        end = node.value[i + 1][0].start_mark.line
    else:
        m = v.end_mark
        end = m.line + 1 if m.line < len(lines) and lines[m.line][:m.column].strip() else m.line
    end = max(end, k.start_mark.line + 1)
    col = k.start_mark.column
    while end - 1 > k.start_mark.line:            # Leerzeilen/Kommentare gehören zum nächsten Eintrag
        ln = lines[end - 1]
        if ln.strip() and not (ln.lstrip().startswith("#") and len(ln) - len(ln.lstrip()) <= col):
            break
        end -= 1
    return end

def set_path(text, path, value):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    node = yaml.compose(text)
    if node is None:
        if value is DROP:
            return text
        for k in reversed(path[1:]):
            value = {k: value}
        return "\n".join(lines + dump(path[0], value, 0)) + "\n"
    if not isinstance(node, yaml.MappingNode) or node.flow_style:
        raise Bad("config.yaml hat einen unerwarteten Aufbau.")
    for depth, key in enumerate(path):
        hit = find(node, key)
        last = depth == len(path) - 1
        if hit is None:
            if value is DROP:
                return text
            for k in reversed(path[depth + 1:]):
                value = {k: value}
            at = end_line(node, len(node.value) - 1, lines)
            lines[at:at] = dump(key, value, node.value[0][0].start_mark.column)
            break
        i, k, v = hit
        if last or not isinstance(v, yaml.MappingNode) or v.flow_style or not v.value:
            if not last:
                # leer ({} oder nichts) oder einzeilig geschrieben: diesen Eintrag ganz neu schreiben
                cur = yaml.safe_load(text)
                for p in path[:depth + 1]:
                    cur = cur[p]
                cur = dict(cur) if isinstance(cur, dict) else {}
                inner = cur
                for p in path[depth + 1:-1]:
                    inner[p] = dict(inner[p]) if isinstance(inner.get(p), dict) else {}
                    inner = inner[p]
                if value is DROP:
                    inner.pop(path[-1], None)
                else:
                    inner[path[-1]] = value
                value = cur
            s, e, col = k.start_mark.line, end_line(node, i, lines), k.start_mark.column
            if lines[s][:col].strip():
                raise Bad("config.yaml hat einen unerwarteten Aufbau.")
            if value is DROP:
                if len(node.value) == 1 and depth:      # der letzte Eintrag: leeres Mapping stehen lassen
                    return set_path(text, path[:-1], {})
                lines[s:e] = []
            else:
                lines[s:e] = dump(key, value, col)
            break
        node = v
    return "\n".join(lines) + "\n"

# ---- Dateien ----------------------------------------------------------------
def write(path, text, mode):
    path = os.path.realpath(path)
    st = None
    try:
        st = os.stat(path)
        mode = st.st_mode & 0o7777
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".portal-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if st is not None and hasattr(os, "chown"):
            try:
                os.chown(tmp, st.st_uid, st.st_gid)
            except OSError:
                pass
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise

def read(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return ""

def env_names(text):
    return {m.group(1) for m in re.finditer(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*\S", text, re.M)}

def set_env(path, key, value):
    text = read(path)
    pat = re.compile(r"^[ \t]*(?:export[ \t]+)?" + re.escape(key) + r"[ \t]*=.*(?:\r?\n|$)", re.M)
    text = pat.sub("", text)
    if value is not None:
        if text and not text.endswith("\n"):
            text += "\n"
        text += key + "=" + value + "\n"
    write(path, text, 0o600)

# ---- Ablauf -----------------------------------------------------------------
req = json.loads(sys.stdin.readline())
home = req["home"]
cfg_path, env_path = os.path.join(home, "config.yaml"), os.path.join(home, ".env")

def env_key(name):
    return "MCP_" + re.sub(r"[^A-Z0-9]", "_", name.upper()) + "_API_KEY"

def load():
    text = read(cfg_path)
    data = yaml.safe_load(text)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise Bad("config.yaml hat einen unerwarteten Aufbau.")
    return text, data

def servers_of(data):
    s = data.get("mcp_servers")
    return s if isinstance(s, dict) else {}

def token_state(srv, name, envs):
    hdr = next((str(v) for k, v in (srv.get("headers") or {}).items() if str(k).lower() == "authorization"), "")
    if not hdr:
        return "none"
    m = re.search(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", hdr)
    if m:
        return "stored" if m.group(1) in envs or os.environ.get(m.group(1)) else "missing"
    return "plain"

def show(name, srv, envs):
    srv = srv if isinstance(srv, dict) else {}
    on = srv.get("enabled", True)
    tools = srv.get("tools") if isinstance(srv.get("tools"), dict) else {}
    known = {"url", "headers", "command", "args", "env", "enabled", "transport", "timeout", "connect_timeout",
             "tools", "ssl_verify"}
    headers = {str(k): v for k, v in (srv.get("headers") or {}).items()}
    return {
        "name": name, "enabled": not (on is False or str(on).lower() in ("false", "0", "no", "off")),
        "type": "stdio" if srv.get("command") and not srv.get("url") else ("sse" if srv.get("transport") == "sse" else "http"),
        "url": mask_value("", srv.get("url") or ""), "token": token_state(srv, name, envs),
        "headers": [[k, mask_value(k, v)] for k, v in headers.items() if k.lower() != "authorization"],
        "command": str(srv.get("command") or ""), "args": mask_args(srv.get("args") or []),
        "env": [[str(k), mask_value(str(k), v)] for k, v in (srv.get("env") or {}).items()],
        "timeout": srv.get("timeout"), "ssl_verify": srv.get("ssl_verify", True) is not False,
        "include": [str(t) for t in tools.get("include") or []], "exclude": [str(t) for t in tools.get("exclude") or []],
        "extra": sorted(str(k) for k in srv if k not in known),
    }

def unmask(new, old, masked, what):
    """Ein verdeckter Wert, der unverändert zurückkommt, meint den alten."""
    if MASK not in new:
        return new
    if old is not None and new == masked:
        return old
    raise Bad("Bitte den verdeckten Wert bei \u201e%s\u201c ganz neu eintragen oder unver\u00e4ndert lassen." % what)

def pairs(new, old):
    out = {}
    for k, v in new:
        o = old.get(k)
        out[k] = unmask(v, o, None if o is None else mask_value(k, o), k)
        if o is not None and str(o) == out[k]:
            out[k] = o                        # Zahl bleibt Zahl
    return out

def save(req):
    text, data = load()
    name, new = req["name"], req["server"]
    old = servers_of(data).get(name)
    if req["create"] and old is not None:
        raise Bad("Einen Server mit diesem Namen gibt es schon.")
    if not req["create"] and not isinstance(old, dict):
        raise Bad("Diesen Server gibt es in config.yaml nicht (mehr).")
    old = old or {}
    ch = {}
    old_headers = {str(k): v for k, v in (old.get("headers") or {}).items()}
    if new["type"] == "stdio":
        rest, args = list(zip(mask_args(old.get("args") or []), old.get("args") or [])), []
        for a in new["args"]:
            hit = next((p for p in rest if p[0] == a), None)
            if hit:
                rest.remove(hit)
            args.append(hit[1] if hit else unmask(a, None, None, "Argumente"))
        ch.update(command=new["command"], args=args or DROP, env=pairs(new["env"], old.get("env") or {}) or DROP,
                  url=DROP, headers=DROP, transport=DROP, ssl_verify=DROP)
    else:
        headers = pairs(new["headers"], old_headers)
        auth = next((k for k in old_headers if k.lower() == "authorization"), "Authorization")
        if req.get("token"):
            headers = {auth: "Bearer ${" + env_key(name) + "}", **headers}
        elif auth in old_headers and not req.get("clear_token"):
            headers = {auth: old_headers[auth], **headers}
        ch.update(url=unmask(new["url"], old.get("url"), mask_value("", old.get("url") or ""), "URL"),
                  headers=headers or DROP, transport="sse" if new["type"] == "sse" else
                  (DROP if old.get("transport") == "sse" else old.get("transport", DROP)),
                  ssl_verify=False if not new["ssl_verify"] else (DROP if old.get("ssl_verify") is False else old.get("ssl_verify", DROP)),
                  command=DROP, args=DROP, env=DROP)
    ch["timeout"] = DROP if new["timeout"] is None else new["timeout"]
    if new["enabled"] != show(name, old, set())["enabled"]:
        ch["enabled"] = new["enabled"]
    tools = dict(old.get("tools") or {})
    for k in ("include", "exclude"):
        if new[k]:
            tools[k] = new[k]
        elif tools.get(k):
            tools.pop(k)
    ch["tools"] = tools or DROP
    want = {k: v for k, v in old.items() if ch.get(k) is not DROP}
    want.update({k: v for k, v in ch.items() if v is not DROP})
    if req["create"]:
        text2 = set_path(text, ["mcp_servers", name], want)
    else:
        text2 = text
        for k, v in ch.items():
            if v is DROP and k in old or v is not DROP and (k not in old or old[k] != v):
                text2 = set_path(text2, ["mcp_servers", name, k], v)
    commit(text, text2, data, name, want)
    if req.get("token"):
        set_env(env_path, env_key(name), req["token"])
    elif req.get("clear_token"):
        drop_env(name, text2)

def drop_env(name, text):
    if env_key(name) not in text and env_key(name) in env_names(read(env_path)):
        set_env(env_path, env_key(name), None)

def commit(old_text, new_text, data, name, want):
    expected = dict(data)
    srv = dict(servers_of(data))
    if want is DROP:
        srv.pop(name, None)
    else:
        srv[name] = want
    expected["mcp_servers"] = srv
    try:
        got = yaml.safe_load(new_text)
    except yaml.YAMLError:
        got = None
    if got != expected:
        raise Bad("Dieser Abschnitt in config.yaml ist ungew\u00f6hnlich geschrieben. Es wurde nichts ge\u00e4ndert, "
                  "bitte direkt in der Datei bearbeiten.")
    if new_text == old_text:
        return
    if old_text:
        write(cfg_path + ".portal-bak", old_text, 0o600)
    write(cfg_path, new_text, 0o600)

def main():
    op = req["op"]
    if op == "save":
        save(req)
    elif op in ("toggle", "delete"):
        text, data = load()
        old = servers_of(data).get(req["name"])
        if old is None:
            raise Bad("Diesen Server gibt es in config.yaml nicht (mehr).")
        if op == "toggle":
            commit(text, set_path(text, ["mcp_servers", req["name"], "enabled"], req["enabled"]), data, req["name"],
                   {**old, "enabled": req["enabled"]})
        else:
            new = set_path(text, ["mcp_servers", req["name"]], DROP)
            commit(text, new, data, req["name"], DROP)
            drop_env(req["name"], new)
    text, data = load()
    envs = env_names(read(env_path))
    return {"ok": True, "path": cfg_path, "servers": [show(str(k), v, envs) for k, v in servers_of(data).items()]}

try:
    res = main()
except Bad as ex:
    res = {"error": str(ex)}
except yaml.YAMLError as ex:
    mark = getattr(ex, "problem_mark", None)
    res = {"error": "config.yaml enth\u00e4lt einen Fehler" + (" in Zeile %d." % (mark.line + 1) if mark else ".")}
except OSError as ex:
    res = {"error": "Datei nicht les- oder schreibbar: %s" % ex.strerror}
sys.stdout.write(json.dumps(res) + "\n")
'''

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{1,100}$")
_PY: Dict[str, str] = {}
_LOCK = threading.Lock()


class McpError(Exception):
    """Fehler mit verständlichem Text für die Oberfläche."""


def _host(req: Dict[str, Any]) -> Dict[str, Any]:
    client = get_client()
    key = _host_key()
    req = {**req, "home": get_config().hermes_home}
    line = json.dumps(req).encode("utf-8") + b"\n"
    with _LOCK:                     # nie zwei Änderungen gleichzeitig
        for py in ([_PY[key]] if key in _PY else _hermes_pythons()):
            try:
                stream = client.open_stream([py, "-c", _HOST_SCRIPT])
            except FileNotFoundError:
                continue
            except Exception as ex:
                raise McpError(f"Hermes-Host nicht erreichbar: {ex}")
            watchdog = threading.Timer(40, stream.close, kwargs={"grace": 0})
            watchdog.start()
            out = b""
            try:
                stream.write(line)
                while True:
                    chunk = stream.read()
                    if not chunk:
                        break
                    out += chunk
            except OSError:
                pass
            finally:
                watchdog.cancel()
                stream.close()
            last = out.decode("utf-8", errors="replace").strip().splitlines()[-1:] or [""]
            if last[0].startswith("{"):
                _PY[key] = py
                data = json.loads(last[0])
                if data.get("error"):
                    raise McpError(data["error"])
                return data
        _PY.pop(key, None)
    raise McpError("Auf dem Hermes-Host wurde kein passendes Python gefunden. Ist Hermes installiert und "
                   "unter Einstellungen → App der richtige Hermes-Ordner eingetragen?")


def _text(value: Any, limit: int, what: str) -> str:
    text = str(value if value is not None else "").strip()
    if len(text) > limit or re.search(r"[\x00-\x08\x0b-\x1f\x7f]", text):
        raise McpError(f"Ungültige Angabe: {what}")
    return text


def _pairs(raw: Any, what: str) -> List[List[str]]:
    out = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise McpError(f"Ungültige Angabe: {what}")
        key, val = _text(item[0], 100, what), _text(item[1], 8000, what)
        if not key and not val:
            continue
        if not _KEY_RE.match(key):
            raise McpError(f"Ungültiger Name bei {what}: {key[:40] or '(leer)'}")
        out.append([key, val])
    return out


def _clean(raw: Any) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    kind = raw.get("type")
    if kind not in ("http", "sse", "stdio"):
        raise McpError("Bitte die Verbindungsart wählen.")
    srv: Dict[str, Any] = {"type": kind, "enabled": raw.get("enabled") is not False,
                           "ssl_verify": raw.get("ssl_verify") is not False}
    if kind == "stdio":
        srv["command"] = _text(raw.get("command"), 1000, "Befehl")
        if not srv["command"]:
            raise McpError("Bitte den Befehl angeben, mit dem der Server startet.")
        srv["args"] = [a for a in (_text(a, 4000, "Argumente") for a in raw.get("args") or []) if a]
        srv["env"] = _pairs(raw.get("env"), "Umgebungsvariablen")
    else:
        srv["url"] = _text(raw.get("url"), 2000, "URL")
        if not re.match(r"^(https?://\S+|\$\{\w+\}\S*)$", srv["url"]):
            raise McpError("Bitte eine Adresse mit http:// oder https:// angeben.")
        srv["headers"] = [p for p in _pairs(raw.get("headers"), "Header") if p[0].lower() != "authorization"]
    timeout = raw.get("timeout")
    if timeout in (None, ""):
        srv["timeout"] = None
    else:
        try:
            num = float(timeout)
        except (TypeError, ValueError):
            num = 0
        if not 1 <= num <= 7200:
            raise McpError("Der Timeout muss zwischen 1 und 7200 Sekunden liegen.")
        srv["timeout"] = int(num) if num == int(num) else num
    for key in ("include", "exclude"):
        srv[key] = [t for t in (_text(t, 200, "Tools") for t in raw.get(key) or []) if t]
    return srv


def _name(value: Any) -> str:
    name = _text(value, 64, "Name")
    if not name:
        raise McpError("Bitte einen Namen angeben.")
    return name


def list_servers() -> Dict[str, Any]:
    return _host({"op": "list"})


def save_server(name: str, server: Any, *, create: bool, token: str = "", clear_token: bool = False) -> Dict[str, Any]:
    name = _name(name)
    if create and not _NAME_RE.match(name):
        raise McpError("Der Name darf nur Buchstaben, Ziffern, Binde- und Unterstriche enthalten.")
    srv = _clean(server)
    token = re.sub(r"^bearer\s+", "", str(token or "").strip(), flags=re.I)
    if token and not re.match(r"^[A-Za-z0-9_\-.~+/=:|]{4,8000}$", token):
        raise McpError("Der Token enthält unerlaubte Zeichen (z. B. Leerzeichen).")
    return _host({"op": "save", "name": name, "server": srv, "create": create,
                  "token": token if srv["type"] != "stdio" else "", "clear_token": bool(clear_token)})


def toggle_server(name: str, enabled: bool) -> Dict[str, Any]:
    return _host({"op": "toggle", "name": _name(name), "enabled": bool(enabled)})


def delete_server(name: str) -> Dict[str, Any]:
    return _host({"op": "delete", "name": _name(name)})


def _redact(text: str) -> str:
    """Entfernt alles aus der Testausgabe, was nach Zugangsdaten aussieht."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    lines = []
    for line in text.splitlines():
        if re.match(r"\s*[\w\-]*(authorization|token|key|secret|cookie)[\w\-]*\s*[:=]", line, re.I):
            continue
        line = re.sub(r"(?i)\b(bearer|basic|token)\s+\S+", r"\1 " + MASK, line)
        line = re.sub(r"(https?://)[^/\s@]+@", r"\1" + MASK + "@", line)
        line = re.sub(r"private_[A-Za-z0-9_\-]+", MASK, line)
        line = re.sub(r"([?&][^=\s&]+=)[^&\s]+", r"\1" + MASK, line)
        lines.append(re.sub(r"(?=[A-Za-z0-9_\-.]*\d)(?=[A-Za-z0-9_\-.]*[A-Za-z])[A-Za-z0-9_\-.]{32,}", MASK, line).rstrip())
    return "\n".join(ln for ln in lines if ln.strip())[:6000]


def test_server(name: str) -> Dict[str, Any]:
    """``hermes mcp test``: verbindet sich wirklich und listet die Tools auf."""
    name = _name(name)
    if name.startswith("-"):
        raise McpError("Ungültiger Name")
    res = get_client().hermes(["mcp", "test", name], timeout=90)
    # stderr enthält oft nur Abbruchmeldungen von Python, die niemandem helfen
    out = _redact((res.stdout or "").strip() or (res.stderr or ""))
    # Ältere Versionen melden auch bei einem Fehler Exit-Code 0
    ok: Optional[bool] = res.ok and "✗" not in out and "✓" in out
    return {"ok": bool(ok), "output": out or f"Exit-Code {res.returncode}"}
