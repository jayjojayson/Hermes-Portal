"""MCP-Verwaltung: Geheimnisse bleiben verdeckt, config.yaml bleibt sonst unverändert."""
import stat

import pytest
import yaml

import hermes_mcp

CONFIG = '''# Kopf
model:
  default: x   # Modell
mcp_servers:
  # Mein HA
  homeassistant:
    url: http://ha.local:8123/api/mcp   # lokal
    headers:
      Authorization: Bearer eyGEHEIM123456
      X-Trace: "1"
    # Zeitlimit
    timeout: 60
    sampling: {enabled: false}

  # Dateien
  fs:
    command: npx
    args:
    - -y
    - --api-key
    - sk-SUPERGEHEIM99
    - https://u:pw7@h.de/x?key=abcQ
    env: {API_TOKEN: abcQ, LANG: de, N: 5}
  addon:
    url: http://ha.local:9583/private_zctpwlX7ZkIAr7oqdfLPxw

# Danach
display:
  compact: false
'''


@pytest.fixture
def cfg(hermes):
    hermes.add_python()
    path = hermes.home / "config.yaml"
    path.write_text(CONFIG)
    path.chmod(0o640)
    (hermes.home / ".env").write_text("ANDERE=1")
    return path


def servers(web):
    r = web.get("/api/mcp")
    assert r.status_code == 200, r.json
    return {s["name"]: s for s in r.json["servers"]}


def save(web, name, server, **extra):
    return web.post("/api/mcp", json={"name": name, "server": server, **extra})


def test_nichts_geheimes_verlaesst_den_host(web, cfg):
    text = web.get("/api/mcp").get_data(as_text=True)
    for secret in ("GEHEIM", "pw7", "abcQ", "zctpwlX7"):
        assert secret not in text
    s = servers(web)
    assert s["homeassistant"]["token"] == "plain" and s["homeassistant"]["extra"] == ["sampling"]
    assert s["fs"]["env"][1:] == [["LANG", "de"], ["N", "5"]]


@pytest.mark.parametrize("name", ["homeassistant", "fs", "addon"])
def test_unveraendert_speichern_aendert_kein_byte(web, cfg, name):
    assert save(web, name, servers(web)[name]).status_code == 200
    assert cfg.read_text() == CONFIG


def test_neuer_token_landet_nur_in_env(web, cfg, hermes):
    s = {**servers(web)["homeassistant"], "timeout": "90"}
    r = save(web, "homeassistant", s, token="Bearer eyNEU.123")
    assert r.status_code == 200 and "eyNEU" not in r.get_data(as_text=True)
    text = cfg.read_text()
    assert "eyNEU" not in text and "eyGEHEIM" not in text
    assert "Authorization: Bearer ${MCP_HOMEASSISTANT_API_KEY}" in text
    assert (hermes.home / ".env").read_text() == "ANDERE=1\nMCP_HOMEASSISTANT_API_KEY=eyNEU.123\n"
    for keep in ("# Kopf", "# Modell", "# Mein HA", "# lokal", "# Zeitlimit", "# Dateien", "# Danach"):
        assert keep in text
    assert stat.S_IMODE(cfg.stat().st_mode) == 0o640
    assert (hermes.home / "config.yaml.portal-bak").read_text() == CONFIG
    assert servers(web)["homeassistant"]["token"] == "stored"
    assert not any("eyNEU" in c for c in hermes.log())


def test_verdeckte_werte_bleiben_beim_bearbeiten(web, cfg):
    s = servers(web)["fs"]
    s["args"] = s["args"][:3] + ["neu"]
    s["env"] = [["API_TOKEN", hermes_mcp.MASK], ["LANG", "en"]]
    assert save(web, "fs", s).status_code == 200
    got = yaml.safe_load(cfg.read_text())["mcp_servers"]["fs"]
    assert got == {"command": "npx", "args": ["-y", "--api-key", "sk-SUPERGEHEIM99", "neu"],
                   "env": {"API_TOKEN": "abcQ", "LANG": "en"}}


def test_halb_geaenderter_verdeckter_wert_wird_abgelehnt(web, cfg):
    s = {**servers(web)["addon"], "url": "http://anderswo/" + hermes_mcp.MASK}
    assert save(web, "addon", s).status_code == 400
    assert cfg.read_text() == CONFIG


def test_anlegen_umschalten_loeschen(web, cfg, hermes):
    new = {"type": "sse", "url": "https://x.de/sse", "ssl_verify": False, "include": ["a"]}
    assert save(web, "neu-1", new, create=True, token="tok12345").status_code == 200
    assert save(web, "neu-1", new, create=True).status_code == 400
    got = yaml.safe_load(cfg.read_text())["mcp_servers"]["neu-1"]
    assert got["transport"] == "sse" and got["ssl_verify"] is False and got["tools"] == {"include": ["a"]}
    assert web.post("/api/mcp/neu-1/toggle", json={"enabled": False}).status_code == 200
    assert servers(web)["neu-1"]["enabled"] is False
    assert web.post("/api/mcp/neu-1/delete", json={}).status_code == 200
    assert cfg.read_text() == CONFIG
    assert "MCP_NEU" not in (hermes.home / ".env").read_text()


def test_letzten_loeschen_und_in_leere_datei_anlegen(web, cfg):
    for name in ("homeassistant", "fs", "addon"):
        assert web.post(f"/api/mcp/{name}/delete", json={}).status_code == 200
    assert yaml.safe_load(cfg.read_text())["mcp_servers"] == {}
    cfg.write_text("")
    assert save(web, "a", {"type": "stdio", "command": "uvx", "args": ["- x"]}, create=True).status_code == 200
    assert yaml.safe_load(cfg.read_text()) == {"mcp_servers": {"a": {"command": "uvx", "args": ["- x"]}}}


def test_einzeilige_und_ungewoehnliche_schreibweise(web, cfg):
    cfg.write_text("mcp_servers: {a: {url: 'http://h/x', timeout: 5}}\nz: 1\n")
    assert web.post("/api/mcp/a/toggle", json={"enabled": False}).status_code == 200
    assert yaml.safe_load(cfg.read_text()) == {"mcp_servers": {"a": {"url": "http://h/x", "timeout": 5, "enabled": False}}, "z": 1}
    broken = "mcp_servers:\n  a: [\n"
    cfg.write_text(broken)
    r = web.get("/api/mcp")
    assert r.status_code == 400 and "Zeile" in r.json["error"] and cfg.read_text() == broken


@pytest.mark.parametrize("server", [{"type": "http", "url": "file:///etc/passwd"}, {"type": "stdio", "command": ""},
                                    {"type": "x"}, {"type": "http", "url": "http://a", "timeout": "abc"},
                                    {"type": "http", "url": "http://a", "headers": [["A\nB", "c"]]}])
def test_ungueltige_eingaben(web, cfg, server):
    assert save(web, "neu", server, create=True).status_code == 400
    assert cfg.read_text() == CONFIG


@pytest.mark.parametrize("token", ["a b", "abc\nX=1", "${HOME}"])
def test_token_kann_env_nicht_verbiegen(web, cfg, hermes, token):
    assert save(web, "neu", {"type": "http", "url": "http://a"}, create=True, token=token).status_code == 400
    assert (hermes.home / ".env").read_text() == "ANDERE=1"


def test_verbindungstest(web, cfg, hermes):
    r = web.post("/api/mcp/homeassistant/test", json={}).json
    assert r["ok"] and "GEHEIM" not in r["output"]
    hermes.set(mcp_line="✗ Connection failed")            # Exit-Code bleibt 0 wie bei alten Versionen
    assert not web.post("/api/mcp/homeassistant/test", json={}).json["ok"]
