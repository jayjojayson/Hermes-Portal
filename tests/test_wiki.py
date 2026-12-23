"""Wiki: Vorschau, Kopieren und unveränderter Text im Editor."""
import html
import re

import pytest

TEXT = "## Kopf\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n`&lt;` und </textarea> und [[Fehlt]]"


@pytest.fixture
def page(web, tmp_path, monkeypatch):
    import wiki_app
    for name in ("ENTITIES_DIR", "CONCEPTS_DIR"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(wiki_app, name, tmp_path / name)
    monkeypatch.setattr(wiki_app, "WIKI_EXTRA_DIRS", [])
    (tmp_path / "CONCEPTS_DIR" / "test.md").write_text(f'---\ntitle: "Test"\n---\n{TEXT}\n', encoding="utf-8")
    return tmp_path / "CONCEPTS_DIR" / "test.md"


def test_vorschau_gleicht_der_seite(web, page):
    before = page.read_text()
    preview = web.post("/api/wiki/preview", json={"content": TEXT}).json["html"]
    assert "<table>" in preview and "wikilink-missing" in preview
    assert preview in web.get("/concept/test").get_data(as_text=True)
    assert page.read_text() == before
    assert web.post("/api/wiki/preview", data="kaputt").json == {"html": ""}


def test_editor_und_kopieren_behalten_den_text(web, page):
    edit = web.get("/edit/concept/test").get_data(as_text=True)
    area = re.search(r'<textarea id="content".*?>\n(.*?)</textarea>', edit, re.S).group(1)
    assert html.unescape(area).strip() == TEXT
    assert 'id="copy-page"' in web.get("/concept/test").get_data(as_text=True)
