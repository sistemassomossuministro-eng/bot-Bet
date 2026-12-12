import importlib.util
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

_spec = importlib.util.spec_from_file_location("recalc_quarter_lines", ROOT / "scripts" / "recalc_quarter_lines.py")
recalc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recalc)

from valuebet.storage.db import Storage


def _seed(storage, rows):
    with storage._conn() as conn:
        for i, (market, sel, odds, h, a, res) in enumerate(rows, start=1):
            conn.execute(
                """INSERT INTO daily_picks (pick_date, event_id, event_label, commence_time, market_key,
                   selection, bookmaker, offered_odds, fair_probability, ev_pct, result, home_score,
                   away_score, created_at) VALUES ('2026-09-01', ?, 'x vs y', '2026-09-02T00:00:00',
                   ?, ?, 'Betplay', ?, 0.5, 5.0, ?, ?, ?, '2026-09-01T00:00:00')""",
                (f"e{i}", market, sel, odds, res, h, a),
            )


def test_find_changes_only_touches_misliquidated_quarter_lines():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "t.db"
        storage = Storage(str(db))
        _seed(storage, [
            ("totals", "under_2.25", 2.88, 0, 2, "won"),    # -> half_won
            ("totals", "over_4.25", 3.90, 2, 2, "lost"),    # -> half_lost
            ("totals", "over_2.5", 2.00, 2, 1, "won"),      # normal, sin cambio
            ("totals", "over_2.75", 2.00, 2, 1, "half_won"),  # ya correcto
            ("h2h", "home", 2.00, 1, 0, "won"),             # otro mercado
            ("totals", "over_2.25", 2.00, None, None, "pending"),  # sin marcador
        ])
        conn = sqlite3.connect(db)
        changes = recalc.find_changes(conn)
        assert [(r["selection"], new) for r, new in changes] == [("under_2.25", "half_won"), ("over_4.25", "half_lost")]
        conn.close()


def test_apply_is_idempotent_and_makes_backup(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "t.db"
        storage = Storage(str(db))
        _seed(storage, [("totals", "under_2.25", 2.88, 0, 2, "won")])
        monkeypatch.setattr(sys, "argv", ["x", "--db", str(db), "--apply"])
        assert recalc.main() == 0
        assert sqlite3.connect(db).execute("select result from daily_picks").fetchone()[0] == "half_won"
        assert len(list(Path(tmp).glob("t.backup-*.db"))) == 1
        # segunda corrida: nada que corregir, no hace otra copia
        assert recalc.main() == 0
        assert len(list(Path(tmp).glob("t.backup-*.db"))) == 1
