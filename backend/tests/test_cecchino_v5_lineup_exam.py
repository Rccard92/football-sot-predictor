"""Esame C1 formazioni: ritmi dei giocatori solo dal passato, indice della formazione rispetto al solito."""

from __future__ import annotations

import math
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.cecchino_v5.lineup_exam import LineupIndex, nb_logpmf


def _setup(star_plays_last: bool):
    fixtures, rows = {}, []
    start = date(2026, 9, 1)
    for i in range(7):
        fid = 100 + i
        fixtures[fid] = SimpleNamespace(id=fid, match_date=start + timedelta(days=7 * i), league_code="I1")
        starters = list(range(1, 11))  # 10 gregari
        star_in = i < 6 or star_plays_last
        starters.append(99 if star_in else 50)
        for p in starters:
            shots = 5 if p == 99 else 1
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=p, position="F" if p in (99, 50) else "M",
                                        minutes=90, started=True, shots_total=shots, shots_on=shots // 2))
        if i < 6:  # il sostituto ha giocato altrove senza tirare: ritmo basso
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=8, player_api_id=50, position="F", minutes=90, started=False,
                                        shots_total=None, shots_on=None))
    return LineupIndex(rows, fixtures), fixtures


def test_ratio_drops_when_the_main_shooter_is_out():
    idx, fx = _setup(star_plays_last=False)
    last = fx[106]
    r = idx.ratio(106, 7, "I1", last.match_date, "shots")
    assert r is not None and r < 0.9
    idx2, fx2 = _setup(star_plays_last=True)
    r2 = idx2.ratio(106, 7, "I1", fx2[106].match_date, "shots")
    assert r2 is not None and abs(r2 - 1.0) < 0.05


def test_rates_use_only_previous_matches():
    idx, fx = _setup(star_plays_last=True)
    first = fx[100].match_date
    # prima della prima partita nessun dato: il ritmo e' 0 (nessuna media di ruolo ancora)
    assert idx.rate(99, "F", "I1", first, "shots") == 0.0
    assert idx.rate(99, "F", "I1", first + timedelta(days=1), "shots") > 1.0


def test_nb_logpmf_sums_to_one():
    total = sum(math.exp(nb_logpmf(x, 4.5, 6.0)) for x in range(80))
    assert abs(total - 1.0) < 1e-6


def test_player_model_lambda_from_past_and_poisson():
    from app.services.cecchino_v5.player_exam import PlayerModel, poisson_at_least

    fixtures, rows = {}, []
    start = date(2026, 9, 1)
    for i in range(6):
        fid = 200 + i
        fixtures[fid] = SimpleNamespace(id=fid, match_date=start + timedelta(days=7 * i), league_code="I1", home_team_api_id=7,
                                        away_team_api_id=8, home="A", away="B")
        rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=9, position="F", minutes=90, started=True,
                                    shots_total=3, shots_on=1))
    m = PlayerModel(rows, fixtures)
    day = start + timedelta(days=7 * 5)
    lam = m.lam(9, "F", "I1", day, "sot")
    assert 0.8 < lam < 1.1  # 1 tiro in porta a partita, minuti attesi poco sotto 90
    assert len(m.samples) == 6
    assert abs(poisson_at_least(1.0, 1) - (1 - math.exp(-1.0))) < 1e-9


def test_player_lines_live_from_official_lineup_and_settlement():
    from app.services.cecchino_v5.player_exam import PlayerModel
    from app.services.cecchino_v5.players_live import parse_player_key, player_lines, settle_player

    fixtures, rows = {}, []
    start = date(2026, 9, 1)
    for i in range(8):
        fid = 300 + i
        fixtures[fid] = SimpleNamespace(id=fid, match_date=start + timedelta(days=7 * i), league_code="I1", home_team_api_id=7,
                                        away_team_api_id=8, home="A", away="B")
        for p in range(1, 12):
            shooter = p == 9
            rows.append(SimpleNamespace(fixture_id=fid, team_api_id=7, player_api_id=p, position="F" if shooter else "D",
                                        minutes=90, started=True, shots_total=3 if shooter else 0, shots_on=1 if shooter else 0))
    model = PlayerModel(rows, fixtures)
    starters = [{"id": p, "pos": "F" if p == 9 else "D", "name": f"P{p}"} for p in range(1, 12)]
    f = SimpleNamespace(
        match_date=start + timedelta(days=60), league_code="I1", home_team="Squadra A", away_team="Squadra B",
        home_team_history=None, away_team_history=None,
        lineups_json={"home": {"starters": starters}, "away": {"starters": starters}},
    )
    lines = player_lines(model, SimpleNamespace(dynamic={}), f)
    assert lines and all(x["name"] == "P9" for x in lines)  # solo chi tira davvero supera il 60%
    top = lines[0]
    assert top["probability"] >= 0.9 and top["min_quota"] == round(1.05 / top["probability"], 2)
    assert parse_player_key(top["market_key"]) == ("shots", 1, 9)
    # senza formazione ufficiale nessuna linea
    f.lineups_json = {"home": {"starters": starters[:5]}, "away": {"starters": starters}}
    assert player_lines(model, SimpleNamespace(dynamic={}), f) == []
    assert settle_player(None) == "void"
    assert settle_player(SimpleNamespace(minutes=0, shots_total=None)) == "void"
    assert settle_player(SimpleNamespace(minutes=70, shots_total=None)) == "persa"
    assert settle_player(SimpleNamespace(minutes=70, shots_total=2)) == "vinta"
