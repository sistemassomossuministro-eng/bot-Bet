"""Guarda el marcador final de los picks poco después del partido.

Problema real (dic-2026): odds-api.io retira algunos partidos ya jugados
(GET /events/{id} responde 404 "Event not found") antes de que el job diario
intente liquidarlos al día siguiente. Esos picks quedaban 'unsettled_expired'
para siempre (26 de 199 picks = 13%), sin resultado, y distorsionaban el
análisis de rentabilidad.

Solución: el job de CLV (corre cada 3 horas, ver .github/workflows/
clv_snapshot.yml) también consulta, para los picks pendientes cuyo partido
arrancó hace más de `min_hours_after_kickoff` horas, si el evento ya está
'settled', y guarda su marcador en daily_picks.home_score/away_score SIN
liquidar el pick (result sigue 'pending'). La liquidación, el mensaje de
"resultados de ayer", el dashboard y la expiración siguen siendo del job
diario (daily.settle_pending_daily_picks), que usa el marcador guardado si la
API ya no tiene el evento.

No se sabe cuánto tarda odds-api.io en retirar un evento, así que esto reduce
el riesgo pero no lo elimina; se evalúa mirando cuántos picks nuevos expiran.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from .odds_provider import OddsProvider
from .storage.db import Storage

logger = logging.getLogger(__name__)

MIN_HOURS_AFTER_KICKOFF = 2.5   # fútbol dura ~1h45 + descuento; margen para que el proveedor publique
MAX_HOURS_AFTER_KICKOFF = 48.0  # pasado esto, lo intenta el job diario; evita reintentar 404 eternamente


def capture_final_scores(
    provider: OddsProvider,
    storage: Storage,
    now: Optional[datetime] = None,
    min_hours_after_kickoff: float = MIN_HOURS_AFTER_KICKOFF,
    max_hours_after_kickoff: float = MAX_HOURS_AFTER_KICKOFF,
) -> int:
    """Devuelve cuántos marcadores nuevos se guardaron en esta corrida."""
    now = now or datetime.utcnow()
    newest = (now - timedelta(hours=min_hours_after_kickoff)).isoformat()
    oldest = (now - timedelta(hours=max_hours_after_kickoff)).isoformat()

    rows = storage.list_picks_awaiting_score(oldest, newest)
    if not rows:
        logger.info("Marcadores: ningún pick pendiente con partido ya terminado y sin marcador guardado.")
        return 0

    by_event: dict = {}
    for row in rows:
        by_event.setdefault(row["event_id"], []).append(row)

    saved = 0
    not_ready = 0
    failed = 0
    for event_id, picks in by_event.items():
        try:
            result = provider.get_event_result(event_id)
        except Exception as exc:  # 404 "Event not found", 429, timeouts...
            failed += 1
            logger.warning("Marcadores: no se pudo consultar el evento %s (%s): %s", event_id, picks[0]["event_label"], exc)
            continue
        if not result.is_settled:
            not_ready += 1
            logger.info(
                "Marcadores: evento %s (%s) aún sin resultado final (status=%r).",
                event_id, picks[0]["event_label"], result.status,
            )
            continue
        for pick in picks:
            storage.set_pick_final_score(pick["id"], result.home_score, result.away_score)
            saved += 1
        logger.info(
            "Marcadores: evento %s (%s) terminó %s-%s; guardado para %d pick(s).",
            event_id, picks[0]["event_label"], result.home_score, result.away_score, len(picks),
        )

    logger.info(
        "Marcadores: %d pick(s) con marcador guardado, %d evento(s) sin resultado aún, %d con error de consulta.",
        saved, not_ready, failed,
    )
    return saved
