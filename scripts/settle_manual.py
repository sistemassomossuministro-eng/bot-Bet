"""Liquida a mano picks que quedaron 'unsettled_expired' (o pendientes) cuando
la API nunca devolvió el marcador. Tú pones el marcador final real (verificado
en una fuente confiable) y el script calcula el resultado con la MISMA lógica
del bot (settlement.py, incluidas las líneas asiáticas de cuarto).

Uso (desde la raíz del repo):

    python scripts/settle_manual.py 7=1-3 15=0-1 20=0-1        # simulación
    python scripts/settle_manual.py 7=1-3 15=0-1 --apply       # aplica (con copia de seguridad)
    python scripts/settle_manual.py --list                     # lista los picks expirados

Formato de cada marcador: <id del pick>=<goles local>-<goles visitante>
(local/visitante tal como aparecen en el nombre del partido: "Local vs Visitante").
Solo toca picks en estado 'unsettled_expired' o 'pending'; nunca uno ya liquidado.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from valuebet.settlement import settle_selection  # noqa: E402

EDITABLE = ("unsettled_expired", "pending")


def parse_scores(items):
    out = {}
    for it in items:
        try:
            pid, score = it.split("=")
            h, a = score.split("-")
            out[int(pid)] = (int(h), int(a))
        except ValueError:
            raise SystemExit(f"Formato inválido: {it!r} (usa id=goles_local-goles_visitante, ej. 7=1-3)")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scores", nargs="*", help="id=local-visitante")
    ap.add_argument("--db", default="data/valuebet.db")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--list", action="store_true", help="solo lista los picks expirados")
    args = ap.parse_args()

    db = Path(args.db)
    if not db.exists():
        print(f"No existe la base de datos: {db}")
        return 1
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row

    if args.list or not args.scores:
        rows = conn.execute(
            "SELECT id, pick_date, event_label, market_key, selection, offered_odds FROM daily_picks "
            "WHERE result='unsettled_expired' ORDER BY id"
        ).fetchall()
        print(f"{len(rows)} pick(s) expirado(s) sin resultado:")
        for r in rows:
            print(f"{r['id']:>4} {r['pick_date']} {r['market_key']:<7} {r['selection']:<10} @{r['offered_odds']:<5} {r['event_label']}")
        return 0

    scores = parse_scores(args.scores)
    plan = []
    for pid, (h, a) in scores.items():
        r = conn.execute("SELECT * FROM daily_picks WHERE id=?", (pid,)).fetchone()
        if r is None:
            print(f"Pick #{pid}: no existe.")
            return 1
        if r["result"] not in EDITABLE:
            print(f"Pick #{pid}: ya está '{r['result']}', no se toca.")
            return 1
        result, detail = settle_selection(r["market_key"], r["selection"], h, a)
        plan.append((pid, result, h, a))
        print(f"#{pid} {r['event_label']} · {r['market_key']} {r['selection']} @{r['offered_odds']} · {h}-{a} -> {result} ({detail})")

    if not args.apply:
        print("\n(Simulación: no se cambió nada. Usa --apply para aplicar.)")
        return 0

    conn.close()
    backup = db.with_name(f"{db.stem}.backup-{datetime.now():%Y%m%d-%H%M%S-%f}{db.suffix}")
    shutil.copy2(db, backup)
    print(f"\nCopia de seguridad: {backup}")
    conn = sqlite3.connect(db)
    with conn:
        for pid, result, h, a in plan:
            conn.execute(
                "UPDATE daily_picks SET result=?, home_score=?, away_score=?, settled_at=? WHERE id=?",
                (result, h, a, datetime.utcnow().isoformat(), pid),
            )
    print(f"Aplicado: {len(plan)} pick(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
