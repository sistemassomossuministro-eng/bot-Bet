import importlib.util
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from valuebet.storage.db import Storage


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


null_clv = _load("null_invalid_clv")
settle_manual = _load("settle_manual")


def _insert(conn, i, market, sel, odds, result, commence, closing=None, captured=None):
    conn.execute(
        """INSERT INTO daily_picks (pick_date, event_id, event_label, commence_time, market_key, selection,
           bookmaker, offered_odds, fair_probability, ev_pct, result, created_at, closing_odds, closing_captured_at)
           VALUES ('2026-09-01', ?, 'A vs B', ?, ?, ?, 'Betplay', ?, 0.5, 5.0, ?, '2026-09-01T00:00:00', ?, ?)""",
        (f"e{i}", commence, market, sel, odds, result, closing, captured),
    )


def test_null_invalid_clv_only_clears_captures_after_kickoff(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "t.db"
        st = Storage(str(db))
        with st._conn() as c:
            _insert(c, 1, "h2h", "home", 2.0, "won", "2026-09-02T15:00:00+00:00", 1.9, "2026-09-02T14:10:00.5")   # válida
            _insert(c, 2, "h2h", "home", 2.0, "won", "2026-09-02T15:00:00+00:00", 9.0, "2026-09-02T15:40:00.5")   # después
            _insert(c, 3, "h2h", "home", 2.0, "won", "2026-09-02T15:00:00+00:00")                                  # sin captura
        monkeypatch.setattr(sys, "argv", ["x", "--db", str(db), "--apply"])
        assert null_clv.main() == 0
        rows = {r[0]: r[1] for r in sqlite3.connect(db).execute("select id, closing_odds from daily_picks")}
        assert rows == {1: 1.9, 2: None, 3: None}
        assert len(list(Path(tmp).glob("t.backup-*.db"))) == 1
        assert null_clv.main() == 0  # idempotente
        assert len(list(Path(tmp).glob("t.backup-*.db"))) == 1


def test_settle_manual_uses_bot_settlement_logic(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "t.db"
        st = Storage(str(db))
        with st._conn() as c:
            _insert(c, 1, "totals", "over_2.75", 2.4, "unsettled_expired", "2026-09-02T15:00:00+00:00")
            _insert(c, 2, "h2h", "home", 2.0, "won", "2026-09-02T15:00:00+00:00")
        monkeypatch.setattr(sys, "argv", ["x", "--db", str(db), "1=2-1", "--apply"])
        assert settle_manual.main() == 0
        row = sqlite3.connect(db).execute("select result, home_score, away_score from daily_picks where id=1").fetchone()
        assert row == ("half_won", 2, 1)  # línea de cuarto: 3 goles en over 2.75
        # no toca picks ya liquidados
        monkeypatch.setattr(sys, "argv", ["x", "--db", str(db), "2=0-0", "--apply"])
        assert settle_manual.main() == 1
        assert sqlite3.connect(db).execute("select result from daily_picks where id=2").fetchone()[0] == "won"


def test_resumen_por_referencia_runs_read_only(capsys):
    import sys, tempfile
    from datetime import datetime, timedelta
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import resumen_por_referencia as rr
    from valuebet.storage.db import Storage
    from tests.test_clv import make_vb

    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "t.db")
        st = Storage(path)
        for i, (ref, res) in enumerate([(["Pinnacle"], "won"), (["Pinnacle"], "lost"), (["Unibet"], "won")]):
            vb = make_vb(f"e{i}", datetime.utcnow() + timedelta(hours=5), odds=2.0)
            vb.reference_bookmakers = ref
            pid = st.add_daily_pick("2026-12-20", vb)
            st.settle_daily_pick(pid, res, 1, 0)
        assert rr.main(["x", path]) == 0
        out = capsys.readouterr().out
        assert "Pinnacle" in out and "Unibet" in out
