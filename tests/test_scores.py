import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from valuebet.odds_provider import EventResult
from valuebet.scores import capture_final_scores
from valuebet.storage.db import Storage
from tests.test_clv import make_vb


class _Provider:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def get_event_result(self, event_id):
        self.calls.append(event_id)
        r = self.results[event_id]
        if isinstance(r, Exception):
            raise r
        return r


NOW = datetime(2026, 12, 20, 12, 0, 0)


def _store(storage, event_id, hours_ago):
    storage.add_daily_pick("2026-12-19", make_vb(event_id, commence_time=NOW - timedelta(hours=hours_ago)))


def test_saves_score_without_settling_the_pick():
    with tempfile.TemporaryDirectory() as tmp:
        st = Storage(str(Path(tmp) / "t.db"))
        _store(st, "e1", hours_ago=4)
        n = capture_final_scores(_Provider({"e1": EventResult("e1", "settled", 3, 1)}), st, now=NOW)
        row = st.get_daily_pick(1)
        assert n == 1
        assert (row["home_score"], row["away_score"]) == (3, 1)
        assert row["result"] == "pending" and row["settled_at"] is None


def test_skips_matches_not_finished_yet_and_too_old_and_already_scored():
    with tempfile.TemporaryDirectory() as tmp:
        st = Storage(str(Path(tmp) / "t.db"))
        _store(st, "recent", hours_ago=1)      # aún no pasaron 2.5 h
        _store(st, "old", hours_ago=60)        # más de 48 h: lo intenta el job diario
        _store(st, "done", hours_ago=5)
        st.set_pick_final_score(3, 1, 1)       # ya tiene marcador
        prov = _Provider({})
        assert capture_final_scores(prov, st, now=NOW) == 0
        assert prov.calls == []


def test_not_settled_and_errors_are_tolerated_and_retried_later():
    with tempfile.TemporaryDirectory() as tmp:
        st = Storage(str(Path(tmp) / "t.db"))
        _store(st, "live", hours_ago=3)
        _store(st, "gone", hours_ago=3)
        prov = _Provider({"live": EventResult("live", "live", 1, 0), "gone": RuntimeError("404 Event not found")})
        assert capture_final_scores(prov, st, now=NOW) == 0
        assert st.get_daily_pick(1)["home_score"] is None and st.get_daily_pick(2)["home_score"] is None
        # La próxima corrida lo vuelve a intentar y ahora sí
        prov2 = _Provider({"live": EventResult("live", "settled", 2, 1), "gone": RuntimeError("404")})
        assert capture_final_scores(prov2, st, now=NOW + timedelta(hours=3)) == 1
        assert st.get_daily_pick(1)["home_score"] == 2


def test_one_request_per_event_even_with_several_picks():
    with tempfile.TemporaryDirectory() as tmp:
        st = Storage(str(Path(tmp) / "t.db"))
        st.add_daily_pick("2026-12-19", make_vb("e1", commence_time=NOW - timedelta(hours=4), selection="home"))
        st.add_daily_pick("2026-12-19", make_vb("e1", commence_time=NOW - timedelta(hours=4), selection="away"))
        prov = _Provider({"e1": EventResult("e1", "settled", 0, 2)})
        assert capture_final_scores(prov, st, now=NOW) == 2
        assert prov.calls == ["e1"]
