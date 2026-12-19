"""Canoni di esposizione dell'analista AI della V5 (08/12/2026, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md).

Di sabato le partite sono 80: l'analista non puo' leggerle tutte. Il Cecchino sceglie a monte, dai suoi dati, le partite
dove il modello e' piu' fragile, e solo quelle vengono esposte all'MCP. Una partita si espone se ha almeno un consiglio
mostrato della scheda (o un colpo scelto) e almeno uno di questi canoni:

- assenze:    gli assenti in formazione pesano almeno il 20% dei tiri recenti della squadra, oppure due titolari
              abituali sono fuori;
- calendario: una delle due squadre ha un'altra partita nei tre giorni prima o dopo (turnover, stanchezza);
- colpo:      la partita ha un colpo scelto (colpi.py);
- dati:       un consiglio mostrato ha il bollino dati scarsi, oppure lo storico di una squadra e' fermo;
- forma:      la linea di un consiglio mostrato di squadra sarebbe uscita al massimo 4 volte su 10 nelle ultime partite
              vere, mentre il modello la stima sopra il 65%;
- rotazione:  il giocatore di un consiglio mostrato e' partito titolare al massimo 2 volte nelle ultime 5 della squadra;
- arbitro:    (dal 19/12/2026) la partita ha un consiglio mostrato sui cartellini e il fattore arbitro della V5 sui
              cartellini e' oltre +-8% (docs/v5/LETTURA_PARTITA_PIANO.md, fase 3).

Sopra il tetto giornaliero passano le partite con piu' canoni. Tutto si calcola da dati di prima della partita.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import COLPO_PREFIX, CONS_PREFIX, STATUS_COLPO, STATUS_CONS_SHOWN

E_ABSENCES, E_CALENDAR, E_DATA, E_FORM, E_ROTATION = "assenze", "calendario", "dati", "forma", "rotazione"
E_COLPO = "colpo"  # dal 08/12/2026: la partita ha un colpo scelto (docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md)
E_REFEREE = "arbitro"  # dal 19/12/2026: consiglio sui cartellini con un arbitro fuori media
EXPOSURE_KEYS = (E_ABSENCES, E_CALENDAR, E_DATA, E_FORM, E_ROTATION, E_COLPO, E_REFEREE)
REFEREE_MARKET = f"{CONS_PREFIX}cartellini"
REFEREE_STRONG = 0.08  # fattore arbitro della V5 sui cartellini oltre +-8%

ABSENT_SHARE = 0.20  # quota dei tiri recenti della squadra fatta dagli assenti
ABSENT_MIN_SHOTS = 30  # tiri di squadra sotto cui la quota non si calcola
ABSENT_REGULARS = 2  # titolari abituali assenti
REGULAR_STARTS = 3  # titolare abituale = titolare in almeno 3 delle ultime 5
TEAM_GAMES = 10  # partite recenti della squadra per i tiri
RECENT = 5  # partite recenti per titolari, forma e rotazione
LOOKBACK_DAYS = 90
CALENDAR_DAYS = 3
STALE_DAYS = 21
DATA_FLAGS = ("storico corto", "arbitro non noto")
FORM_MAX_HIT = 0.40
FORM_MIN_VALUES = 5
ROTATION_MAX_STARTS = 2
ROTATION_MIN_GAMES = 3
DAILY_CAP = 15

Game = dict[int, tuple[bool, int | None]]  # giocatore -> (titolare, tiri)


@dataclass
class Context:
    """Dati del giorno letti una volta sola per tutte le partite."""

    games: dict[int, list[Game]] = field(default_factory=dict)  # squadra (id API) -> partite recenti, dalla piu' recente
    others: dict[int, list[tuple[int, str]]] = field(default_factory=dict)  # partita -> [(giorni di distanza, testo)]
    missing: dict[int, dict[str, list[dict[str, Any]]]] = field(default_factory=dict)  # partita -> lato -> assenti
    recent: dict[str, list[tuple[bool, dict[str, tuple[float, float]]]]] = field(default_factory=dict)  # squadra storico -> (in casa, valori)
    last_day: dict[str, date] = field(default_factory=dict)  # squadra storico -> ultima partita
    referee: dict[int, float] = field(default_factory=dict)  # partita -> fattore arbitro della V5 sui cartellini


def _names(items: list[str], limit: int = 3) -> str:
    return ", ".join(items[:limit]) + (f" e altri {len(items) - limit}" if len(items) > limit else "")


def _times(n: int) -> str:
    return f"{n} volta" if n == 1 else f"{n} volte"


def absence_reason(side: str, missing: list[dict[str, Any]], games: list[Game]) -> str | None:
    """Assenti che pesano sui tiri recenti della squadra o titolari abituali fuori."""
    ids = {int(m["id"]): str(m.get("name") or m["id"]) for m in missing or [] if m.get("id") is not None}
    if not ids or not games:
        return None
    total = sum(shots or 0 for g in games[:TEAM_GAMES] for _, shots in g.values())
    by_absent = {pid: sum((g.get(pid) or (False, 0))[1] or 0 for g in games[:TEAM_GAMES]) for pid in ids}
    share = sum(by_absent.values()) / total if total >= ABSENT_MIN_SHOTS else 0.0
    regulars = [pid for pid in ids if sum(1 for g in games[:RECENT] if (g.get(pid) or (False, 0))[0]) >= REGULAR_STARTS]
    if share >= ABSENT_SHARE:
        heavy = sorted((pid for pid in ids if by_absent[pid] > 0), key=lambda pid: by_absent[pid], reverse=True)
        return f"{side}: gli assenti facevano il {share * 100:.0f}% dei tiri della squadra ({_names([ids[p] for p in heavy])})"
    if len(regulars) >= ABSENT_REGULARS:
        return f"{side}: {len(regulars)} titolari abituali assenti ({_names([ids[p] for p in regulars])})"
    return None


def pick_parts(market_key: str) -> tuple[str, str, str, float] | None:
    """STAT:<statistica>:<lato>:<over|under>:<linea> -> (statistica, lato, direzione, linea)."""
    parts = (market_key or "").split(":")
    if len(parts) != 5 or parts[0] != "STAT":
        return None
    try:
        return parts[1], parts[2], parts[3], float(parts[4])
    except ValueError:
        return None


def form_hit(market_key: str, home: list[tuple[bool, dict]], away: list[tuple[bool, dict]]) -> tuple[int, int] | None:
    """(volte in cui la linea sarebbe uscita, partite guardate) nelle ultime partite vere. Totale: le ultime di tutte e
    due le squadre; casa o ospite: quello che ha fatto la squadra nelle sue ultime."""
    parts = pick_parts(market_key)
    if parts is None:
        return None
    stat, side, direction, line = parts
    values: list[float] = []
    for team_side, rows in (("home", home), ("away", away)):
        if side not in ("total", team_side):
            continue
        for was_home, vals in rows[:RECENT]:
            v = vals.get(stat)
            if v is None:
                continue
            mine = v[0] if was_home else v[1]
            values.append(v[0] + v[1] if side == "total" else mine)
    if not values:
        return None
    hits = sum(1 for x in values if (x > line if direction == "over" else x < line))
    return hits, len(values)


def rotation_starts(player_id: int, games: list[Game]) -> tuple[int, int] | None:
    """(volte titolare, partite guardate) nelle ultime della squadra; None se il giocatore non compare mai."""
    window = games[:RECENT]
    if len(window) < ROTATION_MIN_GAMES or not any(player_id in g for g in games):
        return None
    return sum(1 for g in window if (g.get(player_id) or (False, 0))[0]), len(window)


def fixture_reasons(f: Any, plays: list[Any], ctx: Context) -> list[dict[str, str]]:
    """Canoni che la partita soddisfa: [{key, text}]. Vuoto = non si espone. Senza consigli mostrati e' sempre vuoto."""
    colpi = [p for p in plays if p.specialist.startswith(COLPO_PREFIX) and p.status == STATUS_COLPO]
    shown = [p for p in plays if p.specialist.startswith(CONS_PREFIX) and p.status == STATUS_CONS_SHOWN] + colpi
    if not shown:
        return []
    out: list[dict[str, str]] = []
    for p in colpi:
        season = (p.legs_json or {}).get("p_season")
        versus = f", medie {season * 100:.0f}%" if season is not None else ""
        out.append({"key": E_COLPO, "text": f"singola: {p.label} (modello {p.probability * 100:.0f}%{versus})"})
    sides = (("casa", "home", f.home_team_api_id, f.home_team_history), ("ospite", "away", f.away_team_api_id, f.away_team_history))
    for label, side, team_id, _ in sides:
        text = absence_reason(label, (ctx.missing.get(int(f.id)) or {}).get(side) or [], ctx.games.get(int(team_id)) or [])
        if text:
            out.append({"key": E_ABSENCES, "text": text})
    for _, text in sorted(ctx.others.get(int(f.id)) or []):
        out.append({"key": E_CALENDAR, "text": text})
    flags = sorted({q for p in shown for q in ((p.legs_json or {}).get("quality") or []) if q in DATA_FLAGS})
    if flags:
        out.append({"key": E_DATA, "text": f"consiglio mostrato con dati scarsi ({', '.join(flags)})"})
    for label, _, _, hist_name in sides:
        last = ctx.last_day.get(hist_name or "")
        if hist_name and last is not None and (f.match_date - last).days > STALE_DAYS:
            out.append({"key": E_DATA, "text": f"{label}: ultima partita nello storico {(f.match_date - last).days} giorni fa"})
    home_recent, away_recent = ctx.recent.get(f.home_team_history or "") or [], ctx.recent.get(f.away_team_history or "") or []
    for p in shown:
        legs = p.legs_json if isinstance(p.legs_json, dict) else {}
        name = legs.get("pick_label") or p.label
        hit = form_hit(p.market_key, home_recent, away_recent)
        if hit is not None and hit[1] >= FORM_MIN_VALUES and hit[0] / hit[1] <= FORM_MAX_HIT:
            out.append({"key": E_FORM, "text": f"{name}: uscita {_times(hit[0])} su {hit[1]} nelle ultime partite, stima {p.probability * 100:.0f}%"})
        if legs.get("player_api_id") is not None:
            pid = int(legs["player_api_id"])
            for _, _, team_id, _ in sides:
                starts = rotation_starts(pid, ctx.games.get(int(team_id)) or [])
                if starts is not None and starts[0] <= ROTATION_MAX_STARTS:
                    out.append({"key": E_ROTATION, "text": f"{name}: titolare {_times(starts[0])} nelle ultime {starts[1]} della squadra"})
    factor = ctx.referee.get(int(f.id))
    if factor is not None and abs(factor - 1.0) >= REFEREE_STRONG - 1e-9:
        for p in shown:
            if p.specialist != REFEREE_MARKET:
                continue
            legs = p.legs_json if isinstance(p.legs_json, dict) else {}
            tone = "severo" if factor > 1 else "permissivo"
            sign = "+" if factor > 1 else "−"
            out.append({"key": E_REFEREE, "text": f"{legs.get('pick_label') or p.label}: arbitro {f.referee} {tone} "
                                                  f"(fattore della V5 {sign}{abs(factor - 1) * 100:.0f}%)"})
    return out


def choose(rows: list[dict[str, Any]], cap: int = DAILY_CAP) -> list[dict[str, Any]]:
    """Segna `exposed` sulle partite con almeno un canone, fino al tetto: prima quelle con piu' canoni diversi, a pari
    quelle che iniziano prima. Le righe restano nell'ordine ricevuto."""
    ranked = sorted(
        (r for r in rows if r.get("exposure")),
        key=lambda r: (-len({x["key"] for x in r["exposure"]}), r.get("kickoff") or "", r["fixture_id"]),
    )
    keep = {r["fixture_id"] for r in ranked[: max(0, cap)]}
    for r in rows:
        r["exposed"] = r["fixture_id"] in keep
        if not r["exposed"]:
            r["not_exposed"] = (
                "oltre il tetto del giorno" if r.get("exposure") else
                "nessun canone" if r.get("shown") else "nessun consiglio mostrato"
            )
    return rows


# --- letture -------------------------------------------------------------------------------------------------------------
def _team_games(db: Session, team_ids: list[int], before: date) -> dict[int, list[Game]]:
    from app.models.cecchino_v4 import CecchinoV4Fixture as Fx, CecchinoV4PlayerMinutes as PM

    if not team_ids:
        return {}
    rows = db.execute(
        select(PM.team_api_id, PM.fixture_id, PM.player_api_id, PM.started, PM.shots_total)
        .join(Fx, Fx.id == PM.fixture_id)
        .where(PM.team_api_id.in_(team_ids), Fx.match_date < before, Fx.match_date >= before - timedelta(days=LOOKBACK_DAYS))
        .order_by(Fx.match_date.desc(), PM.fixture_id.desc())
    ).all()
    out: dict[int, list[Game]] = {}
    seen: dict[int, list[int]] = {}
    for team_id, fixture_id, player_id, started, shots in rows:
        order = seen.setdefault(int(team_id), [])
        if fixture_id not in order:
            if len(order) >= TEAM_GAMES:
                continue
            order.append(fixture_id)
            out.setdefault(int(team_id), []).append({})
        out[int(team_id)][order.index(fixture_id)][int(player_id)] = (bool(started), shots)
    return out


def _gap_text(label: str, gap: int, what: str) -> str:
    days = "giorno" if abs(gap) == 1 else "giorni"
    if gap == 0:
        return f"{label}: un'altra partita lo stesso giorno ({what})"
    return f"{label}: {'ha giocato' if gap < 0 else 'gioca'} {abs(gap)} {days} {'prima' if gap < 0 else 'dopo'} ({what})"


def _other_matches(db: Session, fixtures: list[Any], day: date) -> dict[int, list[tuple[int, str]]]:
    """Altre partite delle squadre nei tre giorni prima e dopo: campionati V4 (per id squadra) e tutte le competizioni
    che Cecchino Today ha scansionato (per nome squadra: coppe ed Europa)."""
    from app.models.cecchino_today_fixture import CecchinoTodayFixture as T
    from app.models.cecchino_v4 import CecchinoV4Fixture as Fx

    if not fixtures:
        return {}
    lo, hi = day - timedelta(days=CALENDAR_DAYS), day + timedelta(days=CALENDAR_DAYS)
    team_ids = {int(t) for f in fixtures for t in (f.home_team_api_id, f.away_team_api_id)}
    names = {str(n) for f in fixtures for n in (f.home_team, f.away_team)}
    own_api = {int(f.api_fixture_id) for f in fixtures}
    found: dict[int, dict[int, tuple[int, str]]] = {}  # squadra -> partita API -> (distanza, competizione)
    by_name: dict[str, dict[int, tuple[int, str]]] = {}
    v4_api: set[int] = set()
    for api_id, match_date, home_id, away_id, competition in db.execute(
        select(Fx.api_fixture_id, Fx.match_date, Fx.home_team_api_id, Fx.away_team_api_id, Fx.competition).where(
            Fx.match_date >= lo, Fx.match_date <= hi, (Fx.home_team_api_id.in_(team_ids)) | (Fx.away_team_api_id.in_(team_ids))
        )
    ).all():
        v4_api.add(int(api_id))
        for team in (home_id, away_id):
            if int(team) in team_ids:
                found.setdefault(int(team), {})[int(api_id)] = ((match_date - day).days, str(competition))
    for api_id, kickoff, home, away, league in db.execute(
        select(T.provider_fixture_id, T.kickoff, T.home_team_name, T.away_team_name, T.league_name).where(
            T.scan_date >= lo, T.scan_date <= hi, (T.home_team_name.in_(names)) | (T.away_team_name.in_(names))
        )
    ).all():
        if api_id is None or kickoff is None or int(api_id) in v4_api or int(api_id) in own_api:
            continue
        when = (kickoff if kickoff.tzinfo else kickoff.replace(tzinfo=timezone.utc)).date()
        for name in (home, away):
            if name in names:
                by_name.setdefault(str(name), {})[int(api_id)] = ((when - day).days, str(league or "altra competizione"))
    out: dict[int, list[tuple[int, str]]] = {}
    for f in fixtures:
        rows: list[tuple[int, str]] = []
        for label, team_id, name in (("casa", f.home_team_api_id, f.home_team), ("ospite", f.away_team_api_id, f.away_team)):
            others = {**by_name.get(str(name), {}), **found.get(int(team_id), {})}
            others.pop(int(f.api_fixture_id), None)
            for gap, what in sorted(others.values()):
                if abs(gap) <= CALENDAR_DAYS:
                    rows.append((gap, _gap_text(label, gap, what)))
        if rows:
            out[int(f.id)] = rows
    return out


def _missing(db: Session, fixture_ids: list[int]) -> dict[int, dict[str, list[dict[str, Any]]]]:
    from app.models.cecchino_v4 import CecchinoV4ProbableLineup as PL

    if not fixture_ids:
        return {}
    out: dict[int, dict[str, list[dict[str, Any]]]] = {}
    for fixture_id, lineups in db.execute(
        select(PL.fixture_id, PL.lineups_json).where(PL.fixture_id.in_(fixture_ids)).order_by(PL.taken_at.desc())
    ).all():
        if int(fixture_id) in out or not isinstance(lineups, dict):
            continue
        out[int(fixture_id)] = {side: list((lineups.get(side) or {}).get("missing") or []) for side in ("home", "away")}
    return out


def history_recent(matches: list[Any], teams: set[str], before: date) -> tuple[dict[str, list[tuple[bool, dict]]], dict[str, date]]:
    """Ultime partite vere (in casa?, valori) e giorno dell'ultima partita di ogni squadra prima del giorno."""
    rows: dict[str, list[tuple[date, bool, dict]]] = {t: [] for t in teams}
    for m in matches:
        if m.day >= before:
            continue
        if m.home in rows:
            rows[m.home].append((m.day, True, m.values))
        if m.away in rows:
            rows[m.away].append((m.day, False, m.values))
    recent, last = {}, {}
    for team, items in rows.items():
        items.sort(key=lambda x: x[0], reverse=True)
        recent[team] = [(was_home, vals) for _, was_home, vals in items[:RECENT]]
        if items:
            last[team] = items[0][0]
    return recent, last


def load_context(db: Session, hist: Any, fixtures: list[Any], day: date) -> Context:
    ctx = Context()
    if not fixtures:
        return ctx
    ctx.games = _team_games(db, sorted({int(t) for f in fixtures for t in (f.home_team_api_id, f.away_team_api_id)}), day)
    ctx.others = _other_matches(db, fixtures, day)
    ctx.missing = _missing(db, [int(f.id) for f in fixtures])
    if hist is not None:
        teams = {t for f in fixtures for t in (f.home_team_history, f.away_team_history) if t}
        ctx.recent, ctx.last_day = history_recent(hist.matches, teams, day)
        ctx.referee = referee_factors(hist, fixtures)
    return ctx


def referee_factors(hist: Any, fixtures: list[Any]) -> dict[int, float]:
    """Fattore arbitro della V5 sui cartellini per partita (quello del modello dal vivo); partite senza arbitro o senza
    storico restano fuori. Un errore su una partita non ferma le altre."""
    import logging

    from app.services.cecchino_v5.playable import team_breakdown

    out: dict[int, float] = {}
    for f in fixtures:
        if not f.referee or not f.home_team_history or not f.away_team_history:
            continue
        try:
            b = team_breakdown(hist, "cards", division=f.league_code, day=f.match_date, home=f.home_team_history,
                               away=f.away_team_history, referee=f.referee)
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).warning("fattore arbitro non calcolato per %s", f.id, exc_info=True)
            continue
        if b is not None and b.referee_factor is not None:
            out[int(f.id)] = float(b.referee_factor)
    return out

