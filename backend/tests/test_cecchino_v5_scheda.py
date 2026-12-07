"""Scheda V5 per mercato: una giocata per mercato o nessun consiglio (app/services/cecchino_v5/scheda.py)."""

from __future__ import annotations

from app.services.cecchino_v5 import scheda as s
from app.services.cecchino_v5.constants import CONS_GATE_N


def cand(p: float, quota: float | None, key: str = "STAT:sot:total:over:7.5") -> s.Cand:
    return s.Cand(key, key, p, quota, 8 if quota else -1)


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


def test_player_candidates_use_ladder_and_bet365():
    rows = [(
        {"player_api_id": 7, "name": "Rossi", "team": "Casa", "stat": "shots", "k": 1, "probability": 0.82, "bet365": None,
         "ladder": [{"stat": "shots", "k": 2, "probability": 0.70, "bet365": 1.66}, {"stat": "sot", "k": 2, "probability": 0.4, "bet365": 3.5}]},
        None,
    )]
    shots = {c.market_key: c for c in s.player_candidates(rows, "shots")}
    assert set(shots) == {"PLAYER:shots:1:7", "PLAYER:shots:2:7"}
    assert shots["PLAYER:shots:2:7"].quota == 1.66 and shots["PLAYER:shots:2:7"].label == "Rossi almeno 2 tiri"
    assert shots["PLAYER:shots:1:7"].quota is None
    assert s.pick(list(shots.values())).market_key == "PLAYER:shots:2:7"  # 1+ all'82% paga meno di 1,41
    assert [c.market_key for c in s.player_candidates(rows, "sot")] == ["PLAYER:sot:2:7"]


def test_track_prefers_sealed_advice_and_applies_rule():
    rows = [
        (1, "prob_m1porta_1", "PLAYER:sot:1:5", 0.70, 1.50, "persa"),
        (1, "cons_porta_giocatore", "PLAYER:sot:1:9", 0.68, 1.55, "vinta"),  # il consiglio vince sulla famiglia
        (2, "gioc_angoli_tot", "STAT:corners:total:over:8.5", 0.72, 1.30, "vinta"),  # quota sotto 1,41: fuori
        (3, "gioc_angoli_tot", "STAT:corners:total:over:8.5", 0.72, 1.50, "persa"),
        (3, "combo_gioc", "COMBO:giocabili", 0.5, 3.0, "vinta"),
    ]
    t = s.track_from_rows(rows)
    assert t["porta_giocatore"] == {"n": 1, "won": 1, "p_sum": 0.68}
    assert t["angoli"]["n"] == 1 and t["angoli"]["won"] == 0


def test_gate_states():
    n = CONS_GATE_N
    assert s.gate({"tiri_squadra": {"n": 10, "won": 5, "p_sum": 7.0}}, "tiri_squadra")["state"] == s.STATE_TRIAL
    assert s.gate({"angoli": {"n": 10, "won": 9, "p_sum": 7.0}}, "angoli")["state"] == s.STATE_OFF
    ok = s.gate({"angoli": {"n": n, "won": int(n * 0.70), "p_sum": n * 0.72}}, "angoli")
    assert ok["state"] == s.STATE_OK
    bad = s.gate({"cartellini": {"n": n, "won": int(n * 0.5), "p_sum": n * 0.75}}, "cartellini")
    assert bad["state"] == s.STATE_BAD
    assert "non affidabile" in s.gate_reason(bad)


def test_live_row_hides_pick_when_market_off():
    g = s.gate({}, "cartellini")
    row = s.live_row("cartellini", "Cartellini", "team", [cand(0.70, 1.55, "STAT:cards:total:over:3.5")], g)
    assert row["pick"] is None and row["reason"].startswith("Escluso")
    g = s.gate({}, "tiri_squadra")
    row = s.live_row("tiri_squadra", "Tiri", "team", [cand(0.70, 1.55)], g)
    assert row["pick"]["probability"] == 0.70 and row["reason"] is None
    row = s.live_row("tiri_squadra", "Tiri", "team", [cand(0.95, 1.02)], g)
    assert row["pick"] is None and "1,41" in row["reason"]
