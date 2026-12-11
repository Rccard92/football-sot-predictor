"""Linea piu' sicura per la spia «quota molto alta» (app/services/cecchino_v5/quota_check.py, 11/12/2026)."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from app.services.cecchino_v5 import quota_check as qc

DAY = date(2026, 12, 11)


def play(**kw):
    base = {"market_key": "STAT:sot:home:over:5.5", "expected": 6.74, "specialist": "colpo_porta_casa", "day": DAY,
            "label": "Udinese over 5,5 tiri in porta", "legs_json": {"kind": "colpo"}}
    return SimpleNamespace(**{**base, **kw})


def test_safer_line_of_a_singola_matches_the_gamba_of_the_same_match():
    # Udinese-Frosinone 11/12/2026: singola over 5,5 (64%), la multipla dello stesso modello era over 4,5 al 77,79%
    s = qc.safer_line(play())
    assert s["market_key"] == "STAT:sot:home:over:4.5" and s["label"] == "Udinese over 4,5 tiri in porta"
    assert s["line"] == 4.5 and s["direction"] == "over"
    assert abs(s["probability"] - 0.7779) < 0.002
    assert s["min_quota"] == round(1.05 / s["probability"], 2)


def test_safer_line_goes_up_for_an_under_and_uses_the_scheda_model():
    p = play(market_key="STAT:sot:total:under:14.5", expected=12.557, specialist="cons_porta_squadra", label="Tiri in porta totali under 14,5",
             legs_json={"kind": "scheda", "model": "v5.3", "pick_label": "Tiri in porta totali under 14,5"})
    s = qc.safer_line(p)
    assert s["market_key"] == "STAT:sot:total:under:15.5" and s["label"] == "Tiri in porta totali under 15,5"
    assert 0.71 < s["probability"] < 1.0


def test_no_safer_line_where_it_makes_no_sense():
    assert qc.safer_line(play(market_key="PLAYER:shots:2:99")) is None  # giocatori: no
    assert qc.safer_line(play(expected=None)) is None
    assert qc.safer_line(play(market_key="STAT:sot:home:over:0.5")) is None  # sotto 0,5 non c'e' linea
    assert qc.safer_line(play(market_key="STAT:sot:home:over:x")) is None
    assert qc.safer_line(play(label="Altro testo"))["label"] is None  # etichetta non riconosciuta: la pagina usa la chiave
    assert qc.safe_safer_line(object()) is None and qc.safe_safer_line(None) is None


def test_alarm_gap_example_from_the_request():
    # stima 64%, quota 2,25 -> 44%: 20 punti sotto, spia; stima 70%, quota 1,60 -> 62,5%: conviene
    assert 0.6447 - 1 / 2.25 >= qc.ALARM_GAP
    assert 0.70 - 1 / 1.60 < qc.ALARM_GAP
