"""Prüft, was sonst erst beim Nutzer auffällt: Seiten, Übersetzungen, Versionen, Pakete."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "_wiki_server"
LANGS = ("de", "en", "es", "fr")


@pytest.mark.parametrize("path", ["/", "/chat/", "/kanban/", "/settings/", "/aufgaben/", "/wiki/", "/explorer/", "/activity/"])
def test_seiten_laden(web, path):
    r = web.get(path, follow_redirects=True)
    assert r.status_code == 200 and "{{" not in re.sub(r"<script.*?</script>", "", r.get_data(as_text=True), flags=re.S)


def test_uebersetzungen_vollstaendig():
    tables = {lang: json.loads((SERVER / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}
    for lang in LANGS[1:]:
        assert set(tables[lang]) == set(tables["de"]), lang


def test_neue_texte_sind_uebersetzt():
    table = json.loads((SERVER / "i18n" / "de.json").read_text(encoding="utf-8"))
    for name in ("kanban.html", "_settings_mcp.html", "chat.html", "dashboard.html", "settings.html", "page.html", "_md_toolbar.html"):
        text = (SERVER / "templates" / name).read_text(encoding="utf-8")
        keys = set(re.findall(r"""\b_?[tT]\(['"]((?:kanban|mcp|usage|wiki|chat\.(?:live|queue|resize|fold)|dashboard\.history)\.[\w.]*\w)['"]\)""", text))
        assert keys <= set(table), keys - set(table)


def test_versionen_stimmen_ueberein():
    def find(path, pattern):
        return re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.M).group(1)
    version = find("pyproject.toml", r'^version\s*=\s*"([^"]+)"')
    assert find("_wiki_server/__version__.py", r'^VERSION\s*=\s*"([^"]+)"') == version
    assert find("hermes_portal/config.yaml", r'^version:\s*"?([\d.]+)') == version
    for name in ("CHANGELOG.md", "Changelog_eng.md", "hermes_portal/CHANGELOG.md"):
        assert version in (ROOT / name).read_text(encoding="utf-8"), name


def test_addon_enthaelt_alle_module():
    """Das Add-on kopiert die Module einzeln: Ein vergessenes ließe es nicht mehr starten."""
    copied = set(re.findall(r"_wiki_server/(\w+\.py)", (ROOT / "hermes_portal" / "Dockerfile").read_text()))
    assert {p.name for p in SERVER.glob("*.py")} <= copied
