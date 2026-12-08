"""Esame assenze dei titolari (app/services/cecchino_v5/assenze_exam.py, docs/v5/esami/ASSENZE_V1_PREREGISTRAZIONE.md)."""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from app.services.cecchino_v5 import assenze_exam as x

R = (36.4, 99.0)
POS = ["G", "D", "D", "D", "D", "M", "M", "M", "F", "F", "F", "D", "M", "F"]
SOT = {10: 3.0, 9: 1.0, 5: 1.0}  # il centravanti fa 3 dei 5 tiri in porta della squadra


def poisson(rng: random.Random, mean: float) -> int:
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def game(team: int, out: dict[int, int] | None = None) -> x.Game:
    """Quattordici giocatori: i primi undici titolari, tranne quelli in `out` (titolare fuori -> riserva dentro)."""
    out = out or {}
    starters = {i for i in range(11) if i not in out} | set(out.values())
    return {team * 100 + i: (i in starters, SOT.get(i, 0.0) if i in starters else 0.0, 90.0 if i in starters else 0.0, POS[i]) for i in range(14)}


def fx(fid: int, day: date) -> x.Fx:
    return x.Fx(fid, "I2", "2024/2025", day, 1, 2, "A", "B", None)


def test_indices_from_the_window() -> None:
    games = [game(1) for _ in range(6)]
    full = {100 + i for i in range(11)}
    assert x.regulars(games) == full
    assert x.attack_index(games, full) == 0.0 and x.defence_index(games, full) == 0.0
    # senza il centravanti: mancano 18 dei 30 tiri in porta della finestra
    assert x.attack_index(games, (full - {110}) | {113}) == 0.6
    # senza due dei quattro difensori: manca meta' dei minuti della difesa; il portiere non conta
    assert x.defence_index(games, (full - {101, 102}) | {111, 112}) == 0.5
    assert x.defence_index(games, (full - {100}) | {111}) == 0.0
    # finestra corta o pochi tiri in porta: indice non calcolabile
    assert x.attack_index(games[:5], full) is None and x.defence_index(games[:5], full) is None
    quiet = [{pid: (st, 0.0, mins, pos) for pid, (st, _, mins, pos) in g.items()} for g in games]
    assert x.attack_index(quiet, full) is None and x.defence_index(quiet, full) == 0.0


def test_regular_needs_sixty_percent_of_starts() -> None:
    # il 13 parte titolare 5 volte su 10 al posto del centravanti: nessuno dei due... il centravanti resta a 5, sotto il 60%
    games = [game(1, {10: 13}) if i < 5 else game(1) for i in range(10)]
    regs = x.regulars(games)
    assert 113 not in regs and 110 not in regs and 109 in regs
    games = [game(1, {10: 13}) if i < 4 else game(1) for i in range(10)]
    assert 110 in x.regulars(games)


def test_build_sides_uses_only_earlier_days() -> None:
    d0 = date(2024, 9, 1)
    fixtures = [fx(i + 1, d0 + timedelta(days=7 * i)) for i in range(5)]  # cinque giornate
    fixtures += [fx(6, d0 + timedelta(days=35)), fx(7, d0 + timedelta(days=35))]  # due partite lo stesso giorno
    fixtures += [fx(99, d0 + timedelta(days=20))]  # senza dati dei giocatori
    fixtures += [fx(8, d0 + timedelta(days=42))]
    games = {f.id: {1: game(1), 2: game(2)} for f in fixtures if f.id not in (8, 99)}
    games[8] = {1: game(1, {10: 13}), 2: game(2, {1: 11, 2: 12})}  # A senza centravanti, B senza due difensori
    sides, counts = x.build_sides(fixtures, games, lambda f: (4.0, 3.0))
    assert counts == {"partite": 9, "senza_dati_giocatori": 1, "indice_non_calcolabile": 7, "valutate": 1}
    home, away = sides
    assert home.fixture_id == 8 and home.home and not away.home
    assert (home.mu, away.mu) == (4.0, 3.0)
    assert home.m == 0.6 and home.d == 0.5  # assenze proprie in attacco, assenze dell'avversaria in difesa
    assert away.m == 0.0 and away.d == 0.0
    assert home.x == 2.0 and away.x == 5.0  # tiri in porta reali dalla somma dei giocatori
    # senza attesa del modello la partita non si valuta
    _, counts = x.build_sides(fixtures, games, lambda f: None)
    assert counts["senza_attesa_del_modello"] == 1 and "valutate" not in counts
    # una formazione senza undici titolari non si valuta
    games[8][1][113] = (False, 0.0, 0.0, "F")
    _, counts = x.build_sides(fixtures, games, lambda f: (4.0, 3.0))
    assert counts["formazione_incompleta"] == 1


def test_factor_is_limited_and_centred() -> None:
    assert x.factor(0.2, 0.3, 0.2, 0.3, 0.6, 0.6) == 1.0
    assert math.isclose(x.factor(0.5, 0.3, 0.2, 0.3, 0.6, 0.0), math.exp(-0.18))
    assert math.isclose(x.factor(0.2, 0.8, 0.2, 0.3, 0.0, 0.3), math.exp(0.15))
    assert x.factor(1.0, 0.0, 0.0, 1.0, 0.6, 0.6) == x.F_MIN and x.factor(0.0, 1.0, 1.0, 0.0, 0.6, 0.6) == x.F_MAX
    s = x.Side(1, x.EXAM, True, 4.0, 3.0, 0.5, 0.3)
    assert x.corrected(s, 0.2, 0.3, 0.0, 0.0) == 4.0 and x.corrected(s, 0.2, 0.3, 0.6, 0.0) < 4.0
    assert x.is_heavy(s) and x.is_heavy(x.Side(1, x.EXAM, True, 4.0, 3.0, 0.0, 0.5)) and not x.is_heavy(x.Side(1, x.EXAM, True, 4.0, 3.0, 0.29, 0.49))


def synthetic(seed: int, gamma: float, delta: float) -> list[x.Side]:
    rng = random.Random(seed)
    out = []
    fid = 0
    for season, n in ((x.DEV[0], 2000), (x.DEV[1], 2000), (x.DEV[2], 2000), (x.EXAM, 4000), (x.CONFIRM, 1500)):
        for _ in range(n):
            fid += 1
            for home in (True, False):
                mu = rng.uniform(3.0, 5.5)
                m = rng.choice((0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.5, 0.7))
                d = rng.choice((0.0, 0.0, 0.2, 0.25, 0.3, 0.5, 0.75))
                true = mu * math.exp(-gamma * (m - 0.25) + delta * (d - 0.28))
                out.append(x.Side(fid, season, home, mu, float(poisson(rng, true)), m, d))
    return out


def test_examine_finds_a_planted_effect() -> None:
    res = x.examine(synthetic(7, 0.6, 0.45), R)
    assert res["chosen"]["gamma"] >= 0.3 and res["chosen"]["delta"] >= 0.15
    assert res["passed"] and res["verdict"] == "passa_per_tutte_le_partite"
    assert res["live_parts"] == {"attacco": True, "difesa": True}
    assert res["exam"]["all"]["lo95"] > 0 and res["exam"]["heavy"]["n"] >= x.HEAVY_MIN
    for part, sign in (("heavy_attack", -1), ("heavy_defence", 1)):  # attacco decimato: meno del previsto; difesa avversaria: di piu'
        c = res["info"][part]
        assert c["bias_model"] * sign > 0 and abs(c["bias_corrected"]) < abs(c["bias_model"])
    assert res["heavy_checks"]["scarto_piu_vicino_a_zero"]
    # dove le assenze sono pesanti la squadra fa meno del previsto dal modello; con la difesa avversaria decimata di piu'
    by_m, by_d = res["info"]["by_m"]["exam"], res["info"]["by_d"]["exam"]
    assert by_m[-1]["rapporto"] < by_m[0]["rapporto"] and by_d[-1]["rapporto"] > by_d[0]["rapporto"]
    assert sum(b["n"] for b in by_m) == res["exam_sides"] == 8000
    assert res["info"]["total_exam"]["n"] == 4000 and res["info"]["band_changes_exam"]["all"]["changed"] > 0
    assert len(res["dev_grid"]) == 25 and set(res["info"]["chosen_by_dev_season"]) == set(x.DEV)


def test_examine_does_not_pass_without_effect() -> None:
    res = x.examine(synthetic(11, 0.0, 0.0), R)
    assert not res["passed"] and res["verdict"] == "non_passa"
    assert res["live_parts"] == {"attacco": False, "difesa": False}
    few = x.examine(synthetic(11, 0.0, 0.0)[:500], R)
    assert not few["passed"] and "reason" in few


def test_judge_two_ways() -> None:
    good = {"n": 900, "mean": 0.002, "lo95": 0.0005, "hi95": 0.003, "bias_model": -0.4, "bias_corrected": -0.1}
    flat = {"n": 9000, "mean": 0.0001, "lo95": -0.0002, "hi95": 0.0004, "bias_model": 0.0, "bias_corrected": 0.0}
    worse = {**good, "bias_corrected": -0.5}
    assert x.judge(0.3, 0.0, good, good, good, good, good, good)["verdict"] == "passa_per_tutte_le_partite"
    only_heavy = x.judge(0.3, 0.15, flat, flat, good, good, good, good)
    assert only_heavy["verdict"] == "passa_solo_per_le_assenze_pesanti" and only_heavy["live_parts"] == {"attacco": True, "difesa": True}
    assert x.judge(0.0, 0.0, good, good, good, good, good, good)["verdict"] == "non_passa"  # nessun peso scelto
    assert x.judge(0.3, 0.0, flat, flat, {**good, "n": 499}, good, good, good)["heavy_status"] == "non_giudicabile"
    assert x.judge(0.3, 0.0, flat, flat, good, {**good, "mean": -0.001}, good, good)["verdict"] == "non_passa"  # conferma negativa
    # lo scarto si guarda solo nelle parti con peso: la difesa senza peso non conta, l'attacco si'
    assert x.judge(0.3, 0.0, flat, flat, good, good, good, worse)["verdict"] == "passa_solo_per_le_assenze_pesanti"
    assert x.judge(0.3, 0.0, flat, flat, good, good, worse, good)["verdict"] == "non_passa"
    assert x.judge(0.3, 0.15, flat, flat, good, good, good, worse)["verdict"] == "non_passa"
    assert x.judge(0.3, 0.0, good, {**good, "mean": None}, flat, flat, good, good)["verdict"] == "non_passa"  # conferma senza partite


def test_exam_does_not_start_by_itself() -> None:
    assert x.exam_state()["status"] == "idle"
