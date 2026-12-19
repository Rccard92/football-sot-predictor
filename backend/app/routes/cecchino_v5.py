"""API Cecchino V5 (docs/v5/LIVE_REGOLE.md): sola lettura pubblica su /api/cecchino/v5 e confronto dei motori."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.access_control import require_principal
from app.core.database import get_db
from app.core.user_auth import Principal
from app.services.audit.readonly import readonly_session
from app.services.cecchino_v5 import serving

router = APIRouter(prefix="/cecchino", tags=["cecchino-v5"])


def _parse_date(raw: str | None) -> date:
    if raw is None or not raw.strip():
        return serving.today_rome()
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"data non valida: {raw}") from exc


@router.get("/v5/valore-u25-exam")
def get_valore_u25_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Prova storica V5 Valore Under 2,5 (Giovanni, 17-18/11/2026): start=true la avvia in background, poi si legge."""
    from app.services.cecchino_v5.valore_u25_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/plays")
def get_v5_plays(date_: str | None = Query(default=None, alias="date"), db: Session = Depends(readonly_session)) -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(serving.v5_day(db, _parse_date(date_))))


@router.get("/engines/compare")
def get_engines_compare(days: int = Query(default=30, ge=1, le=120), db: Session = Depends(readonly_session)) -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(serving.engines_compare(db, days=days)))


@router.get("/v5/today-fixture/{today_fixture_id}")
def get_v5_today_fixture(today_fixture_id: int, db: Session = Depends(readonly_session)) -> JSONResponse:
    from app.services.cecchino_v5.fixture_view import fixture_view

    return JSONResponse(content=jsonable_encoder(fixture_view(db, today_fixture_id)))


@router.get("/v5/fixture/{v4_fixture_id}")
def get_v5_fixture(v4_fixture_id: int, db: Session = Depends(readonly_session)) -> JSONResponse:
    """La scheda V5 di una partita dei 16 campionati, aperta dalla pagina «Cecchino V5»."""
    from app.services.cecchino_v5.fixture_view import fixture_view_v4

    return JSONResponse(content=jsonable_encoder(fixture_view_v4(db, v4_fixture_id)))


@router.get("/v5/giornata")
def get_v5_giornata(date_: str | None = Query(default=None, alias="date"), db: Session = Depends(readonly_session)) -> JSONResponse:
    """Partite dei 16 campionati del giorno con le giocate mostrate (scheda, singole, multiple). Sola lettura."""
    from app.services.cecchino_v5.giornata import day_board

    return JSONResponse(content=jsonable_encoder(day_board(db, _parse_date(date_))))


class FoundQuoteIn(BaseModel):
    play_id: int
    quota: float


@router.post("/v5/scheda/quota")
def post_found_quota(
    body: FoundQuoteIn, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
) -> JSONResponse:
    """Quota trovata davvero per un consiglio della scheda (docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md)."""
    from app.services.cecchino_v5.scheda import FoundQuoteError, save_found_quota

    try:
        out = save_found_quota(db, principal, body.play_id, body.quota)
    except FoundQuoteError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    return JSONResponse(content=jsonable_encoder(out))


class MissingMarketIn(BaseModel):
    play_id: int
    cancel: bool = False


@router.post("/v5/scheda/mercato-assente")
def post_v5_missing_market(
    body: MissingMarketIn, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
) -> JSONResponse:
    """«Non c'è su Bet365»: l'utente segnala che il mercato di una giocata mostrata non si puo' giocare (o annulla la
    segnalazione). Non cambia la giocata: l'elenco si rilegge dalla chat e si aggiorna la lista dei mercati esclusi."""
    from app.services.cecchino_v5.bet365_markets import ReportError, save_report

    try:
        out = save_report(db, principal, body.play_id, cancel=body.cancel)
    except ReportError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    return JSONResponse(content=jsonable_encoder(out))


@router.get("/v5/mercati-assenti")
def get_v5_missing_markets(db: Session = Depends(readonly_session)) -> JSONResponse:
    """Segnalazioni «non c'è su Bet365» per campionato e mercato, e i mercati gia' esclusi. Sola lettura."""
    from app.services.cecchino_v5.bet365_markets import summary

    return JSONResponse(content=jsonable_encoder(summary(db)))


@router.get("/v5/analista/dossier")
def get_analyst_dossier(
    date_: str | None = Query(default=None, alias="date"),
    fixture_ids: str | None = Query(default=None, description="id partita separati da virgola (al massimo 8): dossier completo"),
    only_open: bool = Query(default=True),
    include_all: bool = Query(default=False, description="mostra anche le partite non esposte, con il motivo"),
    cap: int | None = Query(default=None, ge=1, le=100, description="tetto delle partite esposte (di base 15)"),
    db: Session = Depends(readonly_session),
) -> JSONResponse:
    """Analista AI della V5 (docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md): elenco delle partite esposte del giorno
    (canoni di esposizione) e protocollo; con `fixture_ids` il dossier completo di quelle partite."""
    from app.services.cecchino_v5 import analyst

    ids: list[int] | None = None
    if fixture_ids and fixture_ids.strip():
        try:
            ids = [int(x) for x in fixture_ids.split(",") if x.strip()]
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"fixture_ids non valido: {fixture_ids}") from exc
    return JSONResponse(content=jsonable_encoder(analyst.dossier(db, _parse_date(date_), fixture_ids=ids, only_open=only_open, include_all=include_all, cap=cap)))


@router.get("/v5/analista/prova")
def get_analyst_trial(db: Session = Depends(readonly_session)) -> JSONResponse:
    """Stato della prova dell'analista AI: giocate confermate contro scartate; dal 19/12/2026 anche la prova dei suoi
    consigli «giocherei» (proposte)."""
    from app.services.cecchino_v5 import analyst

    return JSONResponse(content=jsonable_encoder({**analyst.trial(db), "proposte": analyst.proposals_trial(db)}))


@router.get("/v5/analista/giudizi")
def get_analyst_verdicts(
    date_from: str | None = Query(default=None), date_to: str | None = Query(default=None), db: Session = Depends(readonly_session)
) -> JSONResponse:
    """Giudizi dell'analista AI di un periodo (di base: oggi) con gli esiti, per rivederli dopo le partite."""
    from app.services.cecchino_v5 import analyst

    start = _parse_date(date_from)
    end = _parse_date(date_to) if date_to else start
    return JSONResponse(content=jsonable_encoder({**analyst.verdict_list(db, start, end), "proposte": analyst.proposals_trial(db, start, end)}))


@router.get("/v3/v32-exam")
def get_v32_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame V3.2 (docs/v3/V32_ESAME_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo, poi si legge lo stato."""
    from app.services.cecchino_v3_live.v32_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/league-map")
def get_league_map(start: bool = Query(default=False)) -> JSONResponse:
    """Mappa dei 16 campionati (docs/campionati/MAPPA_V1_PREREGISTRAZIONE.md): `start=true` la calcola in sottofondo."""
    from app.services.cecchino_v5.league_map import map_state

    return JSONResponse(content=jsonable_encoder(map_state(start=start)))


@router.get("/v5/combo-exam")
def get_combo_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame combo v1 (docs/combo/COMBO_V1_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.combo_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/pattern-search")
def get_pattern_search(start: bool = Query(default=False)) -> JSONResponse:
    """Ricerca ampia dei pattern (docs/campionati/PATTERN_V1_PREREGISTRAZIONE.md): `start=true` la avvia in sottofondo."""
    from app.services.cecchino_v5.pattern_search import search_state

    return JSONResponse(content=jsonable_encoder(search_state(start=start)))


@router.get("/v5/squad-exam")
def get_squad_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame strato squadre v1 (docs/squadre/SQUADRE_V1_PREREGISTRAZIONE.md): `start=true` lo (ri)avvia in sottofondo."""
    from app.services.cecchino_v5.squad_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/squad-data")
def get_squad_data(db: Session = Depends(readonly_session)) -> JSONResponse:
    """Avanzamento dello storico giocatori e assenze per stagione (senza lanciare l'esame squadre)."""
    from app.services.cecchino_v5.squad_exam import data_status

    return JSONResponse(content=jsonable_encoder({"seasons": data_status(db)}))


@router.get("/v5/squad-exam-v2")
def get_squad_exam_v2(start: bool = Query(default=False)) -> JSONResponse:
    """Esame strato squadre v2 (docs/squadre/SQUADRE_V2_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.squad_exam_v2 import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/stat-v2-exam")
def get_stat_v2_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame specialisti statistici v2 (docs/v5/esami/STATISTICI_V2_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.stat_v2_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/fase2-exam")
def get_fase2_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame V5 fase 2 (docs/v5/esami/FASE2_FORZA_DINAMICA_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.fase2_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/v53-exam")
def get_v53_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame V5.3 (docs/v5/esami/V53_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo, una volta sola."""
    from app.services.cecchino_v5.v53_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/colpi")
def get_v5_colpi(date_: str | None = Query(default=None, alias="date"), db: Session = Depends(readonly_session)) -> JSONResponse:
    """Colpi scelti e gambe da combo del giorno, in prova (docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md)."""
    from app.services.cecchino_v5.colpi import day_list

    return JSONResponse(content=jsonable_encoder(day_list(db, _parse_date(date_))))


@router.get("/v5/colpi/anteprima")
def get_v5_colpi_preview(date_: str | None = Query(default=None, alias="date"), db: Session = Depends(readonly_session)) -> JSONResponse:
    """Cosa darebbe adesso la regola dei colpi scelti sulle partite del giorno, senza sigillare niente (controllo del calcolo)."""
    from app.services.cecchino_v5.colpi import preview

    return JSONResponse(content=jsonable_encoder(preview(db, _parse_date(date_))))


@router.get("/v5/rosa-exam")
def get_rosa_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame V5 dalla rosa (docs/v5/esami/ROSA_V1_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo, una volta sola."""
    from app.services.cecchino_v5.rosa_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/taratura-exam")
def get_taratura_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Controllo sulla taratura continua (docs/v5/esami/TARATURA_CONTINUA_PREREGISTRAZIONE.md): `start=true` lo avvia
    in sottofondo, una volta sola."""
    from app.services.cecchino_v5.taratura_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/ammonito-exam")
def get_ammonito_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame «giocatore ammonito» (docs/v5/esami/AMMONITO_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo,
    una volta sola."""
    from app.services.cecchino_v5.ammonito_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/assenze-exam")
def get_assenze_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame assenze dei titolari e tiri in porta (docs/v5/esami/ASSENZE_V1_PREREGISTRAZIONE.md): `start=true` lo avvia in
    sottofondo, una volta sola."""
    from app.services.cecchino_v5.assenze_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/c1-lineup-exam")
def get_c1_lineup_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame C1 formazioni (docs/v5/esami/C1_FORMAZIONI_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.lineup_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/c2-player-exam")
def get_c2_player_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame C2 giocatori (docs/v5/esami/C2_GIOCATORI_PREREGISTRAZIONE.md): `start=true` lo avvia in sottofondo."""
    from app.services.cecchino_v5.player_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/c3-morning-exam")
def get_c3_morning_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame C3 giocatori al mattino (docs/v5/esami/C3_GIOCATORI_MATTINO_PREREGISTRAZIONE.md): `start=true` lo avvia."""
    from app.services.cecchino_v5.morning_exam import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/m1-player-engine-exam")
def get_m1_player_engine_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esame M1 motore giocatori (docs/v5/esami/M1_MOTORE_GIOCATORI_PREREGISTRAZIONE.md): `start=true` lo avvia."""
    from app.services.cecchino_v5.player_engine import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/m1b-f1-p1-exam")
def get_m1b_f1_p1_exam(start: bool = Query(default=False)) -> JSONResponse:
    """Esami M1b (stima), F1 falli, P1 parate (docs/v5/esami/M1B_F1_P1_PREREGISTRAZIONE.md): `start=true` li avvia."""
    from app.services.cecchino_v5.player_markets import exam_state

    return JSONResponse(content=jsonable_encoder(exam_state(start=start)))


@router.get("/v5/m1b-forward")
def get_m1b_forward(start: bool = Query(default=False)) -> JSONResponse:
    """M1b in avanti (partite dal 06/12/2026, parametri congelati): `start=true` lo ricalcola."""
    from app.services.cecchino_v5.player_markets import forward_state

    return JSONResponse(content=jsonable_encoder(forward_state(start=start)))


@router.get("/v5/probable-lineups")
def get_probable_lineups(date_: str | None = Query(default=None, alias="date"), db: Session = Depends(readonly_session)) -> JSONResponse:
    """Probabili SportAPI del giorno (Europe/Rome): per partita evento collegato, titolari collegati, assenti, ultimo
    controllo; per le partite con l'ufficiale, titolari indovinati su 11 dall'ultima probabile presa prima."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from sqlalchemy import select

    from app.models.cecchino_v4 import CecchinoV4Fixture, CecchinoV4SportApiEvent
    from app.services.cecchino_v4.live.probable_lineups import accuracy, latest_probable

    day = date.fromisoformat(date_) if date_ else datetime.now(ZoneInfo("Europe/Rome")).date()
    fixtures = list(db.scalars(select(CecchinoV4Fixture).where(CecchinoV4Fixture.match_date == day).order_by(CecchinoV4Fixture.kickoff_at)).all())
    events = {e.fixture_id: e for e in db.scalars(select(CecchinoV4SportApiEvent).where(CecchinoV4SportApiEvent.fixture_id.in_([f.id for f in fixtures] or [0]))).all()}
    rows = []
    for f in fixtures:
        ev = events.get(f.id)
        prob = latest_probable(db, f.id)
        lu = (prob.lineups_json if prob is not None else None) or {}
        rows.append({
            "fixture_id": f.id, "match": f"{f.home_team} - {f.away_team}", "competition": f.competition,
            "kickoff_at": f.kickoff_at.isoformat() if f.kickoff_at else None, "official": f.lineups_status,
            "event_id": ev.event_id if ev else None, "match_info": ev.match_json if ev else None,
            "probable_taken_at": prob.taken_at.isoformat() if prob else None,
            "probable_checked_at": prob.checked_at.isoformat() if prob else None,
            "confirmed": prob.confirmed if prob else None, "linked": lu.get("linked"),
            "starters": {s: len((lu.get(s) or {}).get("starters") or []) for s in ("home", "away")} if prob else None,
            "missing": {s: [m.get("name") for m in (lu.get(s) or {}).get("missing") or []] for s in ("home", "away")} if prob else None,
        })
    summary = {
        "fixtures": len(fixtures), "with_event": sum(1 for r in rows if r["event_id"]),
        "with_probable": sum(1 for r in rows if r["probable_taken_at"]),
        "complete_linked": sum(1 for r in rows if (r["linked"] or {}).get("home", 0) >= 11 and (r["linked"] or {}).get("away", 0) >= 11),
    }
    return JSONResponse(content=jsonable_encoder({"day": day.isoformat(), "summary": summary, "accuracy": accuracy(db, fixtures), "fixtures": rows}))


@router.get("/v5/fase2-diag")
def get_fase2_diag(start: bool = Query(default=False)) -> JSONResponse:
    """Diagnosi delle giocabili su quote V4 (app/services/cecchino_v5/fase2_diag.py): `start=true` la avvia in sottofondo."""
    from app.services.cecchino_v5.fase2_diag import diag_state

    return JSONResponse(content=jsonable_encoder(diag_state(start=start)))
