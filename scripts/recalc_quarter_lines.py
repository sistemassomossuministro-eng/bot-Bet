"""Recalcula picks ya liquidados cuyo mercado es una línea asiática de cuarto
(x.25 / x.75) en totals/spreads.

Contexto: hasta dic-2026 el bot liquidaba estas líneas como ganada/perdida
completa; lo correcto es 'half_won' / 'half_lost' (ver settlement.py). Este
script relee `home_score`/`away_score` ya guardados en `daily_picks` (no
consulta ninguna API) y corrige el `result` de las filas afectadas.

Uso (desde la raíz del repo):

    python scripts/recalc_quarter_lines.py            # solo muestra qué cambiaría
    python scripts/recalc_quarter_lines.py --apply    # aplica (hace copia de seguridad antes)
    python scripts/recalc_quarter_lines.py --db otra/ruta.db

Es idempotente: correrlo dos veces no cambia nada la segunda vez.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from valuebet.settlement import is_quarter_line, parse_point_suffix, settle_selection  # noqa: E402

SETTLED = ("won", "lost", "push", "half_won", "half_lost")


def pnl(result: str, odds: float) -> float:
    return {
        "won": odds - 1,
        "half_won": (odds - 1) / 2.0,
        "lost": -1.0,
        "half_lost": -0.5,
    }.get(result, 0.0)


def find_changes(conn: sqlite3.Connection):
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"""
        SELECT id, pick_date, event_label, market_key, selection, offered_odds,
               home_score, away_score, result
        FROM daily_picks
        WHERE market_key IN ('totals','spreads')
          AND result IN ({','.join('?' * len(SETTLED))})
          AND home_score IS NOT NULL AND away_score IS NOT NULL
        ORDER BY id
        """,
        SETTLED,
    ).fetchall()
    changes = []
    for r in rows:
        _, point = parse_point_suffix(r["selection"])
        if not is_quarter_line(point):
            continue
        new, _detail = settle_selection(r["market_key"], r["selection"], r["home_score"], r["away_score"])
        if new in SETTLED and new != r["result"]:
            changes.append((r, new))
    return changes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/valuebet.db")
    ap.add_argument("--apply", action="store_true", help="aplicar los cambios (por defecto solo muestra)")
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"No existe la base de datos: {db_path}")
        return 1

    conn = sqlite3.connect(db_path)
    changes = find_changes(conn)
    if not changes:
        print("Nada que corregir: ninguna línea de cuarto mal liquidada.")
        return 0

    delta = 0.0
    print(f"{'id':>4} {'fecha':<10} {'selección':<12} {'cuota':>5} {'marcador':>8}  antes -> después   P/L antes -> después")
    for r, new in changes:
        before, after = pnl(r["result"], r["offered_odds"]), pnl(new, r["offered_odds"])
        delta += after - before
        print(
            f"{r['id']:>4} {r['pick_date']:<10} {r['selection']:<12} {r['offered_odds']:>5.2f} "
            f"{r['home_score']}-{r['away_score']:<6} {r['result']:>9} -> {new:<9} "
            f"{before:+.2f} -> {after:+.2f}   {r['event_label']}"
        )
    print(f"\n{len(changes)} pick(s) a corregir. Cambio neto en P/L (1u por pick): {delta:+.2f}u")

    if not args.apply:
        print("\n(Simulación: no se cambió nada. Usa --apply para aplicar.)")
        return 0

    backup = db_path.with_name(f"{db_path.stem}.backup-{datetime.now():%Y%m%d-%H%M%S-%f}{db_path.suffix}")
    conn.close()
    shutil.copy2(db_path, backup)
    print(f"\nCopia de seguridad: {backup}")
    conn = sqlite3.connect(db_path)
    with conn:
        for r, new in changes:
            conn.execute("UPDATE daily_picks SET result=? WHERE id=?", (new, r["id"]))
    conn.close()
    print("Aplicado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
