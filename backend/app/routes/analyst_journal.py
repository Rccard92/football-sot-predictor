"""Diario analisi (dal 30/10/2026): giocate, scheda pronostico, progressioni di cassa e report.

Chi vede cosa (decisione dell'utente, 30/10/2026): un analista vede e modifica solo le sue giocate e
progressioni; gli amministratori vedono tutto (in sola lettura per i diari degli altri).
Anche gli amministratori possono scrivere nel proprio diario (richiesta dell'utente, 30/10/2026): chi entra
con l'accesso di emergenza scrive a nome di un account amministratore con l'email di emergenza, creato al
primo salvataggio se non esiste ancora.
"""

from __future__ import annotations

import dataclasses
import io
import logging
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access_control import require_principal
from app.core.config import get_settings
from app.core.database import get_db
from app.core.user_auth import KIND_EMERGENCY_ADMIN, Principal, generate_password, hash_password, normalize_email
from app.models.analyst_journal import (
    CYCLE_CLOSED,
    CYCLE_OPEN,
    ENTRY_PENDING,
    AnalystCycle,
    AnalystEntry,
    AnalystEntryReview,
    AnalystMatchNote,
)
from app.models.analyst_capitolato import PAPER_BLOCKED, PAPER_HYPOTHESIS_2, AnalystEntryChange, AnalystEntryPhoto
from app.models.app_user import ROLE_ADMIN, AppUser
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.services.analyst.paper import group_summary, link_exception, paper_codes, paper_plays, record as record_paper, settle_paper
from app.services.analyst.report_extras import advice_beyond, advice_counts, answer_stats, coverage_ids, exception_summary
from app.services.analyst.photos import ALLOWED_MIME, MAX_BYTES, MAX_PHOTOS, MIN_CAPTION, TOO_BIG, PhotoError, process_photo
from app.services.analyst.journal import (
    ANSWER_KEYS,
    ANSWER_VALUES,
    EXCEPTION_MIN,
    RISK_NOTE_MIN,
    clean_answers,
    CHECKLIST,
    MARKET_BY_KEY,
    MARKETS,
    SOURCES,
    build_report,
    checklist_hints,
    clean_checklist,
    cycle_entries,
    cycle_payload,
    entry_payload,
    fixture_fields,
    is_locked,
    kpi_row,
    odds_read_at,
    settle_entries,
    tool_snapshot,
)
from app.services.analyst.staking import DEFAULTS, MAX_BETS, METHOD_LABELS, METHODS, normalize_settings
from app.services.analyst.rules import (
    CODE_LABELS,
    MANUAL_TAGS,
    MATCH_TYPES,
    QUOTA_CODES,
    checklist_warning,
    clean_rules,
    entry_check,
    entry_codes,
    fixture_context,
    load_rules,
    quota_status,
    quota_warnings,
    rules_version,
    save_rules,
    uses_checklist,
)
from app.services.analyst.closing import refresh_clv
from app.services.analyst.form import alert_markets
from app.services.analyst.leagues import NOT_ADMITTED_REASON, league_admitted
from app.services.analyst.table import _quotes as _table_quotes
from app.services.analyst.table import day_rows, filter_rows, league_tables, row_for
from app.services.analyst.signs import STATE_BLOCKED, STATE_LABELS, evaluate_row, sign_of
from app.services.analyst.late_entries import LATE_NOTE
from app.services.analyst.news import ANSWER_LABELS as NEWS_LABELS
from app.services.analyst.news import ANSWERS as NEWS_ANSWERS
from app.services.analyst.news import VERSION as NEWS_VERSION
from app.services.analyst.news_db import news_for_save
from app.services.analyst.news_db import quota_now as news_quota_now
from app.services.analyst.news_db import search as news_search_run
from app.services.analyst.segni_auto import is_segni_market
from app.services.analyst.segni_auto import place as segni_place
from app.services.analyst.storico import attach_storico, data_check, storico_map, storico_to_save
from app.services.analyst.version import CHANGELOG, VERSION
from app.services.analyst.live_entries import CHECK_OK as LIVE_CHECK_OK
from app.services.analyst.live_entries import CHECK_TO_VERIFY as LIVE_CHECK_TO_VERIFY
from app.services.analyst.live_entries import LIVE_RULES_CHECKED, LIVE_WINDOW, LiveDataError, build_live_json, live_sign_state
from app.services.analyst.live_entries import MAX_MINUTE as LIVE_MAX_MINUTE
from app.services.analyst.live_entries import in_report as live_in_report
from app.services.analyst.live_entries import badge_text as live_badge_text
from app.services.analyst.live_entries import live_payload as live_entry_payload
from app.services.analyst.live_entries import fetch_state as fetch_live_state
from app.services.analyst.live_entries import save_block as live_save_block
from app.services.analyst.live_entries import sign_block as live_sign_block

router = APIRouter(prefix="/analyst-journal", tags=["analyst-journal"])
logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _scope(principal: Principal, user_id: int | None) -> int | None:
    """Di chi sono i dati richiesti: l'analista vede solo i suoi; l'amministratore tutti o uno a scelta."""
    if principal.is_admin:
        return user_id
    if principal.user is None:
        raise HTTPException(status_code=403, detail="Serve un account")
    return principal.user.id


def _emergency_account(db: Session) -> AppUser | None:
    email = normalize_email(get_settings().emergency_admin_email)
    if "@" not in email:
        return None
    user = db.execute(select(AppUser).where(AppUser.email == email)).scalar_one_or_none()
    return user if user is None or user.is_active else None


def journal_principal(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)) -> Principal:
    """L'accesso di emergenza usa l'account con l'email di emergenza, se esiste (per vedere e modificare il suo diario)."""
    if principal.kind == KIND_EMERGENCY_ADMIN and principal.user is None:
        user = _emergency_account(db)
        if user is not None:
            return dataclasses.replace(principal, user=user)
    return principal


def _writer(principal: Principal, db: Session) -> AppUser:
    if principal.user is not None:
        return principal.user
    if principal.kind == KIND_EMERGENCY_ADMIN:
        email = normalize_email(get_settings().emergency_admin_email)
        if "@" in email and db.execute(select(AppUser.id).where(AppUser.email == email)).first() is None:
            # Password a caso mai mostrata: si entra sempre con la password di emergenza
            # (o la si reimposta dal pannello utenti per farne un account normale).
            user = AppUser(
                email=email,
                first_name="Amministratore",
                last_name="(emergenza)",
                role=ROLE_ADMIN,
                password_hash=hash_password(generate_password()),
                must_change_password=True,
                is_active=True,
            )
            db.add(user)
            db.flush()
            return user
    raise HTTPException(status_code=403, detail="Per scrivere nel diario serve un account attivo")


def _own_entry(db: Session, principal: Principal, entry_id: int) -> AnalystEntry:
    entry = db.get(AnalystEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Giocata non trovata")
    if principal.user is None or entry.user_id != principal.user.id:
        raise HTTPException(status_code=403, detail="Puoi modificare solo le tue giocate")
    return entry


def _visible_entry(db: Session, principal: Principal, entry_id: int) -> AnalystEntry:
    entry = db.get(AnalystEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Giocata non trovata")
    if not principal.is_admin and (principal.user is None or entry.user_id != principal.user.id):
        raise HTTPException(status_code=403, detail="Giocata di un altro utente")
    return entry


def _own_cycle(db: Session, principal: Principal, cycle_id: int) -> AnalystCycle:
    cycle = db.get(AnalystCycle, cycle_id)
    if cycle is None:
        raise HTTPException(status_code=404, detail="Progressione non trovata")
    if principal.user is None or cycle.user_id != principal.user.id:
        raise HTTPException(status_code=403, detail="Puoi modificare solo le tue progressioni")
    return cycle


def _visible_cycle(db: Session, principal: Principal, cycle_id: int) -> AnalystCycle:
    cycle = db.get(AnalystCycle, cycle_id)
    if cycle is None:
        raise HTTPException(status_code=404, detail="Progressione non trovata")
    if not principal.is_admin and (principal.user is None or cycle.user_id != principal.user.id):
        raise HTTPException(status_code=403, detail="Progressione di un altro utente")
    return cycle


def _names(db: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(AppUser.id, AppUser.first_name, AppUser.last_name).where(AppUser.id.in_(ids))).all()
    return {uid: f"{fn} {ln}" for uid, fn, ln in rows}


def _float(value: Any, field: str, *, minimum: float | None = None) -> float | None:
    if value is None or value == "":
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{field}: numero non valido") from None
    if minimum is not None and out < minimum:
        raise HTTPException(status_code=400, detail=f"{field}: deve essere almeno {minimum:g}")
    return out


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _bookmaker(value: Any) -> str | None:
    text_value = " ".join(str(value or "").split())[:40]
    return text_value or None


def _entries_query(principal: Principal, *, user_id, date_from, date_to, cycle_id, outcome):
    q = select(AnalystEntry)
    scope = _scope(principal, user_id)
    if scope is not None:
        q = q.where(AnalystEntry.user_id == scope)
    if date_from:
        q = q.where(AnalystEntry.match_date >= date_from)
    if date_to:
        q = q.where(AnalystEntry.match_date <= date_to)
    if cycle_id:
        q = q.where(AnalystEntry.cycle_id == cycle_id)
    if outcome:
        q = q.where(AnalystEntry.outcome == outcome)
    return q.order_by(AnalystEntry.match_date.desc(), AnalystEntry.kickoff.desc().nulls_last(), AnalystEntry.id.desc())


# --- informazioni fisse ---------------------------------------------------------------------------


@router.post("/news/search")
def news_search(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """«Cerca notizie» (Parte B del 16/12/2026): tre riquadri, quota Bet365 al clic e risposta proposta.

    In POST: legge API-Football (a pagamento) e Google News, quindi la chiave di audit in sola lettura non ci arriva."""
    user = _writer(principal, db)
    body = body or {}
    try:
        fx = db.get(CecchinoTodayFixture, int(body.get("today_fixture_id")))
    except (TypeError, ValueError):
        fx = None
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    market_key = str(body.get("market_key") or "") or None
    if market_key is not None and market_key not in MARKET_BY_KEY:
        raise HTTPException(status_code=400, detail="Pronostico non valido")
    return news_search_run(db, user.id, fx, market_key, _now())


@router.get("/meta")
def meta(principal: Principal = Depends(journal_principal)) -> dict[str, Any]:
    return {
        "markets": MARKETS,
        "checklist": CHECKLIST,
        "sources": SOURCES,
        "methods": [
            {"key": m, "label": METHOD_LABELS[m], "defaults": DEFAULTS[m], "max_bets": MAX_BETS[m]} for m in METHODS
        ],
        "can_write": principal.user is not None or principal.kind == KIND_EMERGENCY_ADMIN,
        "is_admin": principal.is_admin,
        "user_id": principal.user.id if principal.user else None,
        "error_codes": CODE_LABELS,
        "review_tags": MANUAL_TAGS,
        "match_types": list(MATCH_TYPES),
        # capitolato del 24/11/2026
        "answers": ANSWER_KEYS,
        "answer_values": ANSWER_VALUES,
        # 16/12/2026 (Parte B): la domanda unica al posto delle tre
        "news_answers": NEWS_ANSWERS,
        "news_version": NEWS_VERSION,
        "risk_note_min": RISK_NOTE_MIN,
        # 30/12/2026 (punto 7): versione in uso e registro delle modifiche
        "version": VERSION,
        "changelog": CHANGELOG,
        "exception_min": EXCEPTION_MIN,
        "photos": {"max": MAX_PHOTOS, "max_mb": MAX_BYTES // (1024 * 1024), "caption_min": MIN_CAPTION},
    }


@router.get("/analysts")
def analysts(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Per l'amministratore: chi ha un diario (per il filtro)."""
    if not principal.is_admin:
        me = principal.user
        return {"analysts": [{"id": me.id, "name": f"{me.first_name} {me.last_name}"}] if me else []}
    ids = {uid for (uid,) in db.execute(select(AnalystEntry.user_id).distinct()).all()}
    ids |= {uid for (uid,) in db.execute(select(AnalystCycle.user_id).distinct()).all()}
    names = _names(db, ids)
    return {"analysts": sorted(({"id": i, "name": n} for i, n in names.items()), key=lambda x: x["name"])}


# --- tabella analisi (bozza di Giovanni, 05/11/2026) ----------------------------------------------

TABLE_PAGE_SIZE = 50


def _rome_today() -> date:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Europe/Rome")).date()


@router.get("/table")
def match_table(
    day: date | None = None,
    upcoming: bool = True,
    country: str | None = None,
    league: str | None = None,
    q: str | None = None,
    page: int = 1,
    playable: bool = False,
    match_type: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Una riga per partita del giorno: forma, gol, gialli, equilibrio, quote e note. 50 righe per pagina.

    Dal 26/11/2026 (capitolato di Giovanni) ogni riga ha i segni con Q, stato e motivo ("evaluation"); filtri
    "solo con segni giocabili" (giocabili o da verificare) e tipo di partita."""
    day = day or _rome_today()
    now = _now()
    rows = day_rows(db, day)
    rules = load_rules(db)
    base = filter_rows(rows, now=now, upcoming_only=upcoming, country=None, league=None, query=None)
    countries = sorted({r["country"] for r in base if r["country"]})
    leagues = sorted({r["league"] for r in base if r["league"] and (not country or r["country"] == country)})
    # 05/12/2026 sera (prompt M): nel filtro tutti i tipi partita (Equilibrio aperto compreso), poi quelli in piu'
    match_types = [*MATCH_TYPES, *sorted({r["match_type"] for r in base if r.get("match_type")} - set(MATCH_TYPES))]
    picked = filter_rows(rows, now=now, upcoming_only=upcoming, country=country, league=league, query=q)
    evaluations = {r["today_fixture_id"]: evaluate_row(rules, r) for r in picked}
    if match_type:
        picked = [r for r in picked if r.get("match_type") == match_type]
    if playable:
        picked = [r for r in picked if evaluations[r["today_fixture_id"]]["counts"]["playable"] + evaluations[r["today_fixture_id"]]["counts"]["check"] > 0]
    page = max(1, int(page))
    chunk = [dict(r) for r in picked[(page - 1) * TABLE_PAGE_SIZE : page * TABLE_PAGE_SIZE]]
    ids = [r["today_fixture_id"] for r in chunk]
    notes = db.execute(select(AnalystMatchNote).where(AnalystMatchNote.today_fixture_id.in_(ids))).scalars().all() if ids else []
    names = _names(db, {n.user_id for n in notes})
    me = principal.user.id if principal.user else None
    # 03/12/2026: giocate sulle gare della pagina (promemoria e CLV in testata, prompt 10 e 12) e gol attesi (prompt 11)
    plays_by_fx: dict[int, list[AnalystEntry]] = {}
    if ids:
        for e in db.execute(select(AnalystEntry).where(AnalystEntry.today_fixture_id.in_(ids))).scalars():
            plays_by_fx.setdefault(int(e.today_fixture_id), []).append(e)
    expected = _expected_goals(db, ids)
    smap = _storico_safe(db)
    for r in chunk:
        plays = plays_by_fx.get(r["today_fixture_id"], [])
        r["my_entries"] = [
            {"id": e.id, "market_label": e.market_label, "quota": e.quota, "clv": e.clv, "clv_ratio": e.clv_ratio, "closing_status": e.closing_status,
             "live": live_badge_text(e)}
            for e in plays
            if me is not None and e.user_id == me
        ]
        r["others_played"] = sum(1 for e in plays if e.user_id != me)
        # ritocchi del 17/12/2026: scarto, fascia e storico per segno; «dati da verificare» della gara
        r["evaluation"] = attach_storico(evaluations[r["today_fixture_id"]], smap)
        r["data_verify"] = data_check(r)  # «data_check» della riga e' gia' il controllo dei dati delle squadre
        r["expected_goals"] = expected.get(r["today_fixture_id"]) or _expected_from_probs(r["evaluation"])
        # colori delle quote con le regole di acquisto di oggi (07/11/2026)
        r["quotes"] = [
            {
                **q,
                "status": quota_status(rules, q["key"], q["quota"], q.get("quota_cecchino"), r.get("match_type")),
                "warnings": [w["text"] for w in quota_warnings(rules, q["key"], q["quota"], q.get("quota_cecchino"), r.get("match_type"))],
                # "forma da gol" (09/11/2026) e primo tempo (18/11): avviso arancione, non cambia il colore della regola
                "goal_alert": q["key"] in alert_markets(r),
            }
            for q in r["quotes"]
        ]
        mine = [n for n in notes if n.today_fixture_id == r["today_fixture_id"] and n.user_id == me]
        r["my_note"] = mine[0].note if mine else ""
        # gli amministratori leggono anche le note degli altri (in sola lettura)
        r["other_notes"] = (
            [
                {"user_name": names.get(n.user_id), "note": n.note}
                for n in notes
                if n.today_fixture_id == r["today_fixture_id"] and n.user_id != me and n.note.strip()
            ]
            if principal.is_admin
            else []
        )
        r["started"] = bool(r["kickoff"] and datetime.fromisoformat(r["kickoff"]) <= now)
    return {
        "day": day.isoformat(),
        "total": len(picked),
        "total_day": len(rows),
        "page": page,
        "page_size": TABLE_PAGE_SIZE,
        "countries": countries,
        "leagues": leagues,
        "match_types": match_types,
        "rows": chunk,
        "can_write": principal.user is not None or principal.kind == KIND_EMERGENCY_ADMIN,
        "rules_version": rules_version(rules),
        # ora delle quote del mattino della pagina (la piu' recente delle righe)
        "odds_at": max((r.get("odds_checked_at") or "" for r in rows), default="") or None,
        # soglia consigliata del giorno (prompt 21): giocate dell'analista con questa data gara
        "my_day": {
            "count": (
                db.execute(select(func.count(AnalystEntry.id)).where(AnalystEntry.user_id == me, AnalystEntry.match_date == day)).scalar_one()
                if me is not None
                else 0
            ),
            "threshold": int(rules.get("advice_day", 3)),
        },
    }


def _expected_from_probs(evaluation: dict[str, Any] | None) -> dict[str, Any]:
    """Prompt J (05/12/2026 sera): senza la lettura V3 i gol attesi si stimano dalle probabilita' Under/Over del
    Cecchino (Poisson), con l'etichetta «stimati dalle probabilità»; se non si puo', n.d. con il motivo."""
    from app.services.analyst.report_extras import XG_ESTIMATED, XG_MISSING, expected_goals_from_probs

    probs = {str(s.get("key")): s.get("prob_cecchino") for s in ((evaluation or {}).get("signs") or [])}
    total = expected_goals_from_probs(probs)
    if total is None:
        return {"total": None, "home": None, "away": None, "source": None, "note": XG_MISSING}
    return {"total": total, "home": None, "away": None, "source": "probabilita", "note": XG_ESTIMATED}


def _expected_goals(db: Session, today_fixture_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Gol attesi del modello per la gara (V3, indice intensita' gol), se c'e' la lettura; altrimenti niente (n.d.)."""
    if not today_fixture_ids:
        return {}
    try:
        from app.models.cecchino_live_prediction import CecchinoLivePrediction

        out: dict[int, dict[str, Any]] = {}
        for pred in db.execute(
            select(CecchinoLivePrediction)
            .where(CecchinoLivePrediction.today_fixture_id.in_(today_fixture_ids), CecchinoLivePrediction.model == "V3")
            .order_by(CecchinoLivePrediction.frozen_at.desc())
        ).scalars():
            fid = int(pred.today_fixture_id)
            if fid in out:
                continue
            goals = (((pred.modules_json or {}).get("indices") or {}).get("intensita_goal")) or {}
            if goals.get("total") is not None:
                out[fid] = {"total": goals.get("total"), "home": goals.get("home"), "away": goals.get("away")}
        return out
    except Exception:  # noqa: BLE001 - un dato in piu' non deve mai togliere la tabella
        return {}


@router.post("/table/notes/{today_fixture_id}")
def save_match_note(today_fixture_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Nota dell'analista sulla partita: si salva da sola mentre scrive, anche dopo il calcio d'inizio."""
    user = _writer(principal, db)
    if db.get(CecchinoTodayFixture, today_fixture_id) is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    text = str((body or {}).get("note") or "")[:5000]
    note = db.execute(
        select(AnalystMatchNote).where(AnalystMatchNote.user_id == user.id, AnalystMatchNote.today_fixture_id == today_fixture_id)
    ).scalar_one_or_none()
    if note is None:
        note = AnalystMatchNote(user_id=user.id, today_fixture_id=today_fixture_id, note=text)
        db.add(note)
    else:
        note.note = text  # svuotata resta come riga vuota: niente si cancella
        note.updated_at = _now()
    db.commit()
    return {"today_fixture_id": today_fixture_id, "note": note.note}


@router.get("/table/standings/{today_fixture_id}")
def match_standings(today_fixture_id: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Classifica completa del campionato della partita: totale, casa e trasferta (06/11/2026)."""
    out = league_tables(db, today_fixture_id)
    if out is None:
        raise HTTPException(status_code=404, detail="Classifica non disponibile per questa partita")
    return out


_moves_cache: dict[str, Any] = {}


@router.get("/odds-moves")
def odds_moves(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Seconda lettura a 75' (18/11/2026, 8 settimane): per mercato quante volte il mercato va verso il Cecchino."""
    import time as _time

    from app.services.analyst.odds_reads import summary

    hit = _moves_cache.get("v")
    if hit and _time.monotonic() - hit[0] < 600:
        return hit[1]
    out = summary(db)
    _moves_cache["v"] = (_time.monotonic(), out)
    return out


# --- partita (per il dialogo "Aggiungi al diario") ------------------------------------------------


@router.get("/fixture/{today_fixture_id}")
def fixture_info(
    today_fixture_id: int,
    market_key: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fx = db.get(CecchinoTodayFixture, today_fixture_id)
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    fields = fixture_fields(fx)
    kickoff = fx.kickoff if fx.kickoff is None or fx.kickoff.tzinfo else fx.kickoff.replace(tzinfo=timezone.utc)
    markets = []
    for m in MARKETS:
        row = kpi_row(fx, m["key"]) or {}
        markets.append({**m, "quota_book": row.get("quota_book"), "prob_cecchino": row.get("prob_cecchino")})
    mine = []
    if principal.user is not None:
        mine = [
            entry_payload(e)
            for e in db.execute(
                select(AnalystEntry).where(
                    AnalystEntry.user_id == principal.user.id, AnalystEntry.today_fixture_id == today_fixture_id
                )
            ).scalars()
        ]
    return {
        "fixture": {
            **fields,
            "match_date": fields["match_date"].isoformat(),
            "kickoff": kickoff.isoformat() if kickoff else None,
            "started": bool(kickoff and kickoff <= _now()),
            # ora della quota del tool (09/11/2026): avviso se ha piu' di 6 ore
            "odds_checked_at": _iso(odds_read_at(fx)),
        },
        "markets": markets,
        "hints": checklist_hints(db, fx, market_key),
        "my_entries": mine,
        # ritocchi del 17/12/2026 (ritocco 3): riquadro giallo e conferma «Ho controllato i dati» prima di salvare
        "data_verify": _fixture_data_check(db, fx),
    }


def _storico_safe(db: Session) -> dict[str, Any]:
    """Storico della scheda; se l'archivio non si legge, la Tabella e il salvataggio funzionano lo stesso (storico n.d.)."""
    try:
        return storico_map(db)
    except Exception:  # noqa: BLE001
        logger.warning("storico del Diario non letto", exc_info=True)
        db.rollback()
        return {"cells": {}, "computed_at": None}


def _fixture_data_check(db: Session, fx: CecchinoTodayFixture) -> dict[str, Any]:
    try:
        row = row_for(db, int(fx.id))
    except Exception:  # noqa: BLE001 - l'avviso non deve mai impedire di aprire il modulo
        row = None
    return data_check(row, fx.country_name, fx.league_name)


# --- regole di acquisto (07/11/2026) --------------------------------------------------------------


@router.get("/rules")
def get_rules(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"rules": load_rules(db), "markets": MARKETS, "can_edit": principal.is_admin}


@router.post("/rules")
def update_rules(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Solo gli amministratori cambiano le soglie; le giocate gia' salvate tengono il controllo di quel momento."""
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo gli amministratori cambiano le regole")
    try:
        rules = clean_rules((body or {}).get("rules"), set(MARKET_BY_KEY))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    user = _writer(principal, db)
    save_rules(db, rules, user.id)
    db.commit()
    return {"rules": load_rules(db)}


def _table_alerts(db: Session, fx: CecchinoTodayFixture | None, market_key: str) -> dict[str, Any]:
    """Avvisi della Tabella per una partita (09/11/2026): "forma da gol" e partita non editabile. Non bloccano.

    Dal 18/11/2026 il campionato non ammesso non si puo' aggiungere (decisione di Giovanni)."""
    if fx is not None and not league_admitted(fx.country_name, fx.league_name):
        return {"goal_form": None, "goal_alert": False, "editable": False, "not_editable_reason": NOT_ADMITTED_REASON}
    row = row_for(db, int(fx.id)) if fx is not None else None
    if row is None:
        return {"goal_form": None, "goal_alert": False, "editable": True, "not_editable_reason": None}
    form = row.get("goal_form")
    return {
        "goal_form": form,
        "pt_form": row.get("pt_form"),
        "goal_alert": market_key in alert_markets(row),
        "editable": bool(row.get("editable", True)),
        "not_editable_reason": row.get("not_editable_reason"),
    }


def _entry_check(db: Session, fx: CecchinoTodayFixture | None, market_key: str, quota: float) -> dict[str, Any]:
    check = entry_check(load_rules(db), fx, market_key, quota)
    try:
        alerts = _table_alerts(db, fx, market_key)
    except Exception:  # noqa: BLE001 - l'avviso non deve mai impedire di salvare la giocata
        alerts = None
    if alerts:
        check["goal_form"] = alerts["goal_form"]
        check["goal_alert"] = alerts["goal_alert"]
    return check


def _sign_context(db: Session, fx: CecchinoTodayFixture, market_key: str, rules: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[dict[str, Any]]]:
    """Riga della Tabella, segno valutato (Q, stato, motivi) e avvisi della testata (modifica 17).

    Una gara fuori dalla Tabella (es. da Today con meno di 3 gare) si valuta con le quote del mattino e senza R2."""
    try:
        row = row_for(db, int(fx.id))
    except Exception:  # noqa: BLE001 - la valutazione non deve mai impedire di salvare
        row = None
    if row is None:
        ctx = fixture_context(fx, market_key)
        row = {"quotes": _table_quotes(fx), "odds_move": None, "odds_checked_at": _iso(odds_read_at(fx)), "match_type": ctx["match_type"], "blocks": {}}
    evaluation = evaluate_row(rules, row)
    alerts = header_alerts(row)
    return row, sign_of(evaluation, market_key), alerts


def header_alerts(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Avvisi di calendario e motivazione attivi (codice e testo), salvati con la giocata."""
    out = []
    if row.get("close_games"):
        out.append({"code": "ravvicinata", "text": f"{row['close_games']['label']} · {row['close_games']['text']}"})
    end = row.get("season_end") or {}
    if end:
        out.append({"code": end.get("code") or "fine", "text": f"{end.get('label')} · {end.get('text')}"})
        out += [{"code": a["code"], "text": a["text"]} for a in end.get("alerts") or []]
    # 05/12/2026 (correttivi, prompt 1): turnover in ogni giornata
    if row.get("turnover"):
        out.append({"code": "turnover", "text": row["turnover"]["text"]})
    return out


QUOTA_GAP = 0.03


def quota_gap(quota: float | None, q: float | None) -> dict[str, Any] | None:
    """Quota presa diversa da Q oltre il 3% (modifica 8)."""
    if not quota or not q:
        return None
    diff = quota / q - 1
    if abs(diff) <= QUOTA_GAP:
        return None
    n = int(abs(diff) * 100 + 0.5)
    return {"pct": round(diff, 4), "text": f"La quota presa è diversa da quella del tool di {n}%: controlla"}


@router.post("/check")
def check_play(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Avvisi per "Aggiungi al diario" mentre si sceglie segno e quota.

    Dal 26/11/2026 dice anche lo stato del segno (giocabile, da verificare, bloccato, fuori fascia) su Q."""
    body = body or {}
    try:
        fx = db.get(CecchinoTodayFixture, int(body.get("today_fixture_id")))
    except (TypeError, ValueError):
        fx = None
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    market_key = str(body.get("market_key") or "")
    rules = load_rules(db)
    ctx = fixture_context(fx, market_key)
    quota = body.get("quota")
    try:
        quota = float(str(quota).replace(",", ".")) if quota not in (None, "") else None
    except ValueError:
        quota = None
    warnings = quota_warnings(rules, market_key, quota, ctx["quota_cecchino"], ctx["match_type"]) if market_key else []
    sign, alerts = None, []
    if market_key:
        _row, sign, alerts = _sign_context(db, fx, market_key, rules)
    # 03/12/2026: conto delle eccezioni dell'analista (prompt 16) e soglie consigliate (prompt 21), solo avvisi
    exceptions_so_far, advice = None, []
    if principal.user is not None:
        mine = list(db.execute(select(AnalystEntry).where(AnalystEntry.user_id == principal.user.id)).scalars())
        mine_codes = {e.id: entry_codes(e, rules, set()) for e in mine}
        flagged = [e for e in mine if _is_exception(e, mine_codes[e.id])]
        covered = coverage_ids(db, flagged, mine_codes, rules)
        exceptions_so_far = exception_summary([e for e in flagged if e.id not in covered])
        day_count, slot_count = advice_counts(db, principal.user.id, fx.scan_date, fx.kickoff)
        day_limit, slot_limit = int(rules.get("advice_day", 3)), int(rules.get("advice_slot", 2))
        if day_count + 1 > day_limit:
            advice.append(f"{day_count + 1}ª giocata di oggi, soglia consigliata {day_limit}")
        if slot_count + 1 > slot_limit:
            advice.append(f"{slot_count + 1}ª giocata nello stesso orario (entro 15 minuti), soglia consigliata {slot_limit}")
    return {
        **_table_alerts(db, fx, market_key),
        "match_type": ctx["match_type"],
        "quota_cecchino": ctx["quota_cecchino"],
        "warnings": warnings,
        "checklist_warning": None,
        "rule": (rules.get("markets") or {}).get(market_key),
        "sign": sign,
        "state_label": STATE_LABELS.get((sign or {}).get("state", ""), None),
        "quota_gap": quota_gap(quota, (sign or {}).get("q")),
        "alerts": alerts,
        "rules_version": rules_version(rules),
        "exceptions_so_far": exceptions_so_far,
        "advice": advice,
    }


# --- giocate --------------------------------------------------------------------------------------


@router.get("/entries")
def list_entries(
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    cycle_id: int | None = None,
    outcome: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settle_entries(db, user_id=_scope(principal, user_id))
    rows = db.execute(
        _entries_query(principal, user_id=user_id, date_from=date_from, date_to=date_to, cycle_id=cycle_id, outcome=outcome).limit(2000)
    ).scalars().all()
    names = _names(db, {e.user_id for e in rows})
    now = _now()
    # note scritte dall'analista nella Tabella sulla stessa partita (06/11/2026): si vedono nell'elenco
    fixture_ids = {e.today_fixture_id for e in rows if e.today_fixture_id}
    table_notes = (
        {
            (n.user_id, n.today_fixture_id): n.note
            for n in db.execute(select(AnalystMatchNote).where(AnalystMatchNote.today_fixture_id.in_(fixture_ids))).scalars()
            if n.note.strip()
        }
        if fixture_ids
        else {}
    )
    # revisioni dopo la partita (07/11/2026): dell'analista e degli amministratori, con nome e data
    reviews: dict[int, list[AnalystEntryReview]] = {}
    if rows:
        for rv in db.execute(
            select(AnalystEntryReview)
            .where(AnalystEntryReview.entry_id.in_([e.id for e in rows]))
            .order_by(AnalystEntryReview.created_at.asc(), AnalystEntryReview.id.asc())
        ).scalars():
            reviews.setdefault(rv.entry_id, []).append(rv)
    names.update(_names(db, {rv.user_id for rs in reviews.values() for rv in rs} - set(names)))
    me = principal.user.id if principal.user else None
    rules = load_rules(db)
    _fill_rule_checks(db, rows, rules)
    # 03/12/2026: copertura (prompt 19) e fuori perimetro (prompt 13) sulla scheda della giocata
    codes_all = {e.id: entry_codes(e, rules, {t for rv in reviews.get(e.id, []) for t in (rv.tags or [])}) for e in rows}
    covered = coverage_ids(db, [e for e in rows if _is_exception(e, codes_all[e.id])], codes_all, rules)
    # 06/12/2026 (Prompt P): colonna «Progressione» di Giocate, campo aggiunto
    from app.services.analyst.progression_db import entry_fields as progression_fields

    prog = progression_fields(db, list(rows), now)
    # 17/12/2026: progressioni Segni X e X PT (campo aggiunto, solo per le X e le X PT dell'analista con la progressione)
    from app.services.analyst.segni_db import entry_fields as segni_fields

    segni = segni_fields(db, list(rows), now)
    return {
        "entries": [
            {
                **entry_payload(e, user_name=names.get(e.user_id), now=now),
                "table_note": table_notes.get((e.user_id, e.today_fixture_id)),
                "reviews": [_review_payload(rv, names, me) for rv in reviews.get(e.id, []) if rv.text.strip() or rv.held or rv.user_id == me],
                **_rule_fields(e, rules, reviews.get(e.id, [])),
                "coverage": e.id in covered,
                "out_of_perimeter": not league_admitted(e.country_name, e.league_name),
                "progression": prog.get(e.id),
                "segni": segni.get(e.id),
            }
            for e in rows
        ]
    }


def _fill_rule_checks(db: Session, rows: list[AnalystEntry], rules: dict[str, Any]) -> None:
    """Giocate salvate prima delle regole (07/11/2026): il controllo si fa una volta, con la quota salvata."""
    missing = [e for e in rows if e.rule_check_json is None]
    for e in missing:
        fx = db.get(CecchinoTodayFixture, e.today_fixture_id) if e.today_fixture_id else None
        check = entry_check(rules, fx, e.market_key, e.quota)
        qc = (e.tool_json or {}).get("quota_cecchino")
        if qc:  # la quota Cecchino del momento della scelta, se salvata
            check["quota_cecchino"] = qc
            check["warnings"] = quota_warnings(rules, e.market_key, e.quota, qc, check["match_type"])
        check["late"] = True
        e.rule_check_json = check
    if missing:
        db.commit()


def _rule_fields(e: AnalystEntry, rules: dict[str, Any], reviews: list[AnalystEntryReview]) -> dict[str, Any]:
    check = e.rule_check_json or {}
    tags = {t for rv in reviews for t in (rv.tags or [])}
    codes = entry_codes(e, rules, tags)
    warnings = [w for w in (check.get("warnings") or []) if isinstance(w, dict)]
    cl = checklist_warning(rules, e.checklist_json) if uses_checklist(e) else None
    return {
        "match_type": check.get("match_type"),
        "quota_cecchino": check.get("quota_cecchino"),
        "rule_warnings": warnings + ([cl] if cl else []),
        "out_of_rules": _is_exception(e, codes),
        "error_codes": sorted(codes),
        "to_review": e.outcome == "lost" and not any(rv.text.strip() for rv in reviews),
    }


HELD_VALUES = ("si", "no", "in_parte")


def _review_payload(rv: AnalystEntryReview, names: dict[int, str], me: int | None) -> dict[str, Any]:
    updated = rv.updated_at or rv.created_at
    if updated is not None and updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    return {
        "user_id": rv.user_id,
        "user_name": names.get(rv.user_id),
        "text": rv.text,
        "tags": rv.tags or [],
        "held": getattr(rv, "held", None),
        "held_note": getattr(rv, "held_note", None),
        "updated_at": updated.isoformat() if updated else None,
        "mine": rv.user_id == me,
    }


@router.post("/entries/{entry_id}/review")
def save_entry_review(entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Revisione della giocata dopo la partita: la scrivono l'analista e gli amministratori, anche a partita chiusa."""
    entry = _visible_entry(db, principal, entry_id)
    user = _writer(principal, db)
    text = str((body or {}).get("text") or "")[:5000]
    raw_tags = (body or {}).get("tags")
    tags = sorted({str(t) for t in raw_tags if str(t) in MANUAL_TAGS or str(t) in CODE_LABELS}) if isinstance(raw_tags, list) else None
    # correttivi del 04/12/2026 (prompt 11): "Il motivo ha retto?" solo sulle eccezioni, con la nota
    held = str((body or {}).get("held") or "") or None
    if held is not None and held not in HELD_VALUES:
        raise HTTPException(status_code=400, detail="Il motivo ha retto? Scegli sì, no o in parte")
    if held is not None and not entry.is_exception:
        raise HTTPException(status_code=400, detail="«Il motivo ha retto?» vale solo per le giocate salvate come eccezione")
    held_note = " ".join(str((body or {}).get("held_note") or "").split())[:2000] or None
    rv = db.execute(
        select(AnalystEntryReview).where(AnalystEntryReview.entry_id == entry.id, AnalystEntryReview.user_id == user.id)
    ).scalar_one_or_none()
    if rv is None:
        rv = AnalystEntryReview(entry_id=entry.id, user_id=user.id, text=text, tags=tags or None)
        if "held" in (body or {}):
            rv.held, rv.held_note = held, held_note
        db.add(rv)
    else:
        rv.text = text  # svuotata resta come riga vuota: niente si cancella
        if tags is not None:
            rv.tags = tags or None
        if "held" in (body or {}):
            rv.held, rv.held_note = held, held_note
        rv.updated_at = _now()
    db.commit()
    db.refresh(rv)
    return {"entry_id": entry.id, "review": _review_payload(rv, _names(db, {user.id}), user.id)}


def _photo_payload(p: AnalystEntryPhoto) -> dict[str, Any]:
    at = p.created_at if p.created_at is None or p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
    return {
        "id": p.id,
        "caption": p.caption,
        "uploaded_at": at.isoformat() if at else None,
        "after_kickoff": bool(p.after_kickoff),
        "width": p.width,
        "height": p.height,
        "url": f"/api/analyst-journal/entries/{p.entry_id}/photos/{p.id}",
    }


def _photos(db: Session, entry_id: int) -> list[AnalystEntryPhoto]:
    return list(
        db.execute(
            select(AnalystEntryPhoto)
            .where(AnalystEntryPhoto.entry_id == entry_id, AnalystEntryPhoto.removed_at.is_(None))
            .order_by(AnalystEntryPhoto.created_at.asc(), AnalystEntryPhoto.id.asc())
        ).scalars()
    )


@router.get("/entries/{entry_id}")
def get_entry(entry_id: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Una giocata con scheda tecnica, modifiche dopo il salvataggio e foto (anche per la lettura esterna, in GET)."""
    entry = _visible_entry(db, principal, entry_id)
    changes = db.execute(
        select(AnalystEntryChange).where(AnalystEntryChange.entry_id == entry.id).order_by(AnalystEntryChange.created_at.asc(), AnalystEntryChange.id.asc())
    ).scalars().all()
    names = _names(db, {entry.user_id})
    return {
        "entry": entry_payload(entry, user_name=names.get(entry.user_id)),
        "changes": [
            {"field": c.field, "old": c.old_value, "new": c.new_value, "after_kickoff": bool(c.after_kickoff), "at": _iso(c.created_at)}
            for c in changes
        ],
        "photos": [_photo_payload(p) for p in _photos(db, entry.id)],
    }


@router.post("/entries/{entry_id}/photos")
async def upload_photo(
    entry_id: int,
    file: UploadFile = File(...),
    caption: str = Form(""),
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Foto facoltativa della giocata (modifica 18): massimo 5, 5 MB l'una, con la didascalia."""
    entry = _own_entry(db, principal, entry_id)
    text_caption = " ".join(str(caption or "").split())[:200]
    if len(text_caption) < MIN_CAPTION:
        raise HTTPException(status_code=400, detail=f"Scrivi la didascalia della foto (almeno {MIN_CAPTION} caratteri)")
    if len(_photos(db, entry.id)) >= MAX_PHOTOS:
        raise HTTPException(status_code=400, detail=f"Al massimo {MAX_PHOTOS} foto per giocata")
    if (file.content_type or "").lower() not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Formato non ammesso: solo JPG, PNG o WEBP")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail=TOO_BIG)
    try:
        data, width, height = process_photo(raw)
    except PhotoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    photo = AnalystEntryPhoto(
        entry_id=entry.id,
        user_id=principal.user.id,
        caption=text_caption,
        mime="image/jpeg",
        width=width,
        height=height,
        size=len(data),
        data=data,
        after_kickoff=is_locked(entry),
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return {"photo": _photo_payload(photo)}


@router.get("/entries/{entry_id}/photos/{photo_id}")
def get_photo(entry_id: int, photo_id: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> Response:
    entry = _visible_entry(db, principal, entry_id)
    photo = db.get(AnalystEntryPhoto, photo_id)
    if photo is None or photo.entry_id != entry.id or photo.removed_at is not None:
        raise HTTPException(status_code=404, detail="Foto non trovata")
    return Response(content=photo.data, media_type=photo.mime, headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/entries/{entry_id}/photos/{photo_id}")
def remove_photo(entry_id: int, photo_id: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Prima del via una foto si toglie (resta nell'archivio, non si mostra); dopo il via no (modifica 12)."""
    entry = _own_entry(db, principal, entry_id)
    photo = db.get(AnalystEntryPhoto, photo_id)
    if photo is None or photo.entry_id != entry.id or photo.removed_at is not None:
        raise HTTPException(status_code=404, detail="Foto non trovata")
    if is_locked(entry) or photo.after_kickoff:
        raise HTTPException(status_code=400, detail="Dopo il via le foto non si tolgono né si sostituiscono")
    photo.removed_at = _now()
    db.commit()
    return {"removed": photo_id}


@router.get("/field-counts")
def get_field_counts(day: date | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Conteggio voce per voce del Diario di una giornata (correttivi del 04/12/2026, prompt 0): si confronta prima e
    dopo ogni modifica sulla stessa giornata; se una voce scende senza volerlo, la modifica non si pubblica."""
    from app.services.analyst.field_counts import field_counts

    day = day or _rome_today()
    rows = day_rows(db, day)
    rules = load_rules(db)
    evaluations = {r["today_fixture_id"]: evaluate_row(rules, r) for r in rows}
    return {"day": day.isoformat(), "computed_at": _now().isoformat(), "counts": field_counts(rows, evaluations)}


def _kpi_check(db: Session, day: date) -> dict[str, Any]:
    """Segnali KPI del giorno (30/12/2026, punto 1): errore se ci sono partite idonee e nessun segnale salvato."""
    from app.services.analyst.data_health import ERROR, OK
    from app.services.cecchino.cecchino_kpi_signals_catchup import daily_counts

    d = daily_counts(db, day, day)[0]
    bad = bool(d["eligible_fixtures"]) and not d["signals"]
    return {
        "key": "segnali_kpi",
        "label": f"Segnali KPI del giorno: {d['signals']} su {d['eligible_fixtures']} partite",
        "rule": "30/12 punto 1",
        "status": ERROR if bad else OK,
        "count": 1 if bad else 0,
        "total": d["eligible_fixtures"],
        "items": [f"{day:%d/%m/%Y}: {d['eligible_fixtures']} partite idonee, nessun segnale"] if bad else [],
    }


@router.get("/kpi-signals")
def get_kpi_signals(date_from: date | None = None, date_to: date | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Diagnostica dei segnali KPI giorno per giorno (al massimo 92 giorni). Senza date: gli ultimi 31."""
    from datetime import timedelta

    from app.services.cecchino.cecchino_kpi_signals_catchup import daily_counts

    end = date_to or _rome_today()
    start = date_from or end - timedelta(days=30)
    if start > end or (end - start).days > 91:
        raise HTTPException(status_code=400, detail="Periodo non valido (al massimo 92 giorni)")
    days = daily_counts(db, start, end)
    return {"from": start.isoformat(), "to": end.isoformat(), "days": days, "signals": sum(d["signals"] for d in days)}


@router.get("/capital")
def get_capital(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Registro del capitale (30/12/2026, punto 10): l'analista vede il suo, l'amministratore tutti."""
    from app.services.analyst.capital import payload
    from app.services.analyst.progression_db import ensure_month_closes

    now = _now()
    scope = _scope(principal, None)
    settle_entries(db, user_id=scope, now=now)
    ensure_month_closes(db, now)
    return {**payload(db, scope, now), "is_admin": principal.is_admin}


@router.get("/release")
def get_release(principal: Principal = Depends(journal_principal)) -> dict[str, Any]:
    """Controlli di rilascio della versione in uso, con il dettaglio."""
    from app.services.analyst.release_check import current

    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo gli amministratori")
    return current()


def _health_today(db: Session, day: date) -> dict[str, Any]:
    """Salute dei dati; quella di oggi resta come confronto per la prossima versione (controlli di rilascio)."""
    from app.services.analyst.release_check import remember_health

    out = _health(db, day)
    if day == _rome_today():
        try:
            remember_health(db, day.isoformat(), out["checks"])
        except Exception:  # noqa: BLE001
            db.rollback()
    return out


def _health(db: Session, day: date) -> dict[str, Any]:
    from app.services.analyst.data_health import ERROR, TO_CHECK, data_health

    rows = day_rows(db, day)
    rules = load_rules(db)
    evaluations = {r["today_fixture_id"]: evaluate_row(rules, r) for r in rows}
    checks = [*data_health(rows, evaluations), _kpi_check(db, day)]
    return {
        "day": day.isoformat(),
        "computed_at": _now().isoformat(),
        "games": len(rows),
        "errors": sum(1 for c in checks if c["status"] == ERROR),
        "to_check": sum(1 for c in checks if c["status"] == TO_CHECK),
        "checks": checks,
    }


@router.get("/data-health")
def get_data_health(day: date | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Riquadro «Salute dei dati» del Report (risposta 5 di Giovanni, 05/12/2026 sera): i controlli permanenti."""
    return _health_today(db, day or _rome_today())


def _health_token(authorization: str | None = Header(default=None), key: str | None = None) -> None:
    import hmac

    expected = (get_settings().diario_health_token or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Indirizzo non attivo: DIARIO_HEALTH_TOKEN non configurato.")
    given = ((authorization or "").removeprefix("Bearer ").strip() or (key or "").strip())
    if not given or not hmac.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Chiave mancante o errata.")


@router.get("/formats")
def get_formats(principal: Principal = Depends(journal_principal)) -> dict[str, Any]:
    """Tabella dei formati dei campionati in sola lettura (risposta di Giovanni del 18/12): il CF la controlla riga per
    riga; le righe «ancora da controllare» entreranno nei «Dati da verificare» solo dopo il suo controllo."""
    from app.services.analyst.formats import all_formats

    rows = all_formats()
    return {"formats": rows, "total": len(rows), "to_check": sum(1 for r in rows if not r.get("verificato"))}


@router.get("/data-health/guard", dependencies=[Depends(_health_token)])
def get_data_health_guard(day: date | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Lo stesso, in sola lettura per la guardia del mattino del CF (chiave DIARIO_HEALTH_TOKEN, niente login), con la
    tabella dei formati da controllare."""
    from app.services.analyst.formats import all_formats

    return {**_health_today(db, day or _rome_today()), "formats": all_formats()}


@router.get("/answer-stats")
def get_answer_stats(principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Storico delle tre domande di "Prima di salvare" dell'analista (prompt 15): per domanda e risposta."""
    if principal.user is None:
        return {"stats": {}, "min_plays": 5}
    mine = list(db.execute(select(AnalystEntry).where(AnalystEntry.user_id == principal.user.id)).scalars())
    return {"stats": answer_stats(mine), "min_plays": 5}


@router.get("/motivation-exam")
def motivation_exam(start: bool = False, principal: Principal = Depends(journal_principal)) -> dict[str, Any]:
    """Prova storica di "casa motivata" e "ipotesi 2" prima e dopo la regola del 26/11/2026 (in background)."""
    from app.services.analyst.motivation_exam import exam_state

    return exam_state(start=start)  # solo calcolo in memoria sui dati del Lab: non scrive niente


@router.post("/paper")
def paper_blocked(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """L'analista ha scelto un segno bloccato (modifica 11): si salva sulla carta, senza puntata, con il suo esito.

    Se poi lo registra come eccezione, la giocata sulla carta resta collegata e non conta tra le "tolte"."""
    user = _writer(principal, db)
    body = body or {}
    try:
        fx = db.get(CecchinoTodayFixture, int(body.get("today_fixture_id")))
    except (TypeError, ValueError):
        fx = None
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    kickoff = fx.kickoff if fx.kickoff is None or fx.kickoff.tzinfo else fx.kickoff.replace(tzinfo=timezone.utc)
    if kickoff is not None and kickoff <= _now():
        return {"saved": False}
    market_key = str(body.get("market_key") or "")
    if market_key not in MARKET_BY_KEY:
        raise HTTPException(status_code=400, detail="Pronostico non valido")
    _row, sign, alerts = _sign_context(db, fx, market_key, load_rules(db))
    if (sign or {}).get("state") != STATE_BLOCKED:
        return {"saved": False}
    play = record_paper(
        db,
        kind=PAPER_BLOCKED,
        fx=fx,
        market_key=market_key,
        quota=sign.get("q"),
        quota_cecchino=sign.get("quota_cecchino"),
        reasons=[{"code": r["code"], "rule": r.get("rule"), "text": r["text"]} for r in sign.get("reasons") or []],
        alerts=alerts,
        user_id=user.id,
    )
    db.commit()
    return {"saved": True, "id": play.id}


@router.post("/entries")
def create_entry(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = _writer(principal, db)
    body = body or {}
    try:
        fixture_id = int(body.get("today_fixture_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Partita mancante") from None
    fx = db.get(CecchinoTodayFixture, fixture_id)
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    kickoff = fx.kickoff if fx.kickoff is None or fx.kickoff.tzinfo else fx.kickoff.replace(tzinfo=timezone.utc)
    # 06/12/2026 (correzioni, punto 10): a gara iniziata si salva solo come giocata LIVE, fino all'80'
    live = bool(body.get("live"))
    now = _now()
    started = kickoff is not None and kickoff <= now
    if started and not live:
        raise HTTPException(status_code=400, detail="La partita è già iniziata: non si può più aggiungere al diario")
    if live and not started:
        raise HTTPException(status_code=400, detail="La partita non è ancora iniziata: si salva come giocata pre-gara")
    live_state = _live_state_for_save(db, fx, kickoff, now) if live else None
    # 18/11/2026 (Giovanni): i campionati non ammessi restano nel tool ma si tolgono dal Diario e dai pronostici
    if not league_admitted(fx.country_name, fx.league_name):
        raise HTTPException(status_code=400, detail=f"{NOT_ADMITTED_REASON}: {fx.country_name} · {fx.league_name}")
    market_key = str(body.get("market_key") or "")
    market = MARKET_BY_KEY.get(market_key)
    if market is None:
        raise HTTPException(status_code=400, detail="Pronostico non valido")
    source = str(body.get("source") or "today")
    if source not in SOURCES:
        raise HTTPException(status_code=400, detail="Origine non valida")
    if live_state is not None:
        why = live_sign_block(market_key, live_state)
        if why:
            raise HTTPException(status_code=400, detail=why)
    quota = _float(body.get("quota"), "Quota", minimum=1.01)
    if quota is None:
        raise HTTPException(status_code=400, detail="Scrivi la quota live presa su Bet365" if live else "Inserisci la quota presa")
    # quota presa e CLV (09/11/2026): il bookmaker della quota presa e' obbligatorio; in live e' sempre Bet365
    bookmaker = "Bet365" if live else _bookmaker(body.get("bookmaker"))
    if bookmaker is None:
        raise HTTPException(status_code=400, detail="Scrivi il bookmaker della quota presa")
    duplicate = db.execute(
        select(AnalystEntry.id).where(
            AnalystEntry.user_id == user.id,
            AnalystEntry.today_fixture_id == fixture_id,
            AnalystEntry.market_key == market_key,
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Questo pronostico su questa partita è già nel tuo diario")
    cycle_id = body.get("cycle_id")
    if cycle_id:
        cycle = _own_cycle(db, principal, int(cycle_id))
        if cycle.status != CYCLE_OPEN:
            raise HTTPException(status_code=400, detail="La progressione è chiusa")
    # capitolato del 24/11/2026: "cosa potrebbe smentire" (modifica 8), eccezione (modifica 4), scheda tecnica salvata
    # e non modificabile (modifica 12). Dal 16/12/2026 (Parte B) le tre domande (assenze, allenatore, motivazione)
    # escono dal modulo: al loro posto «Notizia dell'ultima ora?», obbligatoria per tutte le giocate, anche live.
    # answers_json resta un dizionario (vuoto): None vorrebbe dire «vecchia checklist» (rules.uses_checklist).
    answers = clean_answers(body.get("answers"))
    risk_note = " ".join(str(body.get("risk_note") or "").split())
    try:
        news_json = news_for_save(db, body.get("news"), user.id, fixture_id, market_key, now)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    # 30/12/2026 (risposta 4 di Giovanni): «cosa potrebbe smentire» e la notizia sono facoltativi
    rules = load_rules(db)
    _row, sign, alerts = _sign_context(db, fx, market_key, rules)
    # ritocchi del 17/12/2026: lo storico mostrato nella scheda (segno pre-gara) e i «dati da verificare» si salvano
    # con la giocata e non si ricalcolano piu'; la conferma «Ho controllato i dati» non blocca mai il salvataggio
    try:
        storico_json = storico_to_save(_storico_safe(db), sign)
    except Exception:  # noqa: BLE001 - lo storico non deve mai impedire di salvare
        logger.warning("storico non salvato per la giocata", exc_info=True)
        storico_json = None
    data_check_json = {**data_check(_row, fx.country_name, fx.league_name), "confirmed": bool(body.get("data_checked"))}
    if live_state is not None:
        sign = _live_sign(rules, _row or {}, sign, market_key, quota, live_state, now)
    state = (sign or {}).get("state")
    exception = bool(body.get("exception"))
    exception_reason = " ".join(str(body.get("exception_reason") or "").split()) or None
    if state in (STATE_BLOCKED, "out"):
        motivo = "; ".join(r["text"] for r in (sign or {}).get("reasons") or []) or "fuori regola"
        if not exception:
            raise HTTPException(status_code=400, detail=f"Segno bloccato ({motivo}): si compra solo con «Compra come eccezione» e il motivo")
        if len(exception_reason or "") < EXCEPTION_MIN:
            raise HTTPException(status_code=400, detail=f"Scrivi il motivo dell'eccezione: senza motivo non si salva (almeno {EXCEPTION_MIN} caratteri)")
    else:
        exception, exception_reason = False, None
    if live_state is not None:
        # in live le regole sono quelle sul prezzo e sui dati del mattino (niente R1, anomalia, valore)
        check = {
            "live": True,
            "match_type": (_row or {}).get("match_type"),
            "quota": quota,
            "warnings": [{"code": r["code"], "text": r["text"]} for r in (sign or {}).get("reasons") or []],
        }
    else:
        check = _entry_check(db, fx, market_key, quota)
    have = {w.get("code") for w in check.get("warnings") or []}
    for reason in (sign or {}).get("reasons") or []:
        if state in (STATE_BLOCKED, "out") and reason["code"] not in have:
            check.setdefault("warnings", []).append({"code": reason["code"], "text": reason["text"]})
    tech = tech_sheet(fx, rules, sign, quota=quota, exception=exception, exception_reason=exception_reason, alerts=alerts)
    live_fields: dict[str, Any] = {}
    if live_state is not None:
        live_info = build_live_json(live_state, now)
        tech["rules_checked"] = list(LIVE_RULES_CHECKED)
        tech["live"] = {
            "minute": live_info["minute"],
            "minute_label": live_info["minute_label"],
            "score": f"{live_info['score_home']}-{live_info['score_away']}",
            "nd": (sign or {}).get("nd"),
            "pre_value": (sign or {}).get("pre_value"),
        }
        # CLV n.d. live: non esiste una quota di chiusura, la chiusura non la legge
        live_fields = {"is_live": True, "live_json": live_info, "closing_status": "nd", "closing_note": "n.d. live"}
    if live_state is None and isinstance(news_json, dict):
        # 20/12/2026 (Giovanni): la quota che conta e' quella riletta al salvataggio per il segno scelto; in live n.d.
        qs = news_quota_now(db, fx, market_key, now)
        news_json = {**news_json, "quota_save": qs.get("quota"), "quota_save_source": qs.get("source"), "quota_save_at": qs.get("at")}
    entry = AnalystEntry(
        user_id=user.id,
        cycle_id=int(cycle_id) if cycle_id else None,
        **fixture_fields(fx),
        source=source,
        market_key=market_key,
        market_label=market["label"],
        quota=quota,
        bookmaker=bookmaker,
        # la quota del tool (book di Today) resta salvata a parte, con l'ora in cui e' stata letta
        quota_tool=_float((kpi_row(fx, market_key) or {}).get("quota_book"), "Quota del tool"),
        quota_tool_at=odds_read_at(fx),
        stake=_float(body.get("stake"), "Puntata", minimum=0.01),
        stake_suggested=_float(body.get("stake_suggested"), "Puntata suggerita"),
        tool_json=tool_snapshot(fx, market_key, body.get("tool") if isinstance(body.get("tool"), dict) else None),
        checklist_json=clean_checklist(body.get("checklist")),
        analysis_note=(str(body.get("analysis_note") or "").strip() or None),
        notes=(str(body.get("notes") or "").strip() or None),
        minutes_spent=int(body["minutes_spent"]) if str(body.get("minutes_spent") or "").isdigit() else None,
        outcome=ENTRY_PENDING,
        # regole di acquisto (07/11/2026); dal 26/11 i segni bloccati entrano solo come eccezione
        rule_check_json=check,
        is_exception=exception,
        exception_reason=exception_reason,
        answers_json=answers,
        risk_note=risk_note or None,
        tech_json=tech,
        news_json=news_json,
        storico_json=storico_json,
        data_check_json=data_check_json,
        tool_version=VERSION,
        **live_fields,
    )
    entry.advice_json = _advice_safe(db, entry, sign, now)
    # progressioni Segni automatiche (20/12/2026): la X e la X PT non prendono la puntata dalla finestra; la fissa
    # la progressione Segni (soldi veri) o resta vuota (carta)
    segni_play = is_segni_market(market_key)
    if segni_play:
        entry.stake = None
        entry.stake_suggested = None
    db.add(entry)
    db.flush()
    if exception:
        link_exception(db, user_id=user.id, today_fixture_id=fixture_id, market_key=market_key, entry_id=entry.id)
    db.commit()
    segni = None
    if segni_play:
        segni = segni_place(db, entry, _now(), _cap_reason(body), user.id)
    db.refresh(entry)
    return {"entry": entry_payload(entry), "segni": segni}


def _advice_safe(db: Session, entry: AnalystEntry, sign: dict[str, Any] | None, now: datetime) -> dict[str, Any] | None:
    """Consigli del tool per la giocata (30/12/2026, punto 12). Non devono mai impedire di salvare."""
    from app.services.analyst.advice import build, tool_prob

    try:
        qc = float((sign or {}).get("quota_cecchino") or 0)
        prob = 100.0 / qc if qc > 1 else tool_prob(entry.tool_json)
        with db.no_autoflush:
            return build(db, entry, prob_pct=prob, now=now)
    except Exception:  # noqa: BLE001
        logger.warning("consigli del tool non calcolati", exc_info=True)
        return None


@router.get("/advice")
def get_advice(
    today_fixture_id: int, market_key: str, quota: float, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Riquadro «Consigli del tool» della finestra di salvataggio. Non scrive nulla."""
    fx = db.get(CecchinoTodayFixture, int(today_fixture_id))
    market = MARKET_BY_KEY.get(market_key)
    if fx is None or market is None or principal.user is None or not quota > 1:
        return {"advice": None}
    _row, sign, _alerts = _sign_context(db, fx, market_key, load_rules(db))
    entry = AnalystEntry(
        user_id=principal.user.id, **fixture_fields(fx), market_key=market_key, market_label=market["label"], quota=quota, outcome=ENTRY_PENDING,
        tool_json=tool_snapshot(fx, market_key, None),
    )
    try:
        return {"advice": _advice_safe(db, entry, sign, _now())}
    finally:
        if entry in db:
            db.expunge(entry)


def _cap_reason(body: dict[str, Any]) -> str | None:
    """Motivo dell'eccezione per la giocata oltre il tetto del giorno (progressione Segni, 20/12/2026)."""
    text = " ".join(str((body or {}).get("cap_reason") or "").split())
    return text or None


def _late_placed_at(text_value: str, kickoff: datetime) -> str | None:
    """«HH:MM» (ora italiana) del giorno della gara -> ISO; vuoto = non indicata."""
    raw = (text_value or "").strip()
    if not raw:
        return None
    try:
        hh, mm = (int(x) for x in raw.replace(".", ":").split(":")[:2])
        from zoneinfo import ZoneInfo

        rome = ZoneInfo("Europe/Rome")
        day = kickoff.astimezone(rome).date()
        return datetime(day.year, day.month, day.day, hh, mm, tzinfo=rome).isoformat()
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Ora della giocata non valida (es. 11:31)") from None


@router.post("/entries/late")
async def create_late_entry(
    user_id: int = Form(...),
    today_fixture_id: int = Form(...),
    market_key: str = Form(...),
    quota: str = Form(...),
    bookmaker: str = Form(...),
    reason: str = Form(...),
    placed_at: str = Form(""),
    progression: str = Form("1"),
    file: UploadFile = File(...),
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Solo un amministratore (06/12/2026): registra a posteriori una giocata presa davvero ma salvata a gara iniziata.
    Motivo e foto della ricevuta obbligatori; entra nella progressione dell'analista (soldi puntati) ma resta fuori
    dal Report e dalle statistiche; CLV n.d."""
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo un amministratore registra una giocata a posteriori")
    analyst = db.get(AppUser, int(user_id))
    if analyst is None or not analyst.is_active:
        raise HTTPException(status_code=404, detail="Analista non trovato")
    fx = db.get(CecchinoTodayFixture, int(today_fixture_id))
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    kickoff = fx.kickoff if fx.kickoff is None or fx.kickoff.tzinfo else fx.kickoff.replace(tzinfo=timezone.utc)
    now = _now()
    if kickoff is None or kickoff > now:
        raise HTTPException(status_code=400, detail="La partita non è ancora iniziata: si salva normalmente dal Diario")
    if not league_admitted(fx.country_name, fx.league_name):
        raise HTTPException(status_code=400, detail=f"{NOT_ADMITTED_REASON}: {fx.country_name} · {fx.league_name}")
    market = MARKET_BY_KEY.get(str(market_key or ""))
    if market is None:
        raise HTTPException(status_code=400, detail="Pronostico non valido")
    q = _float(str(quota or "").replace(",", ".").strip(), "Quota", minimum=1.01)
    if q is None:
        raise HTTPException(status_code=400, detail="Inserisci la quota presa")
    book = _bookmaker(bookmaker)
    if book is None:
        raise HTTPException(status_code=400, detail="Scrivi il bookmaker della quota presa")
    why = " ".join(str(reason or "").split())
    if len(why) < EXCEPTION_MIN:
        raise HTTPException(status_code=400, detail=f"Scrivi il motivo (almeno {EXCEPTION_MIN} caratteri)")
    duplicate = db.execute(
        select(AnalystEntry.id).where(
            AnalystEntry.user_id == analyst.id,
            AnalystEntry.today_fixture_id == fx.id,
            AnalystEntry.market_key == market_key,
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Questo pronostico su questa partita è già nel diario dell'analista")
    if (file.content_type or "").lower() not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Foto della ricevuta: solo JPG, PNG o WEBP")
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail=TOO_BIG)
    try:
        data, width, height = process_photo(raw)
    except PhotoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    who = principal.user.id if principal.user else None
    who_name = (f"{principal.user.first_name} {principal.user.last_name}".strip() if principal.user else "Amministratore")
    late = {
        "reason": why,
        "placed_at": _late_placed_at(placed_at, kickoff),
        "registered_at": now.isoformat(),
        "registered_by": who,
        "registered_by_name": who_name,
    }
    entry = AnalystEntry(
        user_id=analyst.id,
        **fixture_fields(fx),
        source="today",
        market_key=market_key,
        market_label=market["label"],
        quota=q,
        bookmaker=book,
        quota_tool=_float((kpi_row(fx, market_key) or {}).get("quota_book"), "Quota del tool"),
        quota_tool_at=odds_read_at(fx),
        tool_json=tool_snapshot(fx, market_key, None),
        outcome=ENTRY_PENDING,
        rule_check_json={"late": True, "warnings": []},
        is_exception=False,
        exception_reason=None,
        answers_json={},
        risk_note=None,
        tech_json={"late": late, "rules_checked": []},
        closing_status="nd",
        closing_note=LATE_NOTE,
    )
    db.add(entry)
    db.flush()
    db.add(
        AnalystEntryPhoto(
            entry_id=entry.id,
            user_id=who or analyst.id,
            caption=f"Ricevuta · {why}"[:200],
            mime="image/jpeg",
            width=width,
            height=height,
            size=len(data),
            data=data,
            after_kickoff=True,
        )
    )
    db.add(AnalystEntryChange(entry_id=entry.id, user_id=who, field="late", old_value=None, new_value=f"registrata a posteriori: {why}", after_kickoff=True))
    added = False
    segni = None
    if is_segni_market(market_key):
        # 20/12/2026: una X o X PT non entra mai nella progressione del mese; a gara iniziata resta sulla carta
        db.commit()
        segni = segni_place(db, entry, now, None, who)
    elif str(progression or "").strip() not in ("", "0", "false", "no"):
        from app.models.analyst_progression import PROG_CLOSED, AnalystProgression
        from app.services.analyst import progression_db as pdb

        prog = db.execute(
            select(AnalystProgression).where(AnalystProgression.user_id == analyst.id, AnalystProgression.status != PROG_CLOSED)
        ).scalars().first()
        if prog is None:
            db.rollback()
            raise HTTPException(status_code=400, detail="L'analista non ha una progressione aperta: togli «Metti in progressione»")
        chk = pdb.check_entry(db, prog, entry, now)
        if not chk["ok"]:
            failed = chk.get("blocked") or "; ".join(c["reason"] or c["label"] for c in chk["checks"] if not c["ok"])
            db.rollback()
            raise HTTPException(status_code=409, detail=f"Non entra in progressione: {failed}")
        try:
            pdb.add_entry(db, prog, entry, who, now)  # salva anche la giocata (commit)
        except pdb.ProgressionError as exc:
            db.rollback()
            raise HTTPException(status_code=exc.status, detail=exc.detail) from None
        added = True
    db.commit()
    db.refresh(entry)
    return {"entry": entry_payload(entry), "progression": added, "segni": segni}


def _live_state_for_save(db: Session, fx: CecchinoTodayFixture, kickoff: datetime | None, now: datetime) -> dict[str, Any]:
    """Stato live riletto al momento del salvataggio (mai dalla memoria): minuto e risultato li mette il tool."""
    if kickoff is None or now - kickoff > LIVE_WINDOW:
        raise HTTPException(status_code=400, detail="Gara finita: le giocate live si salvano fino all'80'")
    if not fx.provider_fixture_id:
        raise HTTPException(status_code=400, detail="Per questa gara non ci sono dati live")
    try:
        st = fetch_live_state(db, int(fx.provider_fixture_id), now, fresh=True)
    except LiveDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    why = live_save_block(st)
    if why:
        raise HTTPException(status_code=400, detail=why)
    return st


def _live_sign(
    rules: dict[str, Any], row: dict[str, Any], pre: dict[str, Any] | None, market_key: str, quota: float | None, st: dict[str, Any], now: datetime
) -> dict[str, Any]:
    """Segno valutato in live: la quota e' quella live; il valore pre-gara resta solo come riferimento."""
    ls = live_sign_state(rules, market_key, quota, row.get("match_type"), (row.get("blocks") or {}).get("forma_casa"), int(st.get("elapsed") or 0))
    p = pre or {}
    return {
        "key": market_key,
        "label": p.get("label") or (MARKET_BY_KEY.get(market_key) or {}).get("label"),
        "q": quota,
        "q_at": now.isoformat(),
        "q_source": "live",
        "quota_cecchino": p.get("quota_cecchino"),
        "value": None,
        "pre_value": p.get("value"),
        **ls,
    }


@router.get("/live/{today_fixture_id}")
def live_state_route(
    today_fixture_id: int,
    market_key: str | None = None,
    quota: float | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Stato live della gara per «+ Salva giocata live» (06/12/2026, punto 10): minuto, risultato, se si puo' salvare,
    quali segni no (primo tempo dopo il 45', gia' decisi) e, con market_key e quota, lo stato del segno in live.
    La gara si rilegge al massimo una volta al minuto (memoria condivisa)."""
    fx = db.get(CecchinoTodayFixture, today_fixture_id)
    if fx is None:
        raise HTTPException(status_code=404, detail="Partita non trovata")
    now = _now()
    kickoff = fx.kickoff if fx.kickoff is None or fx.kickoff.tzinfo else fx.kickoff.replace(tzinfo=timezone.utc)
    base = {"today_fixture_id": today_fixture_id, "max_minute": LIVE_MAX_MINUTE}
    if kickoff is None or kickoff > now:
        return {**base, "can_save": False, "reason": "La gara non è ancora iniziata", "status": "NS"}
    if now - kickoff > LIVE_WINDOW:
        return {**base, "can_save": False, "reason": "Gara finita", "status": "FT"}
    if not fx.provider_fixture_id:
        return {**base, "can_save": False, "reason": "Per questa gara non ci sono dati live", "status": None}
    try:
        st = fetch_live_state(db, int(fx.provider_fixture_id), now)
    except LiveDataError as exc:
        return {**base, "can_save": False, "reason": str(exc), "status": None}
    why = live_save_block(st)
    rules = load_rules(db)
    row, _sign, _alerts = _sign_context(db, fx, market_key or "HOME", rules)
    pre = {s["key"]: s for s in evaluate_row(rules, row or {}).get("signs") or []}
    signs = []
    for q in (row or {}).get("quotes") or []:
        blocked = live_sign_block(q["key"], st)
        signs.append(
            {
                "key": q["key"],
                "label": q["label"],
                "group": (pre.get(q["key"]) or {}).get("group"),
                "savable": blocked is None,
                "why_not": blocked,
                "pre_value": (pre.get(q["key"]) or {}).get("value"),
            }
        )
    out = {
        **base,
        "can_save": why is None,
        "reason": why,
        "status": st["status"],
        "elapsed": st["elapsed"],
        "minute": st["minute"],
        "minute_label": st["minute_label"],
        "score_home": st["score_home"],
        "score_away": st["score_away"],
        "fetched_at": st["fetched_at"],
        "signs": signs,
        "sign": None,
    }
    if market_key:
        out["sign"] = _live_sign(rules, row or {}, pre.get(market_key), market_key, quota, st, now)
        out["sign"]["why_not"] = live_sign_block(market_key, st)
    return out


@router.post("/entries/{entry_id}/live-review")
def live_review(entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Solo un amministratore: conferma una giocata live «da verificare» (entra nel Report) o la annulla con il motivo
    (resta nel Diario segnata, fuori dal Report; mai cancellata)."""
    if not principal.is_admin:
        raise HTTPException(status_code=403, detail="Solo un amministratore conferma o annulla una giocata live")
    entry = db.get(AnalystEntry, entry_id)
    if entry is None or not entry.is_live:
        raise HTTPException(status_code=404, detail="Giocata live non trovata")
    body = body or {}
    action = str(body.get("action") or "")
    reason = " ".join(str(body.get("reason") or "").split())
    info = dict(entry.live_json or {})
    who = principal.user.id if principal.user else None
    now = _now()
    if info.get("annulled"):
        raise HTTPException(status_code=400, detail="La giocata live è già annullata")
    if action == "conferma":
        if info.get("check") != LIVE_CHECK_TO_VERIFY:
            raise HTTPException(status_code=400, detail="La giocata live non è da verificare")
        info.update({"check": LIVE_CHECK_OK, "confirmed_by": who, "confirmed_at": now.isoformat(), "confirm_note": reason or None})
        old, new = LIVE_CHECK_TO_VERIFY, "confermata"
    elif action == "annulla":
        if len(reason) < EXCEPTION_MIN:
            raise HTTPException(status_code=400, detail=f"Scrivi il motivo dell'annullamento (almeno {EXCEPTION_MIN} caratteri)")
        info.update({"annulled": True, "annulled_by": who, "annulled_at": now.isoformat(), "annul_reason": reason})
        old, new = info.get("check") or LIVE_CHECK_OK, f"annullata: {reason}"
    else:
        raise HTTPException(status_code=400, detail="Azione non valida")
    entry.live_json = info
    db.add(AnalystEntryChange(entry_id=entry.id, user_id=who, field="live", old_value=old, new_value=new, after_kickoff=True))
    db.commit()
    return {"entry": entry_payload(entry)}


def tech_sheet(
    fx: CecchinoTodayFixture,
    rules: dict[str, Any],
    sign: dict[str, Any] | None,
    *,
    quota: float,
    exception: bool,
    exception_reason: str | None,
    alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Scheda tecnica della giocata (modifica 12): si salva da sola e non si modifica piu'."""
    from app.services.cecchino.cecchino_constants import CECCHINO_1X2_VERSION

    s = sign or {}
    checked = ["fasce del sito"]
    if rules.get("under_no_squilibrio", True):
        checked.append("squilibrio: niente Under")
    if rules.get("r1_block", True):
        checked.append(f"R1 {int(rules.get('r1_pct', 10))}%")
    if rules.get("r2_home_block"):
        checked.append("R2 casa")
    if rules.get("r2_pt_block", True):
        checked.append("R2 PT")
    violated = [r for r in s.get("reasons") or [] if s.get("state") in (STATE_BLOCKED, "out")]
    return {
        "saved_at": _now().isoformat(),
        "quota": quota,
        "q": s.get("q"),
        "q_at": s.get("q_at"),
        "q_source": s.get("q_source"),
        "quota_cecchino": s.get("quota_cecchino"),
        "value": s.get("value"),
        "state": s.get("state"),
        "cecchino_version": CECCHINO_1X2_VERSION,
        "kpi_version": (fx.kpi_panel_json or {}).get("version") if isinstance(fx.kpi_panel_json, dict) else None,
        "rules_version": rules_version(rules),
        "rules_checked": checked,
        "violated": [r["code"] for r in violated],
        "violated_text": [r["text"] for r in violated],
        "notes": [n["text"] for n in s.get("notes") or []],
        "exception": exception,
        "exception_reason": exception_reason,
        "alerts": alerts,
    }


_TRACKED = (
    "market_key", "quota", "bookmaker", "stake", "stake_suggested", "cycle_id", "checklist_json", "analysis_note", "notes",
    "minutes_spent", "answers_json", "risk_note",
)


def _snapshot(entry: AnalystEntry) -> dict[str, str | None]:
    import json as _json

    out: dict[str, str | None] = {}
    for f in _TRACKED:
        v = getattr(entry, f, None)
        out[f] = None if v is None or v == {} else (_json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else str(v))
    return out


@router.patch("/entries/{entry_id}")
def update_entry(entry_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    entry = _own_entry(db, principal, entry_id)
    body = body or {}
    locked = is_locked(entry)
    before = _snapshot(entry)
    if "answers" in body or "risk_note" in body:
        if locked:
            raise HTTPException(status_code=400, detail="La partita è iniziata: si possono cambiare solo le note")
        if "answers" in body:
            answers = clean_answers(body.get("answers"))
            if len(answers) < len(ANSWER_KEYS):
                raise HTTPException(status_code=400, detail="Rispondi alle tre domande (sì, no o non verificato)")
            entry.answers_json = answers
        if "risk_note" in body:
            risk = " ".join(str(body.get("risk_note") or "").split())
            entry.risk_note = risk or None
    if "notes" in body:
        entry.notes = str(body.get("notes") or "").strip() or None
    if "minutes_spent" in body:
        raw = body.get("minutes_spent")
        entry.minutes_spent = int(raw) if str(raw or "").isdigit() else None
    pre_match = {"market_key", "quota", "bookmaker", "stake", "cycle_id", "checklist", "analysis_note", "stake_suggested"} & set(body)
    if pre_match and locked:
        raise HTTPException(status_code=400, detail="La partita è iniziata: si possono cambiare solo le note")
    if "market_key" in body:
        market = MARKET_BY_KEY.get(str(body["market_key"]))
        if market is None:
            raise HTTPException(status_code=400, detail="Pronostico non valido")
        if market["key"] != entry.market_key and _in_combo(db, entry.id):
            raise HTTPException(status_code=409, detail="La giocata è in una doppia della progressione: prima togli la doppia")
        if market["key"] != entry.market_key:
            # segno cambiato: la chiusura gia' letta non vale piu', il giro la rilegge
            entry.closing_quota = entry.closing_bookmaker = entry.closing_at = entry.closing_status = entry.closing_note = None
            entry.clv = entry.clv_ratio = entry.closing_prob = None
            fx_now = db.get(CecchinoTodayFixture, entry.today_fixture_id) if entry.today_fixture_id else None
            entry.quota_tool = _float((kpi_row(fx_now, market["key"]) or {}).get("quota_book"), "Quota del tool") if fx_now else None
        entry.market_key, entry.market_label = market["key"], market["label"]
    if "bookmaker" in body:
        bookmaker = _bookmaker(body.get("bookmaker"))
        if bookmaker is None:
            raise HTTPException(status_code=400, detail="Scrivi il bookmaker della quota presa")
        entry.bookmaker = bookmaker
    if "quota" in body:
        quota = _float(body["quota"], "Quota", minimum=1.01)
        if quota is None:
            raise HTTPException(status_code=400, detail="Inserisci la quota")
        entry.quota = quota
        refresh_clv(entry)
    if "stake" in body and not _in_register(db, entry.id):
        # 30/12/2026 (punto 3): la puntata di una giocata in progressione e' quella del registro e non si cambia da qui
        entry.stake = _float(body["stake"], "Puntata", minimum=0.01)
    if "stake_suggested" in body:
        entry.stake_suggested = _float(body["stake_suggested"], "Puntata suggerita")
    if "cycle_id" in body:
        cycle_id = body.get("cycle_id")
        if cycle_id:
            cycle = _own_cycle(db, principal, int(cycle_id))
            if cycle.status != CYCLE_OPEN:
                raise HTTPException(status_code=400, detail="La progressione è chiusa")
        entry.cycle_id = int(cycle_id) if cycle_id else None
    if "checklist" in body:
        entry.checklist_json = clean_checklist(body.get("checklist"))
    if "analysis_note" in body:
        entry.analysis_note = str(body.get("analysis_note") or "").strip() or None
    if {"market_key", "quota"} & set(body):
        fx = db.get(CecchinoTodayFixture, entry.today_fixture_id) if entry.today_fixture_id else None
        if "market_key" in body and fx is not None and not uses_checklist(entry):
            # segno cambiato: lo stato si ricontrolla (un segno bloccato resta possibile solo come eccezione)
            _row, sign, _alerts = _sign_context(db, fx, entry.market_key, load_rules(db))
            if (sign or {}).get("state") in (STATE_BLOCKED, "out") and not entry.is_exception:
                raise HTTPException(status_code=400, detail="Il nuovo segno è bloccato: si registra solo come eccezione, con una nuova giocata")
        entry.rule_check_json = _entry_check(db, fx, entry.market_key, entry.quota)
    # modifica 12 (24/11/2026): ogni modifica lascia traccia, con ora e campo (la scheda tecnica resta com'era)
    after = _snapshot(entry)
    user_id = principal.user.id if principal.user else None
    for field in _TRACKED:
        if before[field] != after[field]:
            db.add(
                AnalystEntryChange(
                    entry_id=entry.id, user_id=user_id, field=field, old_value=before[field], new_value=after[field], after_kickoff=locked
                )
            )
    db.commit()
    return {"entry": entry_payload(entry)}


def _in_register(db: Session, entry_id: int) -> bool:
    """Giocata con una riga vera nel registro (progressione o Segni)."""
    from app.models.analyst_progression import AnalystProgressionEntry
    from app.models.analyst_segni import AnalystSegniEntry
    from app.services.analyst.cassa_unica import enabled

    if db.execute(select(AnalystProgressionEntry.id).where(AnalystProgressionEntry.active_key == entry_id)).first() is not None:
        return True
    return enabled(db) and db.execute(select(AnalystSegniEntry.id).where(AnalystSegniEntry.active_key == entry_id)).first() is not None


def _in_combo(db: Session, entry_id: int) -> bool:
    """Gamba di una schedina in progressione (12/12/2026): il segno della schedina e' quello dell'acquisto."""
    from app.services.analyst.progression_combo import active_combos, leg_ids

    return any(entry_id in leg_ids(pe) for pe in active_combos(db))


@router.delete("/entries/{entry_id}")
def delete_entry(entry_id: int, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Solo prima del calcio d'inizio (per correggere un errore): dopo, la giocata resta nello storico."""
    entry = _own_entry(db, principal, entry_id)
    if is_locked(entry):
        raise HTTPException(status_code=400, detail="La partita è iniziata: la giocata resta nel diario")
    if _in_combo(db, entry.id):
        raise HTTPException(status_code=409, detail="La giocata è in una doppia della progressione: prima togli la doppia")
    db.delete(entry)
    db.commit()
    return {"deleted": entry_id}


# --- progressioni ---------------------------------------------------------------------------------


@router.get("/cycles")
def list_cycles(
    user_id: int | None = None,
    status: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    scope = _scope(principal, user_id)
    settle_entries(db, user_id=scope)
    q = select(AnalystCycle).order_by(AnalystCycle.status.asc(), AnalystCycle.created_at.desc())
    if scope is not None:
        q = q.where(AnalystCycle.user_id == scope)
    if status:
        q = q.where(AnalystCycle.status == status)
    cycles = db.execute(q).scalars().all()
    names = _names(db, {c.user_id for c in cycles})
    return {"cycles": [{**cycle_payload(db, c), "user_name": names.get(c.user_id)} for c in cycles]}


@router.get("/cycles/{cycle_id}")
def get_cycle(cycle_id: int, quota: float | None = None, principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    cycle = _visible_cycle(db, principal, cycle_id)
    settle_entries(db, user_id=cycle.user_id)
    return {"cycle": cycle_payload(db, cycle, quota=quota), "entries": [entry_payload(e) for e in cycle_entries(db, cycle)]}


@router.post("/cycles")
def create_cycle(body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    user = _writer(principal, db)
    body = body or {}
    method = str(body.get("method") or "")
    if method not in METHODS:
        raise HTTPException(status_code=400, detail="Metodo non valido")
    try:
        settings = normalize_settings(method, body.get("settings") if isinstance(body.get("settings"), dict) else {})
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    name = str(body.get("name") or "").strip()[:120] or f"{METHOD_LABELS[method]} {date.today().strftime('%d/%m/%Y')}"
    cycle = AnalystCycle(user_id=user.id, name=name, method=method, settings_json=settings, status=CYCLE_OPEN, notes=(str(body.get("notes") or "").strip() or None))
    db.add(cycle)
    db.commit()
    db.refresh(cycle)
    return {"cycle": cycle_payload(db, cycle)}


@router.patch("/cycles/{cycle_id}")
def update_cycle(cycle_id: int, body: dict[str, Any], principal: Principal = Depends(journal_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    cycle = _own_cycle(db, principal, cycle_id)
    body = body or {}
    if "name" in body:
        cycle.name = str(body.get("name") or "").strip()[:120] or cycle.name
    if "notes" in body:
        cycle.notes = str(body.get("notes") or "").strip() or None
    if "settings" in body:
        if any(e.outcome != ENTRY_PENDING for e in cycle_entries(db, cycle)):
            raise HTTPException(status_code=400, detail="Le impostazioni non si cambiano dopo la prima giocata chiusa")
        try:
            cycle.settings_json = normalize_settings(cycle.method, body.get("settings") or {})
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
    if "status" in body:
        status = str(body.get("status"))
        if status not in (CYCLE_OPEN, CYCLE_CLOSED):
            raise HTTPException(status_code=400, detail="Stato non valido")
        cycle.status = status
        cycle.closed_at = _now() if status == CYCLE_CLOSED else None
    db.commit()
    return {"cycle": cycle_payload(db, cycle)}


# --- report ed esportazione -----------------------------------------------------------------------


@router.get("/reports")
def reports(
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    rule: str | None = None,
    alert: str | None = None,
    kind: str | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settle_entries(db, user_id=_scope(principal, user_id))
    rows = list(
        db.execute(
            _entries_query(principal, user_id=user_id, date_from=date_from, date_to=date_to, cycle_id=None, outcome=None)
        ).scalars().all()
    )
    # 06/12/2026 (punto 10): le giocate live «da verificare» o annullate restano fuori; filtro pre-gara / live / tutte
    all_live = [e for e in rows if e.is_live]
    rows = [e for e in rows if live_in_report(e)]
    if kind == "pre":
        rows = [e for e in rows if not e.is_live]
    elif kind == "live":
        rows = [e for e in rows if e.is_live]
    rules = load_rules(db)
    _fill_rule_checks(db, rows, rules)
    tags: dict[int, set[str]] = {}
    if rows:
        for rv in db.execute(select(AnalystEntryReview).where(AnalystEntryReview.entry_id.in_([e.id for e in rows]))).scalars():
            tags.setdefault(rv.entry_id, set()).update(rv.tags or [])
    codes = {e.id: entry_codes(e, rules, tags.get(e.id)) for e in rows}
    perimeter_ids = {e.id for e in rows if not league_admitted(e.country_name, e.league_name)}
    inside_ids = {e.id for e in rows if e.id not in perimeter_ids and not _is_exception(e, codes.get(e.id, set()))}
    out = build_report(
        rows,
        codes=codes,
        code_labels={**CODE_LABELS, **MANUAL_TAGS},
        quota_codes=set(QUOTA_CODES),
        inside_ids=inside_ids,
        perimeter_ids=perimeter_ids,
        money=_progression_money(db, rows),
    )
    try:
        settle_paper(db)
    except Exception:  # noqa: BLE001 - il resoconto si mostra anche se la chiusura sulla carta non riesce
        db.rollback()
    # il valore delle regole e le ipotesi restano sul pre-gara: le giocate live non si mescolano
    out["rule_value"] = rule_value(
        db, [e for e in rows if not e.is_live], codes, scope=_scope(principal, user_id), date_from=date_from, date_to=date_to, rule=rule, alert=alert
    )
    # 16-17/12/2026 (Capitolo 2 e risposta 4): sotto 1,45 / da 1,45 in su per analista, e quota presa contro Bet365
    from app.services.analyst.advice import add_corrected, table as fair_table
    from app.services.analyst.report_16dic import book_compare, news_rows, quota_145
    from app.services.analyst.report_30dic import combo_rows, paper_segni_rows, shared_rows

    who = _names(db, {e.user_id for e in rows})
    out["quota_145"] = quota_145(rows, _progression_money(db, rows), who)
    out["book_compare"] = book_compare(rows, who)
    # 30/12/2026 (Word unico): doppie, Segni in prova, gare in comune e probabilita' corretta per fascia
    scope = _scope(principal, user_id)
    out["doppie"] = combo_rows(db, scope, date_from, date_to)
    out["segni_prova"] = paper_segni_rows(db, scope, date_from, date_to)
    out["shared"] = shared_rows(db, scope, date_from, date_to)
    add_corrected(out["prob_bands"], rows, fair_table(db))
    # 16/12/2026 (Parte B): conto mensile per risposta alla domanda «Notizia dell'ultima ora?»
    out["news"] = news_rows(rows, _progression_money(db, rows), who)
    # 20/12/2026: X e X PT nella progressione del mese dopo la regola del 17/12 (restano, segnate «fuori regola»)
    from app.services.analyst.segni_auto import out_of_rule_rows

    out["segni_out_of_rule"] = out_of_rule_rows(db, rows)
    # ritocchi del 17/12/2026 (ritocco 2): per mercato e fascia di quota. A = giocate degli analisti (stesso filtro del
    # termometro), B = tutta la tabella del Diario nel periodo (il mercato, mai mescolato alle giocate)
    from app.services.analyst.storico import table_a, table_b

    out["market_bands"] = {"a": table_a(rows), "b": table_b(db, date_from, date_to)}
    out["live"] = {
        "kind": kind if kind in ("pre", "live") else "tutte",
        "entries": len(all_live),
        "to_verify": sum(1 for e in all_live if (e.live_json or {}).get("check") == LIVE_CHECK_TO_VERIFY and not (e.live_json or {}).get("annulled")),
        "annulled": sum(1 for e in all_live if (e.live_json or {}).get("annulled")),
    }
    return out


def _progression_money(db: Session, rows: list[AnalystEntry]) -> dict[int, tuple[float, float]]:
    """06/12/2026 (correzioni, punto 4): le giocate in progressione portano nel Report la loro puntata in euro."""
    from app.models.analyst_progression import AnalystProgressionEntry
    from app.services.analyst.journal import progression_money

    if not rows:
        return {}
    by_id = {e.id: e for e in rows}
    out: dict[int, tuple[float, float]] = {}
    for pe in db.execute(select(AnalystProgressionEntry).where(AnalystProgressionEntry.active_key.in_(list(by_id)))).scalars():
        e = by_id.get(int(pe.entry_id))
        if e is not None and pe.stake:
            out[e.id] = progression_money(e, pe.stake, pe.profit, pe.quota)
    # 17/12/2026: le giocate nelle progressioni Segni X e X PT portano la loro puntata (una giocata sta in una sola)
    from app.models.analyst_segni import AnalystSegniEntry

    # 30/12/2026: le Segni in prova non portano euro nei conti veri (hanno le loro righe, segni_prova)
    for se in db.execute(select(AnalystSegniEntry).where(AnalystSegniEntry.active_key.in_(list(by_id)), AnalystSegniEntry.mode == "reale")).scalars():
        e = by_id.get(int(se.entry_id))
        if e is not None and se.stake and e.id not in out:
            out[e.id] = progression_money(e, se.stake, se.profit, se.quota)
    return out


RULE_FILTERS = {
    "R1": {"r1"},
    "R2": {"r2_casa", "r2_pt"},
    "sito": {"sotto_minimo", "sopra_massimo", "segno_da_evitare", "under_squilibrio"},
    "anomalia": {"anomalia"},
}
ALERT_FILTERS = {
    "ravvicinata": "gara ravvicinata",
    "p27": "P27 · posizione decisa",
    "p27_senza": "P27 · senza obiettivi",
    "senza_motivazioni": "gara senza motivazioni",
    "turnover": "turnover",
    "ipotesi_2": "ipotesi 2",
    "casa_motivata": "casa motivata",
}


EXCEPTION_ROWS = (
    ("fascia", "eccezioni fascia", {"sotto_minimo", "sopra_massimo"}),
    ("r1", "eccezioni R1", {"r1"}),
    ("anomalia", "eccezioni anomalia", {"anomalia"}),
    ("segno_da_evitare", "eccezioni segno da evitare", {"segno_da_evitare"}),
    ("under_squilibrio", "eccezioni Under in squilibrio", {"under_squilibrio"}),
    ("r2_pt", "eccezioni R2 PT", {"r2_pt"}),
    ("r2_casa", "eccezioni R2 casa", {"r2_casa"}),
)
HYPOTHESIS_FROM = date(2026, 11, 26)
HYPOTHESIS_TARGET = 100


def _is_exception(e: AnalystEntry, codes: set[str]) -> bool:
    if getattr(e, "is_exception", None) is not None and not uses_checklist(e):
        return bool(e.is_exception)
    return bool(codes & set(QUOTA_CODES))  # giocate di prima: "fuori regola" = eccezione


def rule_value(
    db: Session,
    rows: list[AnalystEntry],
    codes: dict[int, set[str]],
    *,
    scope: int | None,
    date_from: date | None,
    date_to: date | None,
    rule: str | None,
    alert: str | None,
) -> dict[str, Any]:
    """Quanto vale ogni regola (modifica 11): dentro le regole, eccezioni, tolte dalle regole (sulla carta)."""
    want_rule = RULE_FILTERS.get(rule or "")
    want_alert = alert if alert in ALERT_FILTERS else None

    def alerts_of(e: AnalystEntry) -> set[str]:
        return {str(a.get("code")) for a in ((getattr(e, "tech_json", None) or {}).get("alerts") or []) if isinstance(a, dict)}

    # 26/11/2026 (Giovanni): i due casi di P27 su due righe separate, su tutte le giocate vere del periodo
    alert_rows = [
        {"key": code, "label": ALERT_FILTERS[code], **group_summary([e for e in rows if code in alerts_of(e)])} for code in ("p27", "p27_senza")
    ]
    # ipotesi 2: per il verdetto contano solo le gare sulla carta da oggi in poi (dal 26/11/2026), a 100 gare
    hypothesis_all = paper_plays(db, kind=PAPER_HYPOTHESIS_2, user_id=None, date_from=HYPOTHESIS_FROM, date_to=None)
    # 03/12/2026 (prompt 13): i campionati fuori perimetro in una riga a parte; (prompt 19) la copertura separata
    # dalle eccezioni; (prompt 21) la riga informativa "oltre la soglia consigliata", che non sposta nessuna giocata
    perimeter = [e for e in rows if not league_admitted(e.country_name, e.league_name)]
    in_scope = [e for e in rows if league_admitted(e.country_name, e.league_name)]
    flagged = [e for e in in_scope if _is_exception(e, codes.get(e.id, set()))]
    rules_now = load_rules(db)
    covered = coverage_ids(db, flagged, codes, rules_now)
    beyond = advice_beyond(rows, day_limit=int(rules_now.get("advice_day", 3)), slot_limit=int(rules_now.get("advice_slot", 2)))
    inside = [e for e in in_scope if not _is_exception(e, codes.get(e.id, set()))]
    exceptions = [e for e in flagged if e.id not in covered]
    coverage = [e for e in flagged if e.id in covered]
    over_advice = [e for e in rows if e.id in beyond]
    removed = paper_plays(db, kind=PAPER_BLOCKED, user_id=scope, date_from=date_from, date_to=date_to)
    hypothesis = paper_plays(db, kind=PAPER_HYPOTHESIS_2, user_id=None, date_from=date_from, date_to=date_to)
    if want_rule:
        exceptions = [e for e in exceptions if codes.get(e.id, set()) & want_rule]
        removed = [p for p in removed if paper_codes(p)[0] & want_rule]
        coverage = [e for e in coverage if codes.get(e.id, set()) & want_rule]
    if want_alert:
        inside = [e for e in inside if want_alert in alerts_of(e)]
        exceptions = [e for e in exceptions if want_alert in alerts_of(e)]
        coverage = [e for e in coverage if want_alert in alerts_of(e)]
        removed = [p for p in removed if want_alert in paper_codes(p)[1]]
    # 05/12/2026 (correttivi del 04/12, prompt 11): una riga per ogni codice di blocco delle eccezioni, con il CLV
    exception_rows = [
        {"key": key, "label": label, **group_summary([e for e in exceptions if codes.get(e.id, set()) & want])}
        for key, label, want in EXCEPTION_ROWS
    ]
    groups = [
        {"key": "dentro", "label": "dentro le regole", **group_summary(inside)},
        {"key": "eccezioni", "label": "eccezioni (fuori regola)", **group_summary(exceptions)},
        {"key": "copertura", "label": "copertura", **group_summary(coverage)},
        {"key": "tolte", "label": "tolte dalle regole (sulla carta)", **group_summary(removed)},
        {"key": "perimetro", "label": "fuori perimetro", **group_summary(perimeter)},
    ]
    return {
        "groups": groups,
        "exception_rows": exception_rows,
        "hypothesis": {"key": "ipotesi_2", "label": "ipotesi 2 · casa senza obiettivi, ospite in lotta (sulla carta)", **group_summary(hypothesis)},
        "hypothesis_verdict": {"from": HYPOTHESIS_FROM.isoformat(), "target": HYPOTHESIS_TARGET, **group_summary(hypothesis_all)},
        "alert_rows": alert_rows,
        "advice_row": {"key": "oltre_soglia", "label": "oltre la soglia consigliata (solo informazione)", **group_summary(over_advice)},
        # ritocchi del 17/12/2026 (ritocco 3): giocate salvate con «dati da verificare» (solo quelle dal 18/12)
        "data_row": {"key": "dati_da_verificare", "label": "con dati da verificare", **group_summary([e for e in rows if ((getattr(e, "data_check_json", None) or {}).get("flag"))])},
        "rule": rule if want_rule else None,
        "alert": want_alert,
        "rule_filters": list(RULE_FILTERS),
        "alert_filters": ALERT_FILTERS,
    }


_OUTCOME_XLS = {"won": "VINTA", "lost": "PERSA", "void": "NULLA", "pending": ""}


def _closing_label(e: AnalystEntry) -> str | None:
    if e.closing_status == "nd":
        return "n.d."
    if not e.closing_bookmaker:
        return None
    return e.closing_bookmaker + (" (recuperata)" if e.closing_note and "recuperata" in e.closing_note else "")


def _capitolato_cells(e: AnalystEntry) -> list[Any]:
    tech = e.tech_json or {}
    answers = e.answers_json or {}
    q_at = tech.get("q_at")
    try:
        from zoneinfo import ZoneInfo

        q_at_text = datetime.fromisoformat(q_at).astimezone(ZoneInfo("Europe/Rome")).strftime("%d/%m %H:%M") if q_at else None
    except ValueError:
        q_at_text = None
    return [
        ("SÌ" if e.is_exception else "NO") if e.is_exception is not None else None,
        e.exception_reason,
        tech.get("q"),
        q_at_text,
        tech.get("cecchino_version"),
        tech.get("rules_version"),
        " · ".join(tech.get("violated_text") or []) or None,
        " · ".join(a.get("text", "") for a in tech.get("alerts") or []) or None,
        *[ANSWER_VALUES.get(answers.get(a["key"], ""), None) for a in ANSWER_KEYS],
        e.risk_note,
    ]


NEWS_HEADERS = [
    "NOTIZIA DELL'ULTIMA ORA", "TESTO NOTIZIA", "PROPOSTA DEL TOOL", "PROPOSTA CAMBIATA", "ORA CERCA NOTIZIE",
    "QUOTA AL CLIC", "FORMAZIONI USCITE AL CLIC", "ABITUALI MANCANTI", "STATO RIQUADRI A/B/C", "VERSIONE NOTIZIA",
    # 20/12/2026: quota riletta al salvataggio (quella che conta) e dove e' finita una X o X PT
    "QUOTA AL SALVATAGGIO", "PROGRESSIONE SEGNI",
]


def _news_cells(e: AnalystEntry) -> list[Any]:
    """Colonne della notizia dell'ultima ora (Parte B del 16/12/2026); vuote per le giocate salvate prima."""
    n = getattr(e, "news_json", None) or {}
    if not n:
        return [None] * len(NEWS_HEADERS)
    s = n.get("search") or {}
    prop = n.get("proposal") or {}
    at_text = None
    if s.get("at"):
        try:
            from zoneinfo import ZoneInfo

            at_text = datetime.fromisoformat(s["at"]).astimezone(ZoneInfo("Europe/Rome")).strftime("%d/%m %H:%M")
        except ValueError:
            at_text = None
    missing = " · ".join(
        f"{side}: {m.get('missing_count', 0)}" + (" (portiere)" if m.get("keeper_missing") else "") for side, m in (s.get("missing") or {}).items()
    )
    panels = s.get("panels") or {}
    return [
        n.get("label"),
        n.get("text") or None,
        (NEWS_LABELS.get(prop.get("answer"), prop.get("answer")) + (f" · {prop['text']}" if prop.get("text") else "")) if prop else None,
        ("SÌ" if n.get("changed") else "NO") if prop else None,
        at_text,
        s.get("quota"),
        ("SÌ" if s.get("lineups_out") else "NO") if s else None,
        missing or None,
        " / ".join(str(panels.get(k) or "-") for k in ("A", "B", "C")) if panels else None,
        n.get("version"),
        n.get("quota_save"),
        _segni_cell(e),
    ]


def _segni_cell(e: AnalystEntry) -> str | None:
    sj = getattr(e, "segni_json", None) or {}
    if not sj:
        return None
    if sj.get("dest") == "segni":
        return f"{sj.get('title')} · {sj.get('mode')}" + (f" · {sj['stake']} €" if sj.get("stake") else "")
    return f"carta · {sj.get('reason') or ''}".strip(" ·")


def _live_cells(e: AnalystEntry) -> list[Any]:
    """Colonne LIVE, MINUTO, RISULTATO, CONTROLLO LIVE dell'Excel delle Giocate (06/12/2026, punto 10)."""
    p = live_entry_payload(e)
    if p is None:
        return ["NO", None, None, None]
    check = "annullata" if p["annulled"] else ("da verificare" if p["check"] == LIVE_CHECK_TO_VERIFY else "ok")
    minute = p.get("minute_label") or (f"{p['minute']}'" if p.get("minute") is not None else None)
    return ["SÌ", minute, f"{p.get('score_home')}-{p.get('score_away')}", check]


@router.get("/export.xlsx")
def export_xlsx(
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    principal: Principal = Depends(journal_principal),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Le giocate nello schema del foglio "GARE ATTUALE KW", piu' puntata, profitto e scheda."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    rows = list(
        db.execute(
            _entries_query(principal, user_id=user_id, date_from=date_from, date_to=date_to, cycle_id=None, outcome=None)
        ).scalars().all()
    )
    rows.reverse()  # dal piu' vecchio, come nel file
    names = _names(db, {e.user_id for e in rows})
    cycles = {c.id: c.name for c in db.execute(select(AnalystCycle)).scalars().all()} if rows else {}
    wb = Workbook()
    ws = wb.active
    ws.title = "GARE"
    headers = [
        "GARA", "DATA", "KW", "INCONTRO", "CAMPIONATO", "PRONOSTICO", "QUOTA PRESA", "BOOKMAKER", "QUOTA TOOL",
        "QUOTA CHIUSURA", "BOOK CHIUSURA", "PROB. CHIUSURA SENZA MARGINE %", "CLV %", "CLV QUOTA/CHIUSURA %",
        "RISULTATO PT", "RISULTATO FINALE",
        "ESITO", "VERSIONE SCELTA", "PUNTATA €", "PROFITTO €", "ORIGINE", "PROB. TOOL %", "MINUTI", "ANALISTA",
        "MODALITÀ DI INTERVENTO", "NOTE",
        # capitolato del 24/11/2026
        "ECCEZIONE", "MOTIVO ECCEZIONE", "QUOTA USATA DALLE REGOLE", "ORA QUOTA USATA", "VERSIONE CECCHINO", "VERSIONE REGOLE",
        "REGOLE VIOLATE", "AVVISI", *[a["label"].upper() for a in ANSWER_KEYS], "COSA POTREBBE SMENTIRLA",
        # 06/12/2026 (punto 10)
        "LIVE", "MINUTO LIVE", "RISULTATO LIVE", "CONTROLLO LIVE",
        # 16/12/2026 (Parte B); le tre domande di prima restano nelle loro colonne
        *NEWS_HEADERS,
    ] + [c["label"] for c in CHECKLIST]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F2937")
    for i, e in enumerate(rows, start=1):
        prob = (e.tool_json or {}).get("probability", (e.tool_json or {}).get("prob_cecchino"))
        try:
            prob_pct = round(float(prob) * (100 if float(prob) <= 1 else 1), 1) if prob is not None else None
        except (TypeError, ValueError):
            prob_pct = None
        checklist = e.checklist_json or {}
        ws.append(
            [
                i,
                e.match_date,
                e.match_date.isocalendar()[1],
                f"{e.home_team} - {e.away_team}",
                e.league_name,
                e.market_label,
                e.quota,
                e.bookmaker,
                e.quota_tool,
                e.closing_quota,
                _closing_label(e),
                round(100.0 * e.closing_prob, 1) if e.closing_prob is not None else None,
                round(100.0 * e.clv, 1) if e.clv is not None else None,
                round(100.0 * e.clv_ratio, 1) if e.clv_ratio is not None else None,
                e.result_ht,
                e.result_ft,
                _OUTCOME_XLS.get(e.outcome, e.outcome),
                cycles.get(e.cycle_id) if e.cycle_id else None,
                e.stake,
                e.profit,
                SOURCES.get(e.source, e.source),
                prob_pct,
                e.minutes_spent,
                names.get(e.user_id),
                e.analysis_note,
                e.notes,
                *_capitolato_cells(e),
                *_live_cells(e),
                *_news_cells(e),
            ]
            + [
                " · ".join(x for x in ((checklist.get(c["key"]) or {}).get("value"), (checklist.get(c["key"]) or {}).get("note")) if x) or None
                for c in CHECKLIST
            ]
        )
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = Font(name="Arial")
        row[1].number_format = "DD/MM/YYYY"
    widths = (6, 11, 5, 34, 24, 13, 8, 13, 8, 10, 14, 7, 11, 13, 9, 18, 10, 11, 15, 11, 8, 18, 40, 40)
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"diario_analisi_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
