"""Scheda V5 per mercato e sua prova (app/services/cecchino_v5/scheda.py, docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services.cecchino_v5 import scheda as s


def cand(p: float, quota: float | None, key: str = "STAT:sot:total:over:7.5", quality: list[str] | None = None) -> s.Cand:
    return s.Cand(key, key, p, quota, 8 if quota else -1, detail={"quality": quality or []})


def outs(n: int, won: int, p: float, q: float, flagged: bool | None = None, real: bool = True) -> list[s.Outcome]:
    return [s.Outcome(p, q, i < won, real, flagged) for i in range(n)]


def test_rule_needs_probability_quota_and_minimum():
    assert cand(0.70, 1.50).passes()
    assert not cand(0.60, 1.80).passes()  # sotto il 65%
    assert not cand(0.85, 1.30).passes()  # quota sotto 1,41
    assert not cand(0.66, 1.45).passes()  # sotto la quota minima 1,05 / 0,66 = 1,59
    # senza quota del book conta la quota minima: >= 1,41 solo fino a circa il 74%
    assert cand(0.70, None).passes()
    assert not cand(0.80, None).passes()


def test_pick_takes_highest_probability_then_quota():
    a, b, c = cand(0.72, 1.50, "a"), cand(0.74, 1.45, "b"), cand(0.74, 1.48, "c")
    assert s.pick([a, b, c]).market_key == "c"
    assert s.pick([cand(0.9, 1.1)]) is None
    assert s.pick(None) is None


def test_player_candidates_use_ladder_bet365_and_quality():
    rows = [(
        {"player_api_id": 7, "name": "Rossi", "team": "Casa", "stat": "shots", "k": 1, "probability": 0.82, "bet365": None,
         "lineup_source": "probabile",
         "ladder": [{"stat": "shots", "k": 2, "probability": 0.70, "bet365": 1.66}, {"stat": "sot", "k": 2, "probability": 0.4, "bet365": 3.5}]},
        None,
    )]
    shots = {c.market_key: c for c in s.player_candidates(rows, "shots")}
    assert set(shots) == {"PLAYER:shots:1:7", "PLAYER:shots:2:7"}
    assert shots["PLAYER:shots:2:7"].quota == 1.66 and shots["PLAYER:shots:2:7"].label == "Rossi almeno 2 tiri"
    assert shots["PLAYER:shots:2:7"].detail["quality"] == [s.Q_PROBABLE]
    assert s.pick(list(shots.values())).market_key == "PLAYER:shots:2:7"  # 1+ all'82% paga meno di 1,41


def test_team_quality_flags():
    assert s.team_quality("shots", 8, 20, None) == [s.Q_SHORT]
    assert s.team_quality("cards", 20, 20, None) == [s.Q_REFEREE]
    assert s.team_quality("cards", 20, 20, "Rossi") == []


def test_outcomes_prefer_sealed_advice_found_quota_and_rule():
    rows = [
        {"fixture_id": 1, "specialist": "prob_m1porta_1", "market_key": "PLAYER:sot:1:5", "probability": 0.70, "quota": 1.50,
         "bookmaker_id": -1, "result": "persa"},
        {"fixture_id": 1, "specialist": "cons_porta_giocatore", "market_key": "PLAYER:sot:1:9", "probability": 0.68, "quota": 1.55,
         "bookmaker_id": -1, "result": "vinta", "legs": {"quality": ["formazione probabile"]}, "found": 1.80},
        {"fixture_id": 2, "specialist": "gioc_angoli_tot", "market_key": "STAT:corners:total:over:8.5", "probability": 0.72,
         "quota": 1.30, "bookmaker_id": 8, "result": "vinta"},  # quota sotto 1,41: fuori
        {"fixture_id": 3, "specialist": "gioc_angoli_tot", "market_key": "STAT:corners:total:over:8.5", "probability": 0.72,
         "quota": 1.50, "bookmaker_id": 8, "result": "persa"},
        {"fixture_id": 3, "specialist": "combo_gioc", "market_key": "COMBO:giocabili", "probability": 0.5, "quota": 3.0,
         "bookmaker_id": 0, "result": "vinta"},
    ]
    o = s.outcomes_from_rows(rows)
    assert o["porta_giocatore"] == [s.Outcome(0.68, 1.80, True, True, True)]  # consiglio, quota trovata, bollino
    assert o["angoli"] == [s.Outcome(0.72, 1.50, False, True, None)]


def test_wilson_bounds():
    lo, hi = s.wilson(70, 100)
    assert 0.63 < lo < 0.70 < hi < 0.76
    assert s.wilson(0, 0) == (0.0, 1.0)


def test_judge_trial_early_failure_and_exit():
    # sotto 100: in prova anche se va male; dal 11/12/2026 anche angoli e cartellini (prima esclusi)
    assert s.gate_from_outcomes(outs(19, 7, 0.70, 1.50), "tiri_giocatore")["state"] == s.STATE_TRIAL
    assert s.gate_from_outcomes(outs(40, 35, 0.70, 1.50), "angoli")["state"] == s.STATE_TRIAL
    assert s.gate_from_outcomes(outs(40, 30, 0.70, 1.50), "cartellini")["state"] == s.STATE_TRIAL
    # da 100: anche nel caso migliore sotto la stima -> bocciato
    g = s.gate_from_outcomes(outs(100, 50, 0.70, 1.50), "tiri_giocatore")
    assert g["state"] == s.STATE_BAD and "caso migliore" in g["reason"]
    # a 100 con numeri in linea: ancora in prova
    assert s.gate_from_outcomes(outs(100, 72, 0.70, 1.50), "tiri_squadra")["state"] == s.STATE_TRIAL
    # a 300: promosso se tarato e in profitto anche nel caso peggiore
    ok = s.gate_from_outcomes(outs(300, 225, 0.73, 1.50), "angoli")
    assert ok["state"] == s.STATE_OK and ok["roi_low"] > 0
    # a 300 tarato ma quota troppo bassa: profitto non dimostrato -> bocciato
    flat = s.gate_from_outcomes(outs(300, 219, 0.73, 1.38), "tiri_squadra")
    assert flat["state"] == s.STATE_BAD and "profitto" in flat["reason"]
    # a 300 vince 5 punti meno della stima -> bocciato
    assert s.gate_from_outcomes(outs(300, 204, 0.73, 1.60), "tiri_squadra")["state"] == s.STATE_BAD


def test_roi_and_real_share():
    g = s.gate_from_outcomes(outs(10, 5, 0.7, 2.0, real=False) + outs(10, 5, 0.7, 2.0, real=True), "parate")
    assert g["roi"] == pytest.approx(0.0)
    assert g["real_share"] == pytest.approx(0.5)


def test_quality_filter_hides_flagged_picks():
    o = outs(60, 30, 0.60, 1.50, flagged=True) + outs(60, 45, 0.60, 1.50, flagged=False)
    g = s.gate_from_outcomes(o, "tiri_squadra")
    assert g["quality_filter"] is True
    assert s.hidden_reason(g, cand(0.70, None, quality=[s.Q_SHORT])).startswith("Dati scarsi")
    assert s.hidden_reason(g, cand(0.70, None)) is None


def test_live_row_states_and_reasons():
    g = s.gate_from_outcomes([], "cartellini")
    row = s.live_row("cartellini", "Cartellini", "team", [cand(0.70, 1.55, "STAT:cards:total:over:3.5")], g)
    # dal 11/12/2026 i cartellini non sono piu' esclusi a priori: in prova, la giocata si mostra
    assert row["pick"] is not None and row["reason"] is None and row["state"] == s.STATE_TRIAL
    g = s.gate_from_outcomes([], "tiri_squadra")
    row = s.live_row("tiri_squadra", "Tiri", "team", [cand(0.70, 1.55)], g)
    assert row["pick"]["probability"] == 0.70 and row["reason"] is None
    row = s.live_row("tiri_squadra", "Tiri", "team", [cand(0.95, 1.02)], g)
    assert row["pick"] is None and "1,41" in row["reason"]


class _Db:
    """Sessione finta per save_found_quota: get per id, nessuna quota gia' salvata."""

    def __init__(self, play, fixture):
        self.objs = {"CecchinoV5Play": play, "CecchinoV4Fixture": fixture}
        self.added = []

    def get(self, model, _id):
        return self.objs.get(model.__name__)

    def execute(self, *_a, **_k):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(first=lambda: None, __iter__=lambda self: iter([])))

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass


def test_found_quota_only_before_kickoff(monkeypatch):
    monkeypatch.setattr(s, "found_quotes", lambda db, ids: {})
    now = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)
    play = SimpleNamespace(id=5, specialist="cons_tiri_squadra", status="consiglio", fixture_id=9)
    user = SimpleNamespace(id=3, first_name="Gio", last_name="V")
    later = SimpleNamespace(kickoff_at=now + timedelta(hours=1))
    db = _Db(play, later)
    s.save_found_quota(db, SimpleNamespace(user=user), 5, 1.62, now=now)
    assert db.added and db.added[0].quota == 1.62 and db.added[0].user_key == "u3"
    started = SimpleNamespace(kickoff_at=now - timedelta(minutes=1))
    with pytest.raises(s.FoundQuoteError) as e:
        s.save_found_quota(_Db(play, started), SimpleNamespace(user=user), 5, 1.62, now=now)
    assert e.value.status == 409
    hidden = SimpleNamespace(id=5, specialist="cons_angoli", status="nascosta", fixture_id=9)
    with pytest.raises(s.FoundQuoteError) as e:
        s.save_found_quota(_Db(hidden, later), SimpleNamespace(user=user), 5, 1.62, now=now)
    assert e.value.status == 404
