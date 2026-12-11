"""Giornata della V5 (08/12/2026): le partite dei 16 campionati di un giorno con le giocate gia' sigillate e mostrate.

Serve alla scheda «Cecchino V5»: Cecchino Today resta com'e' (tutte le partite, base del Diario); qui si vedono solo i
campionati su cui la V5 lavora, con i filtri per tipo di giocata. Sola lettura: nessun calcolo nuovo, nessuna chiamata
API. Una partita senza giocate e' normale e resta in elenco.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.cecchino_v4 import CecchinoV4Fixture
from app.models.cecchino_v5 import CecchinoV5Play
from app.services.cecchino_v4.constants import LEAGUES
from app.services.cecchino_v5.constants import CONS_EDGE, STATUS_COLPO, STATUS_CONS_SHOWN, STATUS_GAMBA

KIND_SINGOLA, KIND_MULTIPLA, KIND_SCHEDA = "singola", "multipla", "scheda"
KIND_BY_STATUS = {STATUS_COLPO: KIND_SINGOLA, STATUS_GAMBA: KIND_MULTIPLA, STATUS_CONS_SHOWN: KIND_SCHEDA}
KIND_ORDER = {KIND_SINGOLA: 0, KIND_MULTIPLA: 1, KIND_SCHEDA: 2}
DAYS_AROUND = 7
# Livello di rischio della giocata, dalla probabilita' del modello (08/12/2026, richiesta dell'utente). Dice quanto il
# modello ci crede, non quanto ha avuto ragione: nessun mercato ha ancora finito la sua prova.
LEVEL_PRUDENTE, LEVEL_MEDIA, LEVEL_RISCHIOSA = "prudente", "media", "rischiosa"
LEVEL_MIN_PRUDENTE, LEVEL_MIN_MEDIA = 0.70, 0.62
STATS = ("sot", "shots", "corners", "cards", "fouls", "saves")  # per l'icona del mercato
TEAM_LOGO_URL = "https://media.api-sports.io/football/teams/{id}.png"  # gli stessi stemmi di Cecchino Today
LEAGUE_LOGO_URL = "https://media.api-sports.io/football/leagues/{id}.png"


def level_of(probability: float | None) -> str | None:
    if probability is None:
        return None
    if probability >= LEVEL_MIN_PRUDENTE:
        return LEVEL_PRUDENTE
    return LEVEL_MEDIA if probability >= LEVEL_MIN_MEDIA else LEVEL_RISCHIOSA


def stat_of(market_key: str | None) -> str | None:
    """STAT:<statistica>:... e PLAYER:<statistica>:... -> statistica, per l'icona; None se non e' fra quelle note."""
    parts = (market_key or "").split(":")
    return parts[1] if len(parts) >= 2 and parts[0] in ("STAT", "PLAYER") and parts[1] in STATS else None


def _logo(template: str, api_id: Any) -> str | None:
    return template.format(id=int(api_id)) if api_id else None


def play_row(p: Any, found: dict[str, Any] | None, analyst: dict[str, Any] | None) -> dict[str, Any]:
    """Una giocata mostrata. `quota`: quella del book quando c'era al sigillo; `min_quota`: sotto non conviene;
    `best_quota`: quella che l'utente ha in mano (trovata, poi del book, poi la minima), per ordinare."""
    from app.services.cecchino_v5.analyst import market_text
    from app.services.cecchino_v5.quota_check import safe_safer_line
    from app.services.cecchino_v5.scheda import BOOK_NAMES

    legs = p.legs_json if isinstance(p.legs_json, dict) else {}
    kind = KIND_BY_STATUS[p.status]
    book = BOOK_NAMES.get(p.bookmaker_id) if kind == KIND_SCHEDA else None
    quota = p.quota if book else None
    min_quota = legs.get("min_quota")
    if min_quota is None:
        min_quota = round(CONS_EDGE / p.probability, 2) if kind == KIND_SCHEDA and p.probability else p.quota
    return {
        "play_id": int(p.id), "kind": kind, "market": market_text(p.specialist), "label": p.label or legs.get("pick_label"),
        "market_key": p.market_key, "stat": stat_of(p.market_key), "scope": "player" if (p.market_key or "").startswith("PLAYER:") else "team",
        "probability": p.probability, "level": level_of(p.probability), "p_season": legs.get("p_season"),
        "quota": quota, "bookmaker": book, "min_quota": min_quota, "found": found, "analyst": analyst, "result": p.result,
        "best_quota": (found or {}).get("quota") or quota or min_quota,
        # linea piu' sicura per la spia «quota molto alta» (quota_check.py, 11/12/2026)
        "safer": safe_safer_line(p),
    }


def fixture_row(f: Any, plays: list[dict[str, Any]]) -> dict[str, Any]:
    plays = sorted(plays, key=lambda r: (KIND_ORDER[r["kind"]], -(r["probability"] or 0.0), r["play_id"]))
    counts = {kind: sum(1 for r in plays if r["kind"] == kind) for kind in KIND_ORDER}
    quotas = [r["best_quota"] for r in plays if r["best_quota"] is not None]
    probs = [r["probability"] for r in plays if r["probability"] is not None]
    return {
        "fixture_id": int(f.id), "league_code": f.league_code, "competition": f.competition,
        "home_team": f.home_team, "away_team": f.away_team,
        "home_logo": _logo(TEAM_LOGO_URL, f.home_team_api_id), "away_logo": _logo(TEAM_LOGO_URL, f.away_team_api_id),
        "league_logo": _logo(LEAGUE_LOGO_URL, f.api_league_id),
        "kickoff_at": f.kickoff_at.isoformat() if f.kickoff_at else None,
        "status": f.status, "score": [f.ft_home, f.ft_away] if f.ft_home is not None and f.ft_away is not None else None,
        "plays": plays, "top": plays[0] if plays else None, "counts": counts,
        "max_quota": max(quotas) if quotas else None, "max_probability": max(probs) if probs else None,
    }


def day_board(db: Session, day: date) -> dict[str, Any]:
    from app.services.cecchino_v5.bet365_markets import safe_reports, where_of_play
    from app.services.cecchino_v5.scheda import analyst_verdicts, found_quotes

    fixtures = list(db.execute(
        select(CecchinoV4Fixture).where(CecchinoV4Fixture.match_date == day).order_by(CecchinoV4Fixture.kickoff_at, CecchinoV4Fixture.id)
    ).scalars())
    ids = [int(f.id) for f in fixtures]
    league_of = {int(f.id): f.league_code for f in fixtures}
    plays = list(db.execute(
        select(CecchinoV5Play).where(CecchinoV5Play.fixture_id.in_(ids), CecchinoV5Play.status.in_(tuple(KIND_BY_STATUS)))
        .order_by(CecchinoV5Play.id)
    ).scalars()) if ids else []
    play_ids = [int(p.id) for p in plays]
    found, analyst = found_quotes(db, play_ids), analyst_verdicts(db, play_ids)
    reports = safe_reports(db, play_ids)
    by_fixture: dict[int, list[dict[str, Any]]] = {}
    for p in plays:
        row = play_row(p, found.get(int(p.id)), analyst.get(int(p.id)))
        row["bet365_report"] = reports.get(int(p.id))
        row["bet365_where"] = where_of_play(p, league_of.get(int(p.fixture_id)))
        by_fixture.setdefault(int(p.fixture_id), []).append(row)
    rows = [fixture_row(f, by_fixture.get(int(f.id), [])) for f in fixtures]

    def kind_summary(kind: str) -> dict[str, int]:
        return {"fixtures": sum(1 for r in rows if r["counts"][kind]), "plays": sum(r["counts"][kind] for r in rows)}

    leagues: dict[str, dict[str, Any]] = {}
    for r in rows:
        lg = leagues.setdefault(r["league_code"], {"code": r["league_code"], "name": r["competition"], "fixtures": 0})
        lg["fixtures"] += 1
    around = dict(db.execute(
        select(CecchinoV4Fixture.match_date, func.count())
        .where(CecchinoV4Fixture.match_date >= day - timedelta(days=DAYS_AROUND), CecchinoV4Fixture.match_date <= day + timedelta(days=DAYS_AROUND))
        .group_by(CecchinoV4Fixture.match_date)
    ).all())
    return {
        "day": day.isoformat(),
        "leagues_total": len(LEAGUES),
        "summary": {
            "fixtures": len(rows), "with_play": sum(1 for r in rows if r["plays"]),
            KIND_SINGOLA: kind_summary(KIND_SINGOLA), KIND_MULTIPLA: kind_summary(KIND_MULTIPLA), KIND_SCHEDA: kind_summary(KIND_SCHEDA),
        },
        "leagues": sorted(leagues.values(), key=lambda lg: lg["name"] or ""),
        "levels": {"prudente": LEVEL_MIN_PRUDENTE, "media": LEVEL_MIN_MEDIA},
        # giorni vicini con partite dei 16 campionati, per le frecce della pagina
        "days": [{"day": d.isoformat(), "fixtures": int(n)} for d, n in sorted(around.items())],
        "fixtures": rows,
        "note": "Niente e' obbligatorio: una partita senza giocate e' una risposta valida.",
    }
