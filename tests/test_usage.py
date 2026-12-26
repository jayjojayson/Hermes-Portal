"""Verbrauch: Ø tok/s aus den Zeiten im agent.log."""
from datetime import datetime

import pytest


@pytest.fixture
def usage(hermes, monkeypatch):
    import hermes_usage
    monkeypatch.setitem(hermes_usage._CACHE, "data", None)

    def write(*lines):
        now = datetime.now().strftime("%Y-%m-%d 00:00:01,000")
        (hermes.home / "logs").mkdir()
        (hermes.home / "logs" / "agent.log").write_text("".join(f"{now} INFO [20261226_100000_abc123] agent.conversation_loop: {ln}\n" for ln in lines))
    return write


def test_tok_s_je_modell(web, usage):
    usage("API call #1: model=a/schnell provider=p in=100 out=300 total=400 latency=3.0s cache=50/100 (50%)",
          "API call #2: model=a/schnell provider=p in=100 out=20 total=120 latency=5.0s id=x hdr=0.01s ttfb=0.01s ttft=0.50s first=text",
          "API call #3: model=a/schnell provider=p in=100 out=20 total=120 latency=0.0s",      # nicht messbar
          "API call #4: model=ohne provider=p in=10 out=5 total=15")
    tok = web.get("/api/settings/usage").json["tokens"]
    assert tok["by_model"]["schnell"] == {"in": 300, "out": 340, "total": 640, "calls": 3, "tok_s": 40.0}
    assert tok["by_model"]["ohne"]["tok_s"] is None and tok["total_cache_hits"] == 50
    assert web.get("/api/settings/usage/range?days=7").json["by_model"]["schnell"]["tok_s"] == 40.0


def test_tempo_einer_session(web, usage):
    ttft = " cache=50/100 (50%) id=x hdr=0.01s ttfb=0.01s ttft=2.00s first=text"
    usage("API call #1: model=m provider=p in=100 out=300 total=400 latency=12.0s" + ttft,
          "API call #2: model=m provider=p in=900 out=500 total=1400 latency=12.0s" + ttft,
          "API call #3: model=m provider=p in=1500 out=5 total=1505 latency=2.1s" + ttft)     # zu kurz zum Messen
    assert web.get("/api/chat/sessions/20261226_100000_abc123/speed").json == {
        "calls": 2, "exact": True, "tok_s": 50.0, "avg_tok_s": 40.0, "context_used": 1505}
    assert web.get("/api/chat/sessions/20261226_100000_ffffff/speed").json == {"calls": 0}


def test_tempo_ohne_wartezeit_im_log(web, usage):
    usage("API call #1: model=m provider=p in=100 out=300 total=400 latency=10.0s cache=50/100 (50%)",
          "API call #2: model=m provider=p in=100 out=300 total=400 latency=15.0s")
    res = web.get("/api/chat/sessions/20261226_100000_abc123/speed").json
    assert res["exact"] is False and res["tok_s"] == 20.0 and res["avg_tok_s"] == 24.0
