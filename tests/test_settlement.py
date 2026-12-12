import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from valuebet.settlement import settle_selection


def test_h2h_home_win():
    result, _ = settle_selection("h2h", "home", 2, 1)
    assert result == "won"


def test_h2h_home_selection_but_away_won():
    result, _ = settle_selection("h2h", "home", 0, 1)
    assert result == "lost"


def test_h2h_draw():
    result, _ = settle_selection("h2h", "draw", 1, 1)
    assert result == "won"
    result, _ = settle_selection("h2h", "home", 1, 1)
    assert result == "lost"


def test_h2h_unknown_selection():
    result, _ = settle_selection("h2h", "over", 1, 1)
    assert result == "unsupported"


def test_totals_over_wins():
    result, _ = settle_selection("totals", "over_2.5", 2, 1)  # total 3 > 2.5
    assert result == "won"


def test_totals_under_wins():
    result, _ = settle_selection("totals", "under_2.5", 1, 0)  # total 1 < 2.5
    assert result == "won"


def test_totals_push_on_whole_number_line():
    result, _ = settle_selection("totals", "over_2", 1, 1)  # total 2 == línea 2
    assert result == "push"


def test_totals_malformed_selection():
    result, _ = settle_selection("totals", "over", 2, 1)
    assert result == "unsupported"


def test_spreads_home_covers():
    # Hándicap -1.5 para el local: local gana 3-1 -> ajustado 1.5-1 -> cubre
    result, _ = settle_selection("spreads", "home_-1.5", 3, 1)
    assert result == "won"


def test_spreads_home_does_not_cover():
    # Local gana 1-0 pero con -1.5 el ajustado es -0.5-0 -> no cubre
    result, _ = settle_selection("spreads", "home_-1.5", 1, 0)
    assert result == "lost"


def test_spreads_push():
    result, _ = settle_selection("spreads", "home_-1.0", 2, 1)  # ajustado 1-1
    assert result == "push"


def test_unsupported_market():
    result, _ = settle_selection("player_props", "anytime_scorer", 1, 1)
    assert result == "unsupported"


def test_btts_yes_wins_when_both_score():
    result, _ = settle_selection("btts", "yes", 2, 1)
    assert result == "won"


def test_btts_yes_loses_when_one_team_does_not_score():
    result, _ = settle_selection("btts", "yes", 2, 0)
    assert result == "lost"


def test_btts_no_wins_when_one_team_does_not_score():
    result, _ = settle_selection("btts", "no", 3, 0)
    assert result == "won"


def test_btts_no_wins_on_scoreless_draw():
    result, _ = settle_selection("btts", "no", 0, 0)
    assert result == "won"


def test_btts_no_loses_when_both_score():
    result, _ = settle_selection("btts", "no", 1, 1)
    assert result == "lost"


def test_btts_unknown_selection():
    result, _ = settle_selection("btts", "over", 1, 1)
    assert result == "unsupported"


# --- Líneas asiáticas de cuarto (x.25 / x.75): medio ganado / medio perdido ---
import pytest


@pytest.mark.parametrize(
    "market,selection,home,away,expected",
    [
        # over 2.25 = mitad over 2.0 + mitad over 2.5
        ("totals", "over_2.25", 1, 0, "lost"),       # total 1: ambas pierden
        ("totals", "over_2.25", 1, 1, "half_lost"),  # total 2: 2.0 empuja, 2.5 pierde
        ("totals", "over_2.25", 2, 1, "won"),        # total 3: ambas ganan
        # over 2.75 = mitad over 2.5 + mitad over 3.0
        ("totals", "over_2.75", 1, 1, "lost"),       # total 2
        ("totals", "over_2.75", 2, 1, "half_won"),   # total 3: 2.5 gana, 3.0 empuja
        ("totals", "over_2.75", 2, 2, "won"),        # total 4
        # under 2.25 = mitad under 2.0 + mitad under 2.5
        ("totals", "under_2.25", 1, 0, "won"),
        ("totals", "under_2.25", 1, 1, "half_won"),  # total 2: 2.0 empuja, 2.5 gana
        ("totals", "under_2.25", 2, 1, "lost"),
        # under 2.75 = mitad under 2.5 + mitad under 3.0
        ("totals", "under_2.75", 1, 1, "won"),
        ("totals", "under_2.75", 2, 1, "half_lost"),  # total 3: 2.5 pierde, 3.0 empuja
        ("totals", "under_2.75", 2, 2, "lost"),
        # casos reales liquidados mal antes del fix (daily_picks ids 25, 120, 187)
        ("totals", "over_4.75", 0, 5, "half_won"),
        ("totals", "over_4.25", 2, 2, "half_lost"),
        ("totals", "under_2.25", 1, 1, "half_won"),
        # líneas "normales" no cambian
        ("totals", "over_2.5", 2, 1, "won"),
        ("totals", "over_3.0", 2, 1, "push"),
    ],
)
def test_quarter_line_totals(market, selection, home, away, expected):
    result, detail = settle_selection(market, selection, home, away)
    assert result == expected, detail


@pytest.mark.parametrize(
    "selection,home,away,expected",
    [
        # home -0.25 = mitad home 0 + mitad home -0.5
        ("home_-0.25", 1, 1, "half_lost"),  # empate: 0 empuja, -0.5 pierde
        ("home_-0.25", 2, 1, "won"),
        ("home_-0.25", 0, 1, "lost"),
        # home +0.25 = mitad home 0 + mitad home +0.5
        ("home_0.25", 1, 1, "half_won"),    # empate: 0 empuja, +0.5 gana
        ("home_0.25", 0, 1, "lost"),
        # home -0.75 = mitad home -0.5 + mitad home -1.0
        ("home_-0.75", 1, 0, "half_won"),   # gana por 1: -0.5 gana, -1.0 empuja
        ("home_-0.75", 2, 0, "won"),
        ("home_-0.75", 1, 1, "lost"),
        # away -0.75 con visitante ganando por 1
        ("away_-0.75", 0, 1, "half_won"),
        ("away_-1.25", 0, 1, "half_lost"),  # -1.0 empuja, -1.5 pierde
    ],
)
def test_quarter_line_spreads(selection, home, away, expected):
    result, detail = settle_selection("spreads", selection, home, away)
    assert result == expected, detail


def test_is_quarter_line():
    from valuebet.settlement import is_quarter_line

    assert is_quarter_line(2.25) and is_quarter_line(2.75) and is_quarter_line(-0.25) and is_quarter_line(-1.75)
    assert not is_quarter_line(2.5) and not is_quarter_line(3.0) and not is_quarter_line(0) and not is_quarter_line(None)
