"""Gemeinsame Testumgebung: ein nachgebautes Hermes in einem Wegwerf-Ordner.

Die Tests brauchen weder ein installiertes Hermes noch Netzwerk. ``fake_hermes.py``
spielt die CLI, ``fake_site`` das Python-Paket mit dem stdio-Gateway.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent / "_wiki_server"
sys.path.insert(0, str(SERVER))

# config.py liest den Datenordner schon beim Import
_TMP = tempfile.mkdtemp(prefix="hp-tests-")
os.environ["HP_DATA_DIR"] = _TMP
os.environ["HP_SYSTEM_HISTORY"] = "0"      # keine Messung im Hintergrund
os.environ.pop("HP_CONFIG_FILE", None)
os.environ.pop("HERMES_HOME", None)


def _script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


class FakeHermes:
    def __init__(self, root: Path):
        self.home = root / "hermes"
        self.home.mkdir()
        self.bin = root / "bin" / "hermes"
        self.state = root / "state.json"
        self.calls = root / "calls.log"
        env = f'FAKE_STATE="{self.state}" FAKE_CALLS="{self.calls}"'
        _script(self.bin, f'#!/bin/sh\n{env} exec "{sys.executable}" "{HERE / "fake_hermes.py"}" "$@"\n')
        self.python = self.home / "hermes-agent" / "venv" / "bin" / "python"
        self.set(mode="old")

    def set(self, **values):
        data = json.loads(self.state.read_text()) if self.state.exists() else {}
        data.update(values)
        self.state.write_text(json.dumps(data))

    def add_python(self, gateway: bool = True):
        """Python aus „Hermes' Umgebung“, mit oder ohne stdio-Gateway."""
        path = f'PYTHONPATH="{HERE / "fake_site"}" ' if gateway else ""
        _script(self.python, f'#!/bin/sh\n{path}FAKE_CALLS="{self.calls}" exec "{sys.executable}" "$@"\n')

    def log(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []


@pytest.fixture
def hermes(tmp_path, monkeypatch):
    import config
    import hermes_chat
    import hermes_client
    import hermes_live
    import hermes_mcp
    fake = FakeHermes(tmp_path)
    cfg = config.get_config()
    work = tmp_path / "work"
    work.mkdir()
    for key, value in dict(connection_mode="local", hermes_home=str(fake.home), hermes_bin=str(fake.bin),
                           exchange_path=str(work), chat_live=True, chat_yolo=False, chat_timeout_sec=30).items():
        monkeypatch.setitem(cfg._values, key, value)
    hermes_client.reset_client()
    monkeypatch.setattr(hermes_live, "LINGER", 0.2)
    monkeypatch.setitem(hermes_live._DETECT, "key", "")
    hermes_mcp._PY.clear()
    hermes_chat._PYTHON_CACHE.clear()
    fake.work = work
    return fake


@pytest.fixture
def web(hermes):
    import wiki_app
    return wiki_app.app.test_client()
