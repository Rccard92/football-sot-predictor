"""Esame C3 giocatori al mattino: formazione = titolari dell'ultima partita, rimborso se non gioca."""

from __future__ import annotations

import math
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.cecchino_v5.morning_exam import MorningIndex, measure_rates, morning_p, pick_lines, summarize
from app.services.cecchino_v5.player_exam import PlayerModel


def _data(n_games: int = 8):
    """Squadra 7: giocatori 1-10 sempre titolari; 11 titolare fino alla penultima, poi 12 al suo posto e 11 in panchina."""
    fixtures, rows = {}, []
    start = date(2026, 9, 1)
    for i in range(n_games):
        fid = 400 + i
        fixtures[fid] = SimpleNamespace(id=fid, match_date=start + timedelta(days=7 * i), league_code="I1",
                                        home_team_api_id=7, away_team_api_id=8, home="A", away="B")
        last = i == n_games - 1
        for p in range(1, 11):
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=p, position="G" if p == 1 else "F",
                                        minutes=90, started=True, shots_total=2, shots_on=1))
        rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=11, position="F",
                                    minutes=20 if last else 90, started=not last, shots_total=None, shots_on=None))
        if last:
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=12, position="F", minutes=90,
                                        started=True, shots_total=1, shots_on=0))
    return fixtures, rows, start


def test_candidates_come_from_previous_lineup_without_goalkeeper():
    fixtures, rows, start = _data()
    idx = MorningIndex(rows, fixtures)
    last = fixtures[407]
    cands = idx.candidates(7, last.match_date)
    ids = {pid for pid, _, _ in cands}
    assert ids == set(range(2, 12))  # titolari della partita prima, senza il portiere 1, senza il 12
    assert all(g == "fisso" for _, _, g in cands)
    assert idx.candidates(7, start) == []  # nessuna partita prima
    assert idx.outcome(407, 11) == ("panchina", 20.0, 0.0)
    assert idx.outcome(407, 99)[0] == "non_gioca"


def test_rates_and_morning_probability():
    fixtures, rows, start = _data()
    idx = MorningIndex(rows, fixtures)
    model = PlayerModel(rows, fixtures)
    rates = measure_rates(idx, model, start, start + timedelta(days=100))
    fixed = rates["fisso"]
    assert fixed["n"] > 0 and fixed["bench"] > 0 and fixed["bench_minutes"] == 20.0
    assert abs(fixed["start"] + fixed["bench"] + fixed["none"] - 1.0) < 1e-3
    # tutti titolari: p e' quella da titolare; meta' dalla panchina con un quarto dei minuti: p piu' bassa
    lam = 1.5
    p_all = morning_p(lam, 80.0, {"start": 1.0, "bench": 0.0, "bench_minutes": 0.0})
    assert abs(p_all - (1 - math.exp(-lam))) < 1e-9
    p_mix = morning_p(lam, 80.0, {"start": 0.5, "bench": 0.5, "bench_minutes": 20.0})
    assert p_mix < p_all
    assert morning_p(lam, 80.0, {"start": 0.0, "bench": 0.0}) is None


def test_lines_cap_and_void_excluded_from_hits():
    entries = [{"fid": 1, "player": i, "group": "fisso", "p": 0.95 - i * 0.01, "kind": "titolare", "y": i % 2 == 0}
               for i in range(10)]
    entries.append({"fid": 1, "player": 99, "group": "altro", "p": 0.99, "kind": "non_gioca", "y": None})
    entries.append({"fid": 2, "player": 50, "group": "altro", "p": 0.55, "kind": "titolare", "y": True})
    lines = pick_lines(entries)
    assert len(lines) == 8 and all(e["fid"] == 1 for e in lines)  # massimo 8, sotto il 60% fuori
    s = summarize(lines)
    assert s["lines"] == 8 and s["closed"] == 7 and s["void_pct"] == round(1 / 8, 4)
