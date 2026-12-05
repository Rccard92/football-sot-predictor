"""Esame M1 motore giocatori: quota del giocatore sui tiri della squadra, formazione, distribuzione."""

from __future__ import annotations

import math
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.cecchino_v5.player_engine import CumLog, ShareModel, _lam, prob_at_least
from app.services.cecchino_v5.player_exam import PlayerModel, poisson_at_least


def _data(star_last: bool):
    """Squadra 7, 8 partite, 20 tiri a partita: il 9 (attaccante) ne fa 6, gli altri 9 di movimento 1 a testa (+5 a caso)."""
    fixtures, rows = {}, []
    start = date(2026, 9, 1)
    for i in range(8):
        fid = 500 + i
        last = i == 7
        fixtures[fid] = SimpleNamespace(id=fid, match_date=start + timedelta(days=7 * i), league_code="I1",
                                        home_team_api_id=7, away_team_api_id=8, home="A", away="B",
                                        stats_json={"home": {"shots": 20, "sot": 7}, "away": {"shots": 10, "sot": 3}})
        players = [1] + list(range(2, 9)) + [10, 9 if (star_last or not last) else 50]
        for p in players:
            pos = "G" if p == 1 else ("F" if p in (9, 50) else "M")
            shots = 0 if p == 1 else (6 if p == 9 else 1)
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=p, position=pos, minutes=90,
                                        started=True, shots_total=shots, shots_on=shots // 2))
        if not last:  # il 50 gioca altrove poco e senza tirare
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=8, player_api_id=50, position="F", minutes=90,
                                        started=False, shots_total=0, shots_on=0))
    return fixtures, rows


def test_cum_log_uses_only_previous_days():
    log = CumLog([(date(2026, 9, 1), (1.0, 2.0)), (date(2026, 9, 8), (1.0, 3.0))], 2)
    assert log.before(date(2026, 9, 1)) == (0.0, 0.0)
    assert log.before(date(2026, 9, 2)) == (1.0, 2.0)
    assert log.before(date(2026, 10, 1)) == (2.0, 5.0)


def test_share_and_lineup_ratio():
    fixtures, rows = _data(star_last=False)
    share = ShareModel(rows, fixtures)
    model = PlayerModel(rows, fixtures)
    day = fixtures[507].match_date
    s9 = share.share(9, "F", "I1", day, "shots")
    s2 = share.share(2, "M", "I1", day, "shots")
    assert s9 > 3 * s2 and 0.1 < s9 < 0.35  # il 9 fa 6 tiri su 20
    r = share.lineup_ratio(507, 7, day, "shots", model)
    assert r is not None and r > 1.1  # manca chi tira di piu': il solito pesava di piu'
    fixtures2, rows2 = _data(star_last=True)
    share2 = ShareModel(rows2, fixtures2)
    r2 = share2.lineup_ratio(507, 7, fixtures2[507].match_date, "shots", PlayerModel(rows2, fixtures2))
    assert r2 is not None and abs(r2 - 1.0) < 0.05


def test_variants_and_distribution():
    s = {"lamA_shots": 1.2, "lamS_shots": 1.0, "ratio_shots": 1.21}
    assert _lam(s, "shots", "A") == 1.2
    assert _lam(s, "shots", "SL0.0") == 1.0
    assert abs(_lam(s, "shots", "SL1.0") - 1.21) < 1e-9
    assert abs(_lam(s, "shots", "SL0.5") - 1.1) < 1e-9
    assert abs(prob_at_least(1.0, 1, None) - poisson_at_least(1.0, 1)) < 1e-12
    # binomiale negativa: piu' code, piu' probabilita' per 3+ con la stessa media
    assert prob_at_least(1.0, 3, 2.0) > prob_at_least(1.0, 3, None)
    assert abs(prob_at_least(1.0, 1, 1e6) - (1 - math.exp(-1.0))) < 1e-4
