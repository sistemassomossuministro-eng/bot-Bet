"""Determina si una selección ganó, perdió o empujó (push) a partir del marcador final.

Soporta los 4 tipos de mercado que produce el sistema (ver `_MARKET_NAME_MAP` en
odds_provider.py y `_parse_odds_line`):

- h2h (1x2 / moneyline): selección en {"home", "draw", "away"}.
- totals (over/under): selección con forma "over_<punto>" / "under_<punto>".
- spreads (hándicap): selección con forma "home_<punto>" / "away_<punto>".
- btts (ambos anotan / "Both Teams To Score"): selección en {"yes", "no"}.

Si el market_key o el nombre de la selección no calzan con ninguno de estos
patrones, se devuelve 'unsupported' en vez de arriesgar un veredicto incorrecto.

Líneas asiáticas de cuarto (x.25 / x.75), en totals y spreads: la apuesta se
reparte en dos mitades sobre las dos líneas vecinas (ej. over 2.25 = mitad en
over 2.0 + mitad en over 2.5). Por eso el resultado puede ser, además de
'won'/'lost'/'push', 'half_won' (una mitad gana, la otra empata: se gana la
mitad de la ganancia) o 'half_lost' (una mitad pierde, la otra empata: se pierde
la mitad del stake). Antes (hasta dic-2026) estas líneas se liquidaban como
ganada/perdida completa, lo que inflaba el P/L.
"""
from __future__ import annotations

from typing import Optional, Tuple


def parse_point_suffix(selection: str) -> Tuple[str, Optional[float]]:
    """'over_2.5' -> ('over', 2.5); 'home_-1.5' -> ('home', -1.5); 'home' -> ('home', None)."""
    parts = selection.rsplit("_", 1)
    if len(parts) == 2:
        try:
            return parts[0], float(parts[1])
        except ValueError:
            pass
    return selection, None


def is_quarter_line(point: Optional[float]) -> bool:
    """True si la línea es de cuarto (x.25 o x.75), es decir, asiática partida."""
    if point is None:
        return False
    return round(abs(point) * 4) % 2 == 1


def _combine_halves(first: str, second: str) -> str:
    """Combina los resultados de las dos mitades de una línea de cuarto.

    Las dos líneas vecinas nunca pueden dar un ganar y un perder a la vez
    (están a 0.5 de distancia), así que solo hay estas combinaciones.
    """
    pair = {first, second}
    if pair == {"won"}:
        return "won"
    if pair == {"lost"}:
        return "lost"
    if pair == {"push"}:
        return "push"
    if pair == {"won", "push"}:
        return "half_won"
    if pair == {"lost", "push"}:
        return "half_lost"
    raise ValueError(f"combinación imposible de mitades: {first}, {second}")


def settle_selection(
    market_key: str, selection: str, home_score: int, away_score: int
) -> Tuple[str, str]:
    """Devuelve (resultado, detalle) donde resultado in {'won','lost','push','half_won','half_lost','unsupported'}."""

    if market_key == "h2h":
        if selection not in ("home", "draw", "away"):
            return "unsupported", f"selección desconocida para h2h: {selection}"
        if home_score > away_score:
            actual = "home"
        elif away_score > home_score:
            actual = "away"
        else:
            actual = "draw"
        detail = f"marcador {home_score}-{away_score} -> resultado real: {actual}"
        return ("won" if selection == actual else "lost"), detail

    if market_key == "totals":
        side, point = parse_point_suffix(selection)
        if point is None or side not in ("over", "under"):
            return "unsupported", f"no se pudo interpretar la línea de totals: {selection}"
        total = home_score + away_score
        if is_quarter_line(point):
            lo, hi = point - 0.25, point + 0.25
            r_lo, _ = settle_selection("totals", f"{side}_{lo:g}", home_score, away_score)
            r_hi, _ = settle_selection("totals", f"{side}_{hi:g}", home_score, away_score)
            return _combine_halves(r_lo, r_hi), (
                f"total {total} vs línea de cuarto {point} ({side}): mitades {lo:g}={r_lo}, {hi:g}={r_hi}"
            )
        if total == point:
            return "push", f"total {total} == línea {point}"
        went_over = total > point
        won = (side == "over" and went_over) or (side == "under" and not went_over)
        return ("won" if won else "lost"), f"total {total} vs línea {point} ({side})"

    if market_key == "spreads":
        side, point = parse_point_suffix(selection)
        if point is None or side not in ("home", "away"):
            return "unsupported", f"no se pudo interpretar la línea de hándicap: {selection}"
        if is_quarter_line(point):
            lo, hi = point - 0.25, point + 0.25
            r_lo, _ = settle_selection("spreads", f"{side}_{lo:g}", home_score, away_score)
            r_hi, _ = settle_selection("spreads", f"{side}_{hi:g}", home_score, away_score)
            return _combine_halves(r_lo, r_hi), (
                f"hándicap de cuarto {side} {point:+g} con marcador {home_score}-{away_score}: "
                f"mitades {lo:g}={r_lo}, {hi:g}={r_hi}"
            )
        adjusted_home = home_score + (point if side == "home" else 0)
        adjusted_away = away_score + (point if side == "away" else 0)
        if adjusted_home == adjusted_away:
            return "push", f"hándicap empata {adjusted_home}-{adjusted_away}"
        home_covers = adjusted_home > adjusted_away
        won = (side == "home" and home_covers) or (side == "away" and not home_covers)
        return ("won" if won else "lost"), f"ajustado {adjusted_home:.1f}-{adjusted_away:.1f} ({side} {point:+})"

    if market_key == "btts":
        if selection not in ("yes", "no"):
            return "unsupported", f"selección desconocida para btts: {selection}"
        both_scored = home_score > 0 and away_score > 0
        actual = "yes" if both_scored else "no"
        detail = f"marcador {home_score}-{away_score} -> ¿ambos anotaron? {actual}"
        return ("won" if selection == actual else "lost"), detail

    return "unsupported", f"market_key no soportado para liquidación automática: {market_key}"
