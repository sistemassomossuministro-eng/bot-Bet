"""Job liviano y frecuente: captura la cuota de cierre de los picks pendientes
cuyo partido está por arrancar (ver clv.py para el porqué existe esta corrida
aparte del resumen diario). No coloca apuestas, no genera picks nuevos, no
manda mensajes — solo actualiza data/valuebet.db con la cuota de cierre
capturada (para el CLV) y con el marcador final de partidos ya terminados
(para que el job diario pueda liquidar aunque la API retire el evento).

Uso:
    python -m valuebet.capture_clv_job --config config.yaml
"""
from __future__ import annotations

import argparse
import logging

from .clv import capture_closing_snapshots
from .config import load_config, setup_logging
from .odds_provider import build_provider
from .scores import capture_final_scores
from .storage.db import Storage

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Captura cuotas de cierre para medir CLV")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    setup_logging(cfg)

    provider = build_provider(
        {
            "name": cfg.odds_provider.name,
            "api_key": cfg.odds_provider.api_key,
            "base_url": cfg.odds_provider.base_url,
        }
    )
    storage = Storage(cfg.db_path)

    captured = capture_closing_snapshots(cfg, provider, storage)
    logger.info("Cuotas de cierre capturadas en esta corrida: %d", captured)

    # Además, guarda el marcador de partidos ya terminados (sin liquidar) antes de
    # que odds-api.io los retire — ver scores.py. Un fallo aquí nunca debe
    # tumbar la captura de CLV de arriba (ya hecha).
    try:
        capture_final_scores(provider, storage)
    except Exception:
        logger.exception("Fallo al guardar marcadores finales (no afecta al CLV ya capturado)")


if __name__ == "__main__":
    main()
