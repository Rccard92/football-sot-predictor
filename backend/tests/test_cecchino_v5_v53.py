"""V5.3 (docs/v5/esami/V53_PREREGISTRAZIONE.md): arbitro storico, scalino di serie, attese incrociate."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta

import pytest

from app.services.cecchino_v5 import fase2_exam as f2
from app.services.cecchino_v5 import v53
from app.services.cecchino_v5 import v53_exam as exam
from app.services.cecchino_v5.constants import DYNAMIC_PARAMS
from app.services.cecchino_v5.dynamic import DynParams, build_dynamic
from app.services.cecchino_v5.model import History, HistMatch, _build_index, expected_counts, fill_referees

BASE = {"shots": 12.0, "sot": 4.0, "corners": 5.0, "cards": 2.0, "fouls": 12.0}
LIVE_STATS = ("sot", "corners", "cards", "shots")


def league(division: str, season: int, levels: dict[str, float], n: int = 60, referee: str | None = None,
           sot_levels: dict[str, float] | None = None) -> list[HistMatch]:
    """Girone ripetuto: ogni squadra produce base x livello (tiri, tiri in porta, angoli), cartellini e falli fissi."""
    teams = list(levels)
    pairs = [(a, b) for a in teams for b in teams if a != b]
    sot = sot_levels or levels
    out = []
    for i in range(n):
        h, a = pairs[i % len(pairs)]
        values = {
            "shots": (BASE["shots"] * levels[h], BASE["shots"] * levels[a]),
            "sot": (BASE["sot"] * sot[h], BASE["sot"] * sot[a]),
            "corners": (BASE["corners"] * levels[h], BASE["corners"] * levels[a]),
            "cards": (2.0, 2.0),
            "fouls": (12.0, 12.0),
        }
        out.append(HistMatch(division, season, date(season, 8, 1) + timedelta(days=i), h, a, referee, values, None))
    return out


def history(ms: list[HistMatch]) -> History:
    ms.sort(key=lambda m: m.day)
    hist = History(matches=ms, indexes={s: _build_index(ms, s) for s in LIVE_STATS}, goals_index=_build_index(ms, "goals"))
    hist.dynamic = {stat: build_dynamic(ms, hist.indexes[stat], stat, DynParams(*p)) for stat, p in DYNAMIC_PARAMS.items()}
    return hist


def two_tiers() -> list[HistMatch]:
    """P sale da I2 a I1, R scende, N entra nello storico; S esce."""
    return (
        league("I2", 2024, {"P": 1.3, "Q": 1.0, "S": 0.7})
        + league("I1", 2024, {"R": 0.7, "T": 1.0, "U": 1.3})
        + league("I1", 2025, {"P": 0.9, "T": 1.0, "U": 1.1})
        + league("I2", 2025, {"R": 1.0, "Q": 1.0, "N": 1.0})
    )


def test_tier_and_referee_key():
    assert v53.tier("I2") == ("I", 2)
    assert v53.tier("E0") == ("E", 1) and v53.tier("E3") == ("E", 4)
    assert v53.tier("SP1") == ("SP", 1)
    assert v53.referee_key("I1", "Kevin Bonacina, Italy") == v53.referee_key("I1", "K. Bonacina") == "I:k bonacina"
    assert v53.referee_key("SP1", "José Sánchez") == "SP:j sanchez"
    assert v53.referee_key("E0", "K. Bonacina") != v53.referee_key("I1", "K. Bonacina")
    assert v53.referee_key("I1", None) is None


def test_classify_entries():
    assert v53.classify_entries(two_tiers()) == {
        ("P", 2025): v53.KIND_UP,
        ("R", 2025): v53.KIND_DOWN,
        ("N", 2025): v53.KIND_NEW,
    }


def test_empty_config_equals_live_model():
    ms = league("I1", 2025, {"A": 1.5, "B": 0.6, "C": 1.0, "D": 0.9}, referee="M. Rossi")
    hist = history(ms)
    model = v53.V53Model(hist)
    day = ms[-1].day + timedelta(days=1)
    for stat in ("shots", "sot", "corners", "cards"):
        live = expected_counts(hist, f2.stat_spec(stat), division="I1", day=day, home="A", away="B",
                               lambda_home=None, lambda_away=None, referee="M. Rossi")
        got = model.expect(v53.Config(), stat, division="I1", day=day, home="A", away="B", referee="M. Rossi", referee_live="M. Rossi")
        assert got == pytest.approx((live.home, live.away))


def test_step_index_states():
    idx = v53.StepIndex(DynParams(12.0, 5.0, False))
    d0, d1, d2 = date(2025, 5, 1), date(2025, 8, 1), date(2026, 8, 1)
    idx.push("X", d0, 1.5, 0.5)
    before_att, before_def, _ = idx.strength("X", d1)
    assert before_att == pytest.approx(6.5 / 6.0)
    idx.enter("X", d1, v53.KIND_UP, (0.8, 1.2), 0.5)
    att, dfn, n = idx.strength("X", d1)
    assert att == pytest.approx(0.8 * before_att) and dfn == pytest.approx(1.2 * before_def) and n == 1
    assert idx.states["X"][-1][2] == pytest.approx(0.5)  # il passato pesa la meta'
    assert idx.strength("X", d0)[0] == 1.0  # prima della prima partita resta neutra
    idx.enter("X", d2, v53.KIND_SAME)
    assert idx.states["X"][-1][4] == pytest.approx(1.0 + (0.8 * before_att - 1.0) / 2.0)
    idx.enter("Y", d1, v53.KIND_NEW, (0.85, 1.1))
    assert idx.strength("Y", d1)[:2] == pytest.approx((0.85, 1.1))
    idx.enter("Z", d1, v53.KIND_SAME)  # nessun cambio: nessuno stato in piu'
    assert "Z" not in idx.states


def test_build_step_index_applies_step_at_first_match_of_season():
    ms = sorted(two_tiers(), key=lambda m: m.day)
    base = _build_index(ms, "shots")
    params = DynParams(12.0, 5.0, False)
    plain = build_dynamic(ms, base, "shots", params)
    entries = v53.classify_entries(ms)
    steps = {v53.KIND_UP: (0.8, 1.2), v53.KIND_DOWN: (1.2, 0.8), v53.KIND_NEW: (0.85, 1.1)}
    idx = v53.build_step_index(ms, base, "shots", params, entries, steps, 1.0)
    first = date(2025, 8, 1)
    p_att, p_def, _ = plain.strength("P", first)
    assert idx.strength("P", first)[:2] == pytest.approx((0.8 * p_att, 1.2 * p_def))
    assert idx.strength("N", date(2025, 8, 2))[:2] == pytest.approx((0.85, 1.1))  # prima partita di N il 2 agosto
    last = ms[-1].day + timedelta(days=1)
    assert idx.strength("T", last)[:2] == pytest.approx(plain.strength("T", last)[:2])  # chi non cambia serie resta uguale
    assert idx.strength("P", last)[0] < plain.strength("P", last)[0]  # il passato in I2 pesa meno


def test_estimate_steps(monkeypatch):
    ms = sorted(two_tiers(), key=lambda m: m.day)
    base = _build_index(ms, "shots")
    plain = build_dynamic(ms, base, "shots", DynParams(12.0, 5.0, False))
    entries = v53.classify_entries(ms)
    assert v53.estimate_steps(ms, base, plain, "shots", entries, (2025,)) == {}  # servono 100 partite-squadra
    monkeypatch.setattr(v53, "STEP_MIN_N", 5)
    steps = v53.estimate_steps(ms, base, plain, "shots", entries, (2025,))
    assert set(steps) == set(v53.KINDS)
    att0 = plain.strength("P", date(2025, 8, 1))[0]
    assert steps[v53.KIND_UP][0] == pytest.approx(0.9 / att0, abs=1e-3)  # in I1 produce 0,9 della media
    assert steps[v53.KIND_UP][0] < 1.0 < steps[v53.KIND_DOWN][0]
    assert steps[v53.KIND_NEW][0] == pytest.approx(1.0, abs=1e-3)
    assert v53.estimate_steps(ms, base, plain, "shots", entries, (2024,)) == {}  # stagione senza entrate


def referee_matches() -> list[HistMatch]:
    """28 partite: l'arbitro Bonacina (due grafie) da' 6 cartellini, Verdi 2; media del campionato 4."""
    out = []
    for i in range(28):
        strict = i % 2 == 0
        name = ("Kevin Bonacina, Italy" if i % 4 == 0 else "K. Bonacina") if strict else "L. Verdi"
        cards = (3.0, 3.0) if strict else (1.0, 1.0)
        home, away = (("A", "B"), ("C", "D"), ("B", "A"), ("D", "C"))[i % 4]
        out.append(HistMatch("I1", 2025, date(2025, 8, 1) + timedelta(days=i), home, away, name,
                             {"cards": cards, "fouls": (12.0, 12.0), "shots": (12.0, 12.0), "sot": (4.0, 4.0), "corners": (5.0, 5.0)}, None))
    return out


def test_referee_table_and_cards_factor():
    ms = referee_matches()
    hist = history(ms)
    model = v53.V53Model(hist)
    day = ms[-1].day + timedelta(days=1)
    factor = (14 * 1.5 + 10.0) / (14 + 10.0)
    assert model.refs.prior_matches("I1", "K Bonacina", day) == 14
    assert model.refs.factor("I1", "K Bonacina", day, 10.0) == pytest.approx(factor)
    assert model.refs.factor("E0", "K. Bonacina", day, 10.0) == 1.0  # stesso nome, altro paese
    assert model.refs.factor("I1", "Nuovo Arbitro", day, 10.0) == 1.0
    args = dict(division="I1", day=day, home="A", away="C", referee="K. Bonacina", referee_live="K. Bonacina")
    live = model.expect(v53.Config(), "cards", **args)
    full = model.expect(v53.Config(ref_delta=1.0, ref_shrink=10.0), "cards", **args)
    assert full[0] / live[0] == pytest.approx(factor / factor**0.5)
    unknown = model.expect(v53.Config(), "cards", **{**args, "referee_live": None})
    assert live[0] / unknown[0] == pytest.approx(factor**0.5)


def test_cross_stat_blend():
    levels = {"A": 1.5, "B": 0.5, "C": 1.0, "D": 1.0}
    flat = {"A": 1.0, "B": 1.0, "C": 1.0, "D": 1.0}
    ms = league("I1", 2025, levels, sot_levels=flat)  # A tira molto ma in porta come gli altri
    model = v53.V53Model(history(ms))
    day = ms[-1].day + timedelta(days=1)
    args = dict(division="I1", day=day, home="A", away="C")
    plain = model.expect(v53.Config(), "sot", **args)
    blend = model.expect(v53.Config(theta=0.5), "sot", **args)
    assert blend[0] > plain[0]
    own, other = model.dyn("sot", v53.STEP_NONE), model.dyn("shots", v53.STEP_NONE)
    att = (own.strength("A", day)[0] * other.strength("A", day)[0]) ** 0.5
    dfn = (own.strength("C", day)[1] * other.strength("C", day)[1]) ** 0.5
    mh = model.hist.indexes["sot"].league_means("I1", 2025, day)[0]
    assert blend[0] == pytest.approx(mh * att * dfn)
    assert model.expect(v53.Config(theta=0.5), "shots", **args) == pytest.approx(model.expect(v53.Config(), "shots", **args))
    model.prune(set())
    assert model._dyn == {}


def test_fill_referees_only_where_missing():
    ms = league("I1", 2025, {"A": 1.0, "B": 1.0}, n=2)
    ms[0].referee = "Già C'è"
    key = (ms[1].division, ms[1].day, ms[1].home, ms[1].away)
    other = (ms[0].division, ms[0].day, ms[0].home, ms[0].away)
    assert fill_referees(ms, {key: "K. Bonacina", other: "Altro"}) == 1
    assert ms[0].referee == "Già C'è" and ms[1].referee == "K. Bonacina"


def test_choose_and_verdict():
    assert exam.choose(0.65, [("a", 0.66), ("b", 0.64), ("c", 0.64), ("d", None)]) == ("b", 0.64)
    assert exam.choose(0.65, [("a", 0.65)]) == (None, 0.65)  # a parita' resta il piu' semplice
    good = {"n": 500, "mean": 0.002, "lo90": 0.0004, "hi90": 0.0036}
    assert all(exam.verdict(True, good, {"n": 200, "mean": 0.0}, True).values())
    assert not exam.verdict(True, good, {"n": 200, "mean": -0.001}, True)["2_conferma_2026_27_non_negativa"]
    assert not exam.verdict(True, {"n": 500, "mean": 0.002, "lo90": -0.0001}, {"n": 200, "mean": 0.001}, True)["1_esame_2025_26_sopra_zero_al_90"]
    assert not any(exam.verdict(False, good, {"n": 200, "mean": 0.001}, True).values())
    assert not exam.verdict(True, {"n": 1}, {"n": 0}, True)["1_esame_2025_26_sopra_zero_al_90"]


def synthetic_seasons() -> list[HistMatch]:
    """Due serie, cinque stagioni, una promossa e una retrocessa a stagione, conteggi con rumore."""
    rng = random.Random(7)
    top, low = ["A", "B", "C", "D", "E", "F"], ["G", "H", "I", "J", "K", "L"]
    level = {t: 1.0 + 0.08 * (i - 2.5) for i, t in enumerate(top)} | {t: 1.0 + 0.08 * (i - 2.5) for i, t in enumerate(low)}
    refs = ("M. Rossi", "L. Verdi", "G. Bianchi")
    out: list[HistMatch] = []
    for season in range(2022, 2027):
        for division, teams in (("I1", top), ("I2", low)):
            pairs = [(a, b) for a in teams for b in teams if a != b]
            for i in range(90):
                h, a = pairs[i % len(pairs)]
                strict = 1.4 if refs[i % 3] == "M. Rossi" else 0.8
                values = {}
                for stat, base in BASE.items():
                    k = strict if stat == "cards" else 1.0
                    values[stat] = tuple(max(0.0, float(round(base * level[t] * k + rng.gauss(0.0, base**0.5)))) for t in (h, a))
                out.append(HistMatch(division, season, date(season, 8, 1) + timedelta(days=i), h, a, refs[i % 3], values, None))
        down, up = top.pop(), low.pop(0)
        top.insert(0, up)
        low.append(down)
    out.sort(key=lambda m: m.day)
    return out


def test_exam_runs_end_to_end_on_synthetic_history(monkeypatch):
    monkeypatch.setattr(v53, "STEP_MIN_N", 5)
    ms = synthetic_seasons()
    hist = history(ms)
    live_ref = {id(m): None for m in ms}  # dal vivo, fuori dall'Inghilterra, l'arbitro non c'e'
    model = v53.V53Model(hist, live_cards_index=_build_index([], "cards"), step_seasons=exam.STEP_SEASONS)
    evaluated = f2.eligible(ms, exam.DEV + (exam.EXAM, exam.CONFIRM))
    seen = {id(m) for m in evaluated}
    early = [m for m in ms if m.season in (exam.EXAM, exam.CONFIRM) and id(m) not in seen]
    assert evaluated and early
    results = {}
    for stat in exam.STATS:
        res = results[stat] = exam.examine_stat(model, stat, evaluated, early, live_ref)
        json.dumps(res)  # la risposta deve essere serializzabile
        assert res["matches"] > 0 and set(res["checks"]) == set(exam.verdict(False, {}, {}, False))
        assert [s["component"][0] for s in res["stages"]] == (["A", "B", "C"] if stat == "cards" else ["B"] if stat == "shots" else ["B", "C"])
        assert res["passed"] == all(res["checks"].values())
    assert results["cards"]["chosen"]["ref_delta"] is not None  # l'arbitro severo si vede: la componente A entra


# --- V5.3 dal vivo (docs/v5/esami/V53_RISULTATO.md) --------------------------------------------------------------------
def live_pair() -> tuple[History, v53.V53Model]:
    """Lo storico di oggi e, a parte, il modello V5.3 pronto per il vivo (come fa v53_live.attach)."""
    from app.services.cecchino_v5 import v53_live

    hist = history(two_tiers())
    hist.v53 = v53_live.build_v53(history(two_tiers()))
    return hist, hist.v53


def test_live_constants_come_from_the_exam():
    from app.services.cecchino_v5 import constants as c
    from app.services.cecchino_v5 import v53_live

    assert set(c.V53_LIVE) == set(c.V53_R) == set(c.V53_CALIBRATION) == {"sot", "corners", "cards"}
    assert "shots" not in v53_live.CONFIGS  # i tiri non hanno passato l'esame
    assert v53_live.CONFIGS["cards"] == v53.Config(step=v53.STEP_NONE, theta=0.25, ref_delta=0.75, ref_shrink=10.0)
    assert v53_live.CONFIGS["sot"] == v53.Config(step=v53.STEP_FULL, theta=0.5)
    assert v53_live.CONFIGS["corners"] == v53.Config(step=v53.STEP_HALF, theta=0.5)
    for stat, cfg in v53_live.CONFIGS.items():
        if cfg.step != v53.STEP_NONE:  # servono gli scalini della statistica e del suo appoggio
            assert set(c.V53_STEPS[stat]) == set(c.V53_STEPS[v53.AUX[stat]]) == set(v53.KINDS)
        for side in ("total", "home", "away"):
            bins = c.V53_CALIBRATION[stat][side]
            assert sorted(bins) == list(range(20))
            assert all(0 <= w <= n for n, w in bins.values())
    assert set(c.CONS_RESTART) == {"porta_squadra", "angoli", "cartellini"}
    assert c.VERSION != "v5_live_v3_20261205"


def test_frozen_model_keeps_only_what_live_needs():
    hist, model = live_pair()
    assert model.frozen and model.hist.matches == []
    assert hist.matches  # lo storico di oggi resta intero
    for key in (("sot", v53.STEP_FULL), ("shots", v53.STEP_FULL), ("corners", v53.STEP_HALF), ("shots", v53.STEP_HALF),
                ("cards", v53.STEP_NONE), ("fouls", v53.STEP_NONE)):
        assert model.dyn(*key) is not None
    with pytest.raises(KeyError):
        model.dyn("shots", v53.STEP_NONE)
    from app.services.cecchino_v5.constants import V53_STEPS

    assert model.steps("sot") == V53_STEPS["sot"] and model.steps("cards") == {}


def test_team_breakdown_switches_only_the_three_stats():
    from app.services.cecchino_v5 import playable, v53_live

    hist, model = live_pair()
    day = date(2025, 9, 27)
    kw = {"division": "I1", "day": day, "home": "P", "away": "T", "referee": None}

    shots_team = playable.team_breakdown(hist, "shots", **kw)
    shots_old = playable.breakdown(hist, "shots", **kw)
    assert shots_team.model == v53_live.MODEL_FASE2
    assert (shots_team.home, shots_team.away) == (shots_old.home, shots_old.away)

    for stat in ("sot", "corners", "cards"):
        b = playable.team_breakdown(hist, stat, **kw)
        p = model.parts(v53_live.CONFIGS[stat], stat, **kw)
        assert b.model == v53_live.MODEL_V53
        assert (b.home, b.away) == (p.home, p.away) == model.expect(v53_live.CONFIGS[stat], stat, **kw)
        assert (b.n_home, b.n_away) == (p.n_home, p.n_away)
        assert b.as_dict()["model"] == "v5.3"
        # i motori dei giocatori leggono `breakdown`: resta il modello di prima
        assert playable.breakdown(hist, stat, **kw).model == v53_live.MODEL_FASE2
    assert playable.team_breakdown(hist, "cards", **kw).referee_factor == pytest.approx(1.0)

    # con la neopromossa P in campo (scalino pieno e appoggio ai tiri) l'attesa non e' piu' quella del modello di prima
    assert playable.team_breakdown(hist, "sot", **kw).home != playable.breakdown(hist, "sot", **kw).home

    hist.v53 = None  # senza V5.3 agganciata: attesa e taratura della fase 2
    back = playable.team_breakdown(hist, "sot", **kw)
    assert back.model == v53_live.MODEL_FASE2 and back.home == playable.breakdown(hist, "sot", **kw).home


def test_line_table_uses_the_dispersion_and_bins_of_the_model():
    from app.services.cecchino_v5 import playable, v53_live
    from app.services.cecchino_v5.constants import PLAYABLE_CALIBRATION, PLAYABLE_SMOOTH, V53_CALIBRATION

    old = playable.line_table("sot", "total", 9.0, [8.5])
    new = playable.line_table("sot", "total", 9.0, [8.5], v53_live.MODEL_V53)
    assert old[(8.5, "over")] != new[(8.5, "over")]
    assert sum(new[(8.5, d)][0] for d in ("over", "under")) == pytest.approx(1.0)
    # i tiri non sono sulla V5.3: anche chiedendola restano dispersione e fasce della fase 2
    assert playable.line_table("shots", "total", 26.0, [25.5], v53_live.MODEL_V53) == playable.line_table("shots", "total", 26.0, [25.5])

    def band(table, b):
        n, w = table["cards"]["home"][b]
        return (w + PLAYABLE_SMOOTH * (0.05 * b + 0.025)) / (n + PLAYABLE_SMOOTH)

    # a gradini: il valore della fascia 70-75%, con le fasce del modello chiesto
    assert playable.calibrate_step("cards", "home", 0.72) == pytest.approx(band(PLAYABLE_CALIBRATION, 14))
    assert playable.calibrate_step("cards", "home", 0.72, v53_live.MODEL_V53) == pytest.approx(band(V53_CALIBRATION, 14))
    # dal vivo (08/12/2026, taratura continua): 0,72 sta a nove decimi della strada fra il centro della fascia 65-70% e
    # quello della fascia 70-75%, sempre con le fasce del modello chiesto
    for model, table in ((v53_live.MODEL_FASE2, PLAYABLE_CALIBRATION), (v53_live.MODEL_V53, V53_CALIBRATION)):
        assert playable.calibrate("cards", "home", 0.72, model) == pytest.approx(0.1 * band(table, 13) + 0.9 * band(table, 14))


def test_picks_carry_the_model_that_made_them():
    from types import SimpleNamespace

    from app.services.cecchino_v5 import playable, v53_live

    hist, _ = live_pair()
    f = SimpleNamespace(league_code="I1", match_date=date(2025, 9, 27), home_team_history="P", away_team_history="T", referee=None)
    lines = {x.stat: x.model for x in playable.probable_lines(hist, f, {})}
    assert lines  # almeno una linea probabile
    for stat, model in lines.items():
        assert model == (v53_live.MODEL_V53 if stat in v53_live.CONFIGS else v53_live.MODEL_FASE2)


def test_scheda_trial_restarts_only_for_the_switched_markets():
    from app.services.cecchino_v5 import scheda as s
    from app.services.cecchino_v5.constants import V53_FROM

    before, after = V53_FROM - timedelta(days=1), V53_FROM
    for key in ("STAT:sot:total:over:8.5", "STAT:corners:home:under:6.5", "STAT:cards:away:over:1.5"):
        assert not s.counts_for_trial(key, before)
        assert s.counts_for_trial(key, after)
    # tiri di squadra e tutti i giocatori (anche i tiri in porta del giocatore) non ripartono
    for key in ("STAT:shots:total:over:25.5", "PLAYER:sot:1:182", "PLAYER:fouls:1:182", "PLAYER:saves:3:9", "COMBO:giocabili"):
        assert s.counts_for_trial(key, before)
