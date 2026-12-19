"""Borra las 'cuotas de cierre' inválidas de daily_picks: las capturadas DESPUÉS
de que el partido ya había arrancado (son cuotas en vivo, no de cierre).

Contexto (dic-2026): antes del fix en clv.py, un pick sin captura previa se
capturaba en la corrida siguiente aunque el partido ya hubiera empezado —
29 de 138 capturas, con valores absurdos (18.00, 1.03...). Estas filas
distorsionaban el CLV promedio. Este script deja closing_odds y
closing_captured_at en NULL para esas filas (no toca nada más).

Uso (desde la raíz del repo):

    python scripts/null_invalid_clv.py             # simulación
    python scripts/null_invalid_clv.py --apply     # aplica (con copia de seguridad)
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _parse(ts: str) -> datetime:
    d = datetime.fromisoformat(ts)
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def find_invalid(conn: sqlite3.Connection):
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, event_label, commence_time, offered_odds, closing_odds, closing_captured_at "
        "FROM daily_picks WHERE closing_odds IS NOT NULL AND closing_captured_at IS NOT NULL ORDER BY id"
    ).fetchall()
    return [r for r in rows if _parse(r["closing_captured_at"]) >= _parse(r["commence_time"])]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="data/valuebet.db")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    db = Path(args.db)
    if not db.exists():
        print(f"No existe la base de datos: {db}")
        return 1
    conn = sqlite3.connect(db)
    bad = find_invalid(conn)
    if not bad:
        print("Nada que limpiar: ninguna cuota de cierre capturada después del arranque.")
        return 0
    for r in bad:
        print(f"#{r['id']:>4} cuota tomada {r['offered_odds']} / 'cierre' {r['closing_odds']} capturado {r['closing_captured_at']} "
              f"(partido {r['commence_time']}) {r['event_label']}")
    print(f"\n{len(bad)} captura(s) inválida(s).")
    if not args.apply:
        print("(Simulación: no se cambió nada. Usa --apply para aplicar.)")
        return 0
    conn.close()
    backup = db.with_name(f"{db.stem}.backup-{datetime.now():%Y%m%d-%H%M%S-%f}{db.suffix}")
    shutil.copy2(db, backup)
    print(f"Copia de seguridad: {backup}")
    conn = sqlite3.connect(db)
    with conn:
        conn.executemany(
            "UPDATE daily_picks SET closing_odds=NULL, closing_captured_at=NULL WHERE id=?",
            [(r["id"],) for r in bad],
        )
    print("Aplicado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
