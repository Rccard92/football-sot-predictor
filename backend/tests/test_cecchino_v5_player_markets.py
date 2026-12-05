"""Esami M1b, F1, P1: taratura logistica, falli e parate attesi della squadra, quota dei falli del giocatore."""

from __future__ import annotations

import random
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.cecchino_v5.player_markets import (
    FoulShare,
    SaveRatio,
    TeamStat,
    _sigmoid,
    _logit,
    fit_logistic,
    recalibrate,
)


def test_fit_logistic_recovers_the_correction():
    rng = random.Random(1)
    pairs = []
    for _ in range(6000):
        p = rng.uniform(0.05, 0.9)
        true = _sigmoid(0.3 + 1.5 * _logit(p))
        pairs.append((p, rng.random() < true))
    a, b = fit_logistic(pairs)
    assert abs(a - 0.3) < 0.15 and abs(b - 1.5) < 0.2
    assert abs(recalibrate(0.37, (0.0, 1.0)) - 0.37) < 1e-9
    assert recalibrate(0.35, (a, b)) > 0.35  # chi tira tanto: la taratura alza le linee alte


def _league(n: int = 44):
    """4 squadre a rotazione: A fa 16 falli a partita, le altre 10; ogni squadra para 3 su 9 tiri in porta subiti."""
    teams = ["A", "B", "C", "D"]
    fixtures, rows = {}, []
    start = date(2026, 8, 10)
    for i in range(n):
        home, away = teams[i % 4], teams[(i + 1 + i // 4) % 4]
        if home == away:
            away = teams[(i + 2) % 4]
        fid = 900 + i
        fh, fa = (16 if home == "A" else 10), (16 if away == "A" else 10)
        fixtures[fid] = SimpleNamespace(
            id=fid, league_code="I1", match_date=start + timedelta(days=i), referee="Mario Rossi", home=home, away=away,
            home_team_api_id=ord(home), away_team_api_id=ord(away),
            stats_json={"home": {"fouls": fh, "saves": 3, "sot": 4}, "away": {"fouls": fa, "saves": 3, "sot": 4}},
        )
        for team, side_fouls in ((home, fh), (away, fa)):
            tid = ord(team)
            for j in range(11):
                pid = tid * 100 + j
                fouls = 0 if j == 0 else (side_fouls - 10 + 1 if j == 9 else 1)  # il 9 fa i falli in piu'
                rows.append(SimpleNamespace(fixture_id=fid, team_api_id=tid, player_api_id=pid, position="G" if j == 0 else "M",
                                            minutes=90, started=True, shots_total=0, shots_on=0, fouls_committed=fouls))
    return fixtures, rows


def test_team_fouls_follow_the_team_and_need_enough_league_matches():
    fixtures, _ = _league()
    idx = TeamStat(fixtures, "fouls")
    first = fixtures[900]
    assert idx.expect(first, "home", 10.0) is None  # nessuna partita precedente nel campionato
    last = fixtures[943]
    a_side = "home" if last.home == "A" else ("away" if last.away == "A" else None)
    other = "away" if a_side == "home" else "home"
    if a_side is not None:
        assert idx.expect(last, a_side, 5.0) > idx.expect(last, other, 5.0)
    assert abs(idx.expect(last, "home", 10.0, 1.0) / idx.expect(last, "home", 10.0, 0.0) - 1.0) < 0.05  # arbitro nella media


def test_foul_share_and_save_ratio():
    fixtures, rows = _league()
    share = FoulShare(rows, fixtures)
    day = date(2026, 12, 1)
    heavy = share.share(ord("A") * 100 + 9, "M", "I1", day)
    light = share.share(ord("A") * 100 + 3, "M", "I1", day)
    assert heavy > 2 * light
    assert share.rate90(ord("A") * 100 + 9, "M", "I1", day) > share.rate90(ord("A") * 100 + 3, "M", "I1", day)
    ratio = SaveRatio(fixtures)
    assert ratio.ratio("I1", date(2026, 8, 12)) is None  # meno di 50 tiri in porta
    assert abs(ratio.ratio("I1", day) - 0.75) < 1e-9
