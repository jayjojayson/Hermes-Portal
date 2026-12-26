"""Welches Python nimmt das Portal auf dem Hermes-Host? (falsches Python = keine Spracherkennung)"""
import hashlib
import json
import sys

import hermes_chat
import hermes_live
from conftest import _script

STT = 'def transcribe_audio(path):\n    return {"success": True, "transcript": "%s", "provider": "test"}\n'


def _checkout(hermes, new: bool = True):
    """Hermes-Programmordner; das Modul braucht wie das echte eine Abhängigkeit aus der Umgebung."""
    root = hermes.home / "hermes-agent"
    pkg = root / ("speech/transcription" if new else "tools")
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg.parent / "__init__.py").write_text("")
    (pkg / ("transcriber.py" if new else "transcription_tools.py")).write_text("import nur_bei_hermes\n" + STT % "Hallo Welt")
    return root


def _environment(hermes, key: str, name: str = "a", deps: bool = True):
    """Umgebung unter installs/<key>/environments/, wie sie Hermes ab 1.0 anlegt."""
    state = hermes.home / "installs" / key
    venv = state / "environments" / name / "venv"
    site = venv / "site"
    site.mkdir(parents=True)
    if deps:
        (site / "nur_bei_hermes.py").write_text("")
    _script(venv / "bin" / "python", f'#!/bin/sh\nPYTHONPATH="{site}" exec "{sys.executable}" "$@"\n')
    (state / "facts.json").write_text(json.dumps(
        {"packages": {"venv": {"environment": str(venv), "extras": ["all"]}}}, indent=2))
    return str(venv / "bin" / "python")


def _key(root):
    return hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:16]


def test_umgebung_aus_facts_json(hermes):
    root = _checkout(hermes)
    other = _environment(hermes, "0000000000000000", deps=False)
    py = _environment(hermes, _key(root))
    found = hermes_live._hermes_pythons()
    assert found[0] == py and other in found
    assert hermes_chat.transcribe(b"x", "webm") == {"text": "Hallo Welt", "provider": "test"}


def test_aelteres_hermes_mit_venv(hermes):
    root = _checkout(hermes, new=False)
    (root / "nur_bei_hermes.py").write_text("")
    hermes.add_python(gateway=False)
    assert hermes_live._hermes_pythons()[0] == str(hermes.python)
    assert hermes_chat.transcribe(b"x", "webm")["text"] == "Hallo Welt"


def test_gemerktes_python_nach_update_weg(hermes):
    root = _checkout(hermes)
    old = _environment(hermes, _key(root), "a")
    assert hermes_chat.transcribe(b"x", "webm")["text"]
    new = _environment(hermes, _key(root), "b")
    import os
    os.remove(old)
    assert hermes_chat.transcribe(b"x", "webm")["text"]
    assert new in hermes_chat._PYTHON_CACHE.values()


def test_fehlende_abhaengigkeit_wird_genannt(hermes):
    root = _checkout(hermes)
    _environment(hermes, _key(root), deps=False)
    res = hermes_chat.transcribe(b"x", "webm")
    assert res["code"] == "noimport" and "nur_bei_hermes" in res["error"]
    assert not hermes_chat._PYTHON_CACHE


def test_zeitueberschreitung_probiert_nicht_weiter(hermes):
    _environment(hermes, "0000000000000000")
    res = hermes_chat.run_host_script("import time; time.sleep(5)", timeout=1, hermes_python_first=True)
    assert res["code"] == "timeout"


def test_sprache_als_hinweis(hermes, monkeypatch):
    monkeypatch.delenv("HERMES_LOCAL_STT_LANGUAGE", raising=False)
    root = _checkout(hermes)
    _environment(hermes, _key(root))
    (root / "speech" / "transcription" / "transcriber.py").write_text(
        'import os\ndef transcribe_audio(path):\n'
        '    return {"success": True, "transcript": os.getenv("HERMES_LOCAL_STT_LANGUAGE", "keine")}\n')
    assert hermes_chat.transcribe(b"x", "webm", "de")["text"] == "de"
    assert hermes_chat.transcribe(b"x", "webm")["text"] == "keine"
