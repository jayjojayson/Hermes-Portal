"""CPU-/RAM-Verlauf: Umrechnung, Aufbewahrung, Zusammenfassung, Hostwechsel."""
import pytest

NOW = 1_800_000_000
MEM = "MemTotal: 8388608 kB\nMemFree: 100 kB\nMemAvailable: 6291456 kB\n"


@pytest.fixture
def hist(hermes, monkeypatch, tmp_path):
    import system_history as sh
    monkeypatch.setattr(sh, "HISTORY_FILE", tmp_path / "history.json")
    sh._POINTS.clear()
    sh._STATE.update(host=None, cpu=None, ram_total_gb=None, saved=0.0)
    files = {"/proc/stat": "cpu 0 0 0 0 0 0 0 0\n", "/proc/meminfo": MEM}
    monkeypatch.setattr(sh, "get_client", lambda: type("C", (), {"read_text": staticmethod(files.get)}))
    monkeypatch.setattr(sh.time, "sleep", lambda s: None)
    sh.files, sh.used = files, [0, 0]
    return sh


def tick(sh, now, busy):
    sh.used[0] += busy
    sh.used[1] += 100 - busy
    sh.files["/proc/stat"] = f"cpu {sh.used[0]} 0 0 {sh.used[1]} 0 0 0 0\n"
    assert sh.sample(now)


def test_verlauf_mit_durchschnitt_und_spitze(hist):
    assert hist.sample(NOW - 240)               # erste Messung: Zähler ohne Fortschritt, nur RAM
    for i, busy in enumerate((10, 90, 20)):
        tick(hist, NOW - 180 + i * 60, busy)
    data = hist.history(60, NOW)
    assert [p["cpu"] and p["cpu"][0] for p in data["points"]] == [None, 10.0, 90.0, 20.0]
    assert data["cpu"] == {"now": 20.0, "avg": 40.0, "max": 90.0, "max_ts": NOW - 120}
    assert data["ram"]["now"] == 25.0 and data["ram_total_gb"] == 8.0


def test_lange_ansicht_behaelt_die_spitze(hist):
    for i in range(1500):
        tick(hist, NOW - (1499 - i) * 60, 100 if i == 1000 else 0)
    assert len(hist._POINTS) == 24 * 60 + 1     # Älteres fällt heraus
    data = hist.history(1440, NOW)
    assert len(data["points"]) <= hist.MAX_POINTS + 1
    assert max(p["cpu"][1] for p in data["points"]) == 100.0
    assert max(p["cpu"][0] for p in data["points"]) < 20


def test_neustart_des_rechners_ergibt_keinen_falschen_wert(hist):
    tick(hist, NOW - 120, 50)
    hist.used[:] = [0, 0]
    tick(hist, NOW - 60, 1)
    assert hist._POINTS[-1][1] is None and hist._POINTS[-1][2] == 25.0


def test_gespeichert_und_nur_fuer_denselben_rechner(hist, monkeypatch):
    tick(hist, NOW - 60, 50)
    hist._save(NOW)
    hist._POINTS.clear()
    hist._STATE["host"] = None
    hist._load()
    assert len(hist.history(60, NOW)["points"]) == 1
    monkeypatch.setattr(hist, "_host", lambda: "ssh:anderer")
    assert hist.history(60, NOW)["points"] == []
    tick(hist, NOW, 50)
    assert len(hist._POINTS) == 1


def test_ohne_proc_bleibt_der_verlauf_leer(hist, web):
    hist.files.clear()
    assert hist.sample(NOW) is False
    data = web.get("/api/system/history?minutes=360").get_json()
    assert data["points"] == [] and data["cpu"] is None and data["ram"] is None
