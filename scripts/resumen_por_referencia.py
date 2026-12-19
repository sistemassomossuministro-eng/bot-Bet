"""Resumen de rendimiento de los picks agrupado por libro de referencia
(Pinnacle vs Unibet, etc.). SOLO LEE la base de datos; no modifica nada.

Uso (desde la raíz del repo):

    python scripts/resumen_por_referencia.py                  # data/valuebet.db
    python scripts/resumen_por_referencia.py ruta/otra.db

Los picks anteriores al 2026-12-20 no tienen guardada su referencia
(columna NULL) y salen como "(sin dato)". Para sacar conclusiones hacen falta
muchos picks por grupo (decenas como mínimo); con pocos es solo ruido.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

PROFIT = """
CASE result
  WHEN 'won' THEN offered_odds - 1
  WHEN 'half_won' THEN (offered_odds - 1) / 2.0
  WHEN 'lost' THEN -1.0
  WHEN 'half_lost' THEN -0.5
  ELSE 0 END
"""


def main(argv) -> int:
    db = Path(argv[1]) if len(argv) > 1 else Path("data/valuebet.db")
    if not db.exists():
        print(f"No existe {db}")
        return 1
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(daily_picks)")}
    if "reference_bookmakers" not in cols:
        print("La base aún no tiene la columna reference_bookmakers (se crea sola en la próxima corrida del bot).")
        return 1
    rows = conn.execute(
        f"""
        SELECT COALESCE(reference_bookmakers, '(sin dato)') AS ref,
               COUNT(*) AS settled,
               SUM(result IN ('won','half_won','lost','half_lost')) AS decided,
               SUM(result IN ('won','half_won')) AS wins,
               SUM({PROFIT}) AS profit,
               AVG(ev_pct) AS avg_ev,
               AVG(fair_probability) AS avg_p
        FROM daily_picks
        WHERE result IN ('won','half_won','lost','half_lost','push')
        GROUP BY ref ORDER BY settled DESC
        """
    ).fetchall()
    if not rows:
        print("Sin picks liquidados.")
        return 0
    print(f"{'Referencia':<24}{'liquid.':>8}{'decid.':>8}{'ganados':>9}{'P/L (u)':>9}{'ROI %':>8}{'EV prom %':>11}{'acierto esp. %':>16}")
    for ref, settled, decided, wins, profit, avg_ev, avg_p in rows:
        decided = decided or 0
        roi = (profit / decided * 100) if decided else 0.0
        print(
            f"{ref:<24}{settled:>8}{decided:>8}{(wins or 0):>9}{(profit or 0):>9.2f}{roi:>8.1f}"
            f"{(avg_ev or 0):>11.1f}{(avg_p or 0) * 100:>16.1f}"
        )
    pend = conn.execute(
        "SELECT COALESCE(reference_bookmakers,'(sin dato)'), COUNT(*) FROM daily_picks WHERE result='pending' GROUP BY 1"
    ).fetchall()
    if pend:
        print("\nPendientes: " + ", ".join(f"{r}: {n}" for r, n in pend))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
