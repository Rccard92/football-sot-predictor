"""Analista AI della V5 (08/12/2026): dossier del giorno, giudizi sigillati prima del calcio d'inizio, prova.

Protocollo e regole in docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md. L'analista e' Claude dalla chat, collegato con
l'MCP (mcp_server/server.py): legge il dossier compatto di una partita (le giocate sigillate della scheda, da dove viene
ogni numero, le ultime partite vere, la formazione), cerca le notizie che i numeri non hanno e salva per ogni giocata
confermo / dubbio / scarto con il motivo.

Separazione: qui non si tocca mai una giocata, una probabilita' o la prova della scheda. Si scrive solo nelle due
tabelle dell'analista. Diario e Progressioni non importano questo modulo e questo modulo non importa loro.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.cecchino_v5.constants import (
    COLPI_PREFIXES,
    COLPI_SHOWN_STATUSES,
    COLPO_PREFIX,
    CONS_MARKETS,
    CONS_PREFIX,
    CONS_Z,
    STATUS_CONS_SHOWN,
)

logger = logging.getLogger(__name__)
ROME = ZoneInfo("Europe/Rome")
ANALYST_FROM = date(2026, 12, 8)

V_CONFIRM, V_DOUBT, V_DISCARD = "confermo", "dubbio", "scarto"
VERDICTS = (V_CONFIRM, V_DOUBT, V_DISCARD)
R_NONE = "nessuno"
# dal 19/12/2026 (registro della preregistrazione): settimo controllo e motivo «arbitro»
REASONS = (R_NONE, "assenze", "turnover", "motivazione", "meteo", "allenatore", "dati", "arbitro", "formazione", "altro")
CHECKS = ("assenze", "turnover", "motivazione", "meteo", "allenatore", "dati", "arbitro")
CHECK_VALUES = ("niente", "segnalo", "non_trovato")

# lettura della partita (19/12/2026, docs/v5/LETTURA_PARTITA_PIANO.md, fase 2): punti pesa / racconto e «cosa giocherei»
LETTURA_POINTS_MAX = 10
LETTURA_POINT_MAX = 300
LETTURA_PICKS_MAX = 5
LETTURA_WHY_MAX = 300
# prova dei consigli dell'analista (fase 4, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md, «Consigli dell'analista»)
PROPOSALS_FROM = date(2026, 12, 19)
PROPOSALS_N = 150  # consigli chiusi per il giudizio
PROPOSAL_STATS = ("shots", "sot", "corners", "cards")

TRIAL_N = 300  # giocate giudicate con esito per il giudizio
TRIAL_MIN_DISCARDED = 40  # di cui almeno tanti scarti
TRIAL_MAX_N = 600  # se a 600 gli scarti sono ancora meno di 40: bocciato come filtro
STATE_TRIAL, STATE_PASSED, STATE_FAILED = "in_prova", "promosso", "bocciato"

MAX_DETAIL_FIXTURES = 8  # partite con il dossier completo per richiesta
RECENT_MATCHES = 5
STALE_DAYS = 21  # ultima partita nello storico piu' vecchia di cosi': storico fermo
NOTE_MAX, SUMMARY_MAX, SOURCE_MAX, SOURCES_MAX = 500, 1000, 300, 8

_MARKET_LABEL = {key: label for key, label, _, _ in CONS_MARKETS}
_MARKET_KIND = {key: (kind, stat) for key, _, kind, stat in CONS_MARKETS}
_PLAYER_COLUMN = {"shots": "shots_total", "sot": "shots_on", "fouls": "fouls_committed"}

PROTOCOL: dict[str, Any] = {
    "doc": "docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md",
    "come": [
        "0. L'elenco mostra solo le partite esposte: quelle dove il modello e' piu' fragile (campo exposure).",
        "1. Chiedi il dossier completo di poche partite per volta (fixture_ids, al massimo 8).",
        "2. Per ogni partita cerca sul web notizie recenti e segna i sei controlli.",
        "3. Giudica TUTTE le giocate sigillate della partita: non puoi sceglierne alcune.",
        "4. Salva con cecchino_v5_giudica prima del calcio d'inizio: dopo il server rifiuta.",
    ],
    "controlli": {
        "assenze": "infortunati, squalificati, giocatori chiave fuori o in dubbio che la formazione del dossier non ha",
        "turnover": "coppa o partita importante nei tre giorni prima o dopo, riposo annunciato dei titolari",
        "motivazione": "partita senza obiettivi, squadra gia' salva o retrocessa, derby, scontro diretto",
        "meteo": "pioggia forte, vento, neve, campo pesante (tiri, tiri in porta, angoli)",
        "allenatore": "cambio di allenatore o di modulo nelle ultime tre partite",
        "dati": "numeri del dossier credibili? squadra giusta, storico aggiornato, arbitro giusto, attesa coerente con le ultime partite",
        "arbitro": "la severita' dell'arbitro (facts.referee) va d'accordo con le giocate sui cartellini e sui falli? Conta "
                   "la severita' totale (pesa); casa/trasferta e giocatore-contro-arbitro sono racconto e non bastano per uno scarto",
    },
    "lettura": [
        "Con il giudizio scrivi la lettura della partita (campo lettura): 'punti' da 1 a 10, ognuno {testo, peso}, peso "
        "'pesa' o 'racconto' come nei facts del dossier: non spacciare un racconto per un fatto che pesa.",
        "'giocherei': da 0 a 5 giocate, ognuna {play_id} (una giocata della partita) oppure {market_key} di squadra "
        "(STAT:<shots|sot|corners|cards>:<total|home|away>:<over|under>:<linea>), con 'perche'. La probabilita' la "
        "mette la V5, non tu: ogni consiglio entra nella sua prova.",
        "Nessun consiglio e' obbligatorio: senza giocate scrivi 'niente' con il motivo. 'Oggi niente' e' una risposta valida.",
    ],
    "valori_controllo": {
        "niente": "cercato, nulla da segnalare",
        "segnalo": "trovato qualcosa che tocca una giocata",
        "non_trovato": "nessuna notizia affidabile",
    },
    "giudizi": {
        "confermo": "nessun controllo tocca questa giocata (motivo: nessuno)",
        "dubbio": "qualcosa contro la giocata, ma non chiaro o non forte: servono motivo e nota",
        "scarto": "motivo preciso, fuori dai numeri o errore nei numeri, per cui vale meno della stima: servono motivo e nota",
    },
    "motivi": list(REASONS),
    "canoni_di_esposizione": {
        "assenze": "gli assenti pesano almeno il 20% dei tiri recenti della squadra, o due titolari abituali sono fuori",
        "calendario": "una squadra ha un'altra partita nei tre giorni prima o dopo",
        "dati": "consiglio mostrato con dati scarsi, o storico di una squadra fermo",
        "forma": "la linea sarebbe uscita al massimo 4 volte su 10 nelle ultime partite vere",
        "rotazione": "il giocatore del consiglio e' partito titolare al massimo 2 volte nelle ultime 5",
        "colpo": "la partita ha una singola dei colpi scelti: una linea dove il modello si allontana di almeno 12 punti dalle medie di stagione",
        "arbitro": "consiglio mostrato sui cartellini con un arbitro fuori media (fattore della V5 oltre +-8%)",
    },
    "regole": [
        "Non cambi mai la probabilita' del modello: dai solo il giudizio.",
        "Non guardare le quote per decidere: il giudizio riguarda la partita, non il prezzo.",
        "Un fatto a favore della giocata non cambia il giudizio: resta confermo, scrivilo nella nota.",
        "Senza notizie affidabili il controllo e' non_trovato e la giocata si conferma: niente scarti a intuito.",
        "cartellini = gialli + 2 x rossi; nelle ultime partite i valori sono fatti-subiti.",
    ],
}


class AnalystError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _rome(dt: datetime | None) -> str | None:
    dt = _aware(dt)
    return dt.astimezone(ROME).strftime("%Y-%m-%d %H:%M") if dt is not None else None


def _started(kickoff: datetime | None, now: datetime) -> bool:
    kickoff = _aware(kickoff)
    return kickoff is None or now >= kickoff


def is_judged(play: Any) -> bool:
    """Giocate che l'analista giudica: i consigli della scheda e, dal 08/12/2026, colpi scelti e gambe da combo mostrati
    (quelli solo osservati no)."""
    spec = play.specialist
    return spec.startswith(CONS_PREFIX) or (spec.startswith(COLPI_PREFIXES) and play.status in COLPI_SHOWN_STATUSES)


def market_text(specialist: str) -> str:
    if specialist.startswith(COLPI_PREFIXES):
        return "Singola (tiri in porta)" if specialist.startswith(COLPO_PREFIX) else "Multipla (tiri in porta)"
    market = market_of_specialist(specialist)
    return _MARKET_LABEL.get(market, market)


def market_kind(specialist: str) -> tuple[str | None, str | None]:
    if specialist.startswith(COLPI_PREFIXES):
        return "team", "sot"
    return _MARKET_KIND.get(market_of_specialist(specialist), (None, None))


def market_of_specialist(specialist: str) -> str:
    return specialist[len(CONS_PREFIX):] if specialist.startswith(CONS_PREFIX) else specialist


# --- validazione dell'invio --------------------------------------------------------------------------------------------
def clean_checks(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise AnalystError(422, f"Servono i sei controlli: {', '.join(CHECKS)}.")
    out = {}
    for key in CHECKS:
        value = str(raw.get(key) or "").strip().lower()
        if value not in CHECK_VALUES:
            raise AnalystError(422, f"Controllo '{key}': serve uno fra {', '.join(CHECK_VALUES)}.")
        out[key] = value
    return out


def clean_verdict(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AnalystError(422, "Ogni giudizio e' un oggetto con play_id, verdict, reason, note.")
    try:
        play_id = int(raw.get("play_id"))
    except (TypeError, ValueError) as exc:
        raise AnalystError(422, "Giudizio senza play_id.") from exc
    verdict = str(raw.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        raise AnalystError(422, f"Giocata {play_id}: il giudizio e' uno fra {', '.join(VERDICTS)}.")
    reason = str(raw.get("reason") or R_NONE).strip().lower()
    if reason not in REASONS:
        raise AnalystError(422, f"Giocata {play_id}: il motivo e' uno fra {', '.join(REASONS)}.")
    note = str(raw.get("note") or "").strip()[:NOTE_MAX] or None
    if verdict == V_CONFIRM:
        reason = R_NONE
    elif reason == R_NONE or not note:
        raise AnalystError(422, f"Giocata {play_id}: con '{verdict}' servono il motivo e una nota con il fatto.")
    return {"play_id": play_id, "verdict": verdict, "reason": reason, "note": note}


def clean_sources(raw: Any) -> list[str]:
    if not raw:
        return []
    if not isinstance(raw, list):
        raise AnalystError(422, "Le fonti sono un elenco di indirizzi o nomi.")
    return [str(x).strip()[:SOURCE_MAX] for x in raw if str(x).strip()][:SOURCES_MAX]


def clean_lettura(raw: Any) -> dict[str, Any] | None:
    """Lettura della partita (facoltativa): punti {testo, peso} e «giocherei» oppure «niente» con il motivo."""
    from app.services.cecchino_v5.lettura import WEIGHTS

    if raw is None or raw == {} or raw == "":
        return None
    if not isinstance(raw, dict):
        raise AnalystError(422, "La lettura e' un oggetto con punti, giocherei e niente.")
    points_raw = raw.get("punti")
    if not isinstance(points_raw, list) or not points_raw or len(points_raw) > LETTURA_POINTS_MAX:
        raise AnalystError(422, f"La lettura vuole da 1 a {LETTURA_POINTS_MAX} punti, ognuno {{testo, peso}}.")
    points = []
    for item in points_raw:
        if not isinstance(item, dict):
            raise AnalystError(422, "Ogni punto della lettura e' {testo, peso}.")
        text = str(item.get("testo") or "").strip()[:LETTURA_POINT_MAX]
        weight = str(item.get("peso") or "").strip().lower()
        if not text or weight not in WEIGHTS:
            raise AnalystError(422, f"Ogni punto vuole un testo e un peso fra {', '.join(WEIGHTS)}.")
        points.append({"testo": text, "peso": weight})
    picks_raw = raw.get("giocherei") or []
    if not isinstance(picks_raw, list) or len(picks_raw) > LETTURA_PICKS_MAX:
        raise AnalystError(422, f"'giocherei' e' un elenco di al massimo {LETTURA_PICKS_MAX} giocate.")
    picks = []
    for item in picks_raw:
        if not isinstance(item, dict):
            raise AnalystError(422, "Ogni giocata di 'giocherei' e' {play_id} oppure {market_key}, con 'perche'.")
        why = str(item.get("perche") or "").strip()[:LETTURA_WHY_MAX] or None
        if item.get("play_id") is not None:
            try:
                picks.append({"play_id": int(item["play_id"]), "perche": why})
            except (TypeError, ValueError) as exc:
                raise AnalystError(422, "play_id di 'giocherei' non valido.") from exc
        elif str(item.get("market_key") or "").strip():
            picks.append({"market_key": str(item["market_key"]).strip(), "perche": why})
        else:
            raise AnalystError(422, "Ogni giocata di 'giocherei' vuole play_id oppure market_key.")
    keys = [p.get("play_id") or p.get("market_key") for p in picks]
    if len(set(keys)) != len(keys):
        raise AnalystError(422, "La stessa giocata compare due volte in 'giocherei'.")
    nothing = str(raw.get("niente") or "").strip()[:LETTURA_WHY_MAX] or None
    if not picks and not nothing:
        raise AnalystError(422, "Senza giocate in 'giocherei' serve 'niente' con il motivo.")
    return {"punti": points, "giocherei": picks, "niente": None if picks else nothing}


def proposal_line(hist: Any, f: Any, key: str) -> dict[str, Any]:
    """Probabilita' della V5 (tarata, come la scheda) per una linea di squadra proposta dall'analista."""
    from app.services.cecchino_v4.selection.labels import market_label
    from app.services.cecchino_v5.analyst_exposure import pick_parts
    from app.services.cecchino_v5.constants import VALID_LINES
    from app.services.cecchino_v5.playable import line_table, team_breakdown

    parts = pick_parts(key)
    if parts is None or parts[0] not in PROPOSAL_STATS or parts[1] not in ("total", "home", "away") or parts[2] not in ("over", "under"):
        raise AnalystError(422, f"market_key non valido: {key}. Forma: STAT:<shots|sot|corners|cards>:<total|home|away>:<over|under>:<linea>.")
    stat, side, direction, line = parts
    lo, hi = VALID_LINES[(stat, side)]
    if not (lo <= line <= hi) or abs(line - int(line) - 0.5) > 1e-9:
        raise AnalystError(422, f"Linea {line:g} fuori dalle linee della V5 per {stat} {side} ({lo:g}-{hi:g}, solo ,5).")
    if hist is None or not f.home_team_history or not f.away_team_history:
        raise AnalystError(409, "La V5 non ha lo storico delle squadre: niente probabilita' per questa linea.")
    b = team_breakdown(hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history,
                       away=f.away_team_history, referee=f.referee)
    if b is None:
        raise AnalystError(409, f"La V5 non ha l'attesa per {stat} in questa partita.")
    mean = {"total": b.total, "home": b.home, "away": b.away}[side]
    _, p_cal = line_table(stat, side, mean, [line], b.model)[(line, direction)]
    key = f"STAT:{stat}:{side}:{direction}:{line:.1f}"
    return {"market_key": key, "label": market_label(key, f.home_team, f.away_team), "probability": round(p_cal, 4),
            "model": b.model, "expected": round(mean, 2)}


def fixture_exposure(db: Session, f: Any, plays: list[Any]) -> list[dict[str, str]]:
    """Canoni di esposizione della partita adesso (analyst_exposure.py)."""
    from app.services.cecchino_v5.analyst_exposure import fixture_reasons, load_context
    from app.services.cecchino_v5.fixture_view import cached_history

    return fixture_reasons(f, plays, load_context(db, cached_history(db), [f], f.match_date))


def save_report(
    db: Session, payload: dict[str, Any], *, now: datetime | None = None, exposure_of: Any = None, hist_of: Any = None
) -> dict[str, Any]:
    """Salva i controlli di una partita e il giudizio di tutte le sue giocate sigillate della scheda. Solo prima del
    calcio d'inizio; un secondo invio sostituisce il primo (si contano le revisioni). `exposure_of(db, partita, giocate)`
    da' i canoni di esposizione da conservare con il giudizio; se fallisce si salva lo stesso.

    Dal 19/12/2026 anche la lettura della partita (facoltativa): i punti e i consigli «giocherei», che entrano nella
    prova dei consigli con la probabilita' della V5 (`hist_of(db)` da' lo storico per le linee di squadra). Un invio
    senza lettura lascia quella di prima."""
    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5AnalystProposal, CecchinoV5AnalystReport, CecchinoV5AnalystVerdict, CecchinoV5Play

    now = now or datetime.now(timezone.utc)
    try:
        fixture_id = int(payload.get("fixture_id"))
    except (TypeError, ValueError) as exc:
        raise AnalystError(422, "Serve fixture_id (quello del dossier).") from exc
    lettura = clean_lettura(payload.get("lettura"))
    checks = clean_checks(payload.get("checks"))
    summary = str(payload.get("summary") or "").strip()[:SUMMARY_MAX]
    if not summary:
        raise AnalystError(422, "Serve una sintesi della partita, anche breve.")
    sources = clean_sources(payload.get("sources"))
    author = (str(payload.get("author") or "claude").strip() or "claude")[:64]
    raw_verdicts = payload.get("verdicts")
    if not isinstance(raw_verdicts, list) or not raw_verdicts:
        raise AnalystError(422, "Servono i giudizi delle giocate della partita.")
    verdicts = [clean_verdict(v) for v in raw_verdicts]
    by_play = {v["play_id"]: v for v in verdicts}
    if len(by_play) != len(verdicts):
        raise AnalystError(422, "La stessa giocata compare due volte.")

    f = db.get(CecchinoV4Fixture, fixture_id)
    if f is None:
        raise AnalystError(404, "Partita non trovata.")
    if _started(f.kickoff_at, now):
        raise AnalystError(409, "La partita e' gia' iniziata: il giudizio si salva solo prima del calcio d'inizio.")
    plays = [
        p for p in db.execute(select(CecchinoV5Play).where(CecchinoV5Play.fixture_id == fixture_id)).scalars()
        if is_judged(p)
    ]
    if not plays:
        raise AnalystError(409, "La partita non ha ancora giocate sigillate della scheda.")
    sealed = {int(p.id): p for p in plays}
    unknown = sorted(set(by_play) - set(sealed))
    if unknown:
        raise AnalystError(422, f"Giocate che non sono della scheda di questa partita: {unknown}.")
    missing = sorted(set(sealed) - set(by_play))
    if missing:
        raise AnalystError(422, f"Mancano i giudizi di queste giocate (si giudicano tutte): {missing}.")
    for v in verdicts:
        if v["reason"] in CHECKS and checks[v["reason"]] != "segnalo":
            raise AnalystError(422, f"Giocata {v['play_id']}: il motivo '{v['reason']}' vuole lo stesso controllo segnato 'segnalo'.")
    if lettura is not None:
        every = {int(p.id): p for p in db.execute(select(CecchinoV5Play).where(CecchinoV5Play.fixture_id == fixture_id)).scalars()}
        hist = None
        resolved = []
        for pick in lettura["giocherei"]:
            if pick.get("play_id") is not None:
                p = every.get(pick["play_id"])
                if p is None:
                    raise AnalystError(422, f"'giocherei': la giocata {pick['play_id']} non e' di questa partita.")
                legs = p.legs_json if isinstance(p.legs_json, dict) else {}
                resolved.append({"play_id": int(p.id), "market_key": p.market_key, "label": legs.get("pick_label") or p.label,
                                 "probability": p.probability, "model": legs.get("model"), "perche": pick["perche"]})
                continue
            if hist is None:
                if hist_of is not None:
                    hist = hist_of(db)
                else:
                    from app.services.cecchino_v5.fixture_view import cached_history

                    hist = cached_history(db)
            resolved.append({**proposal_line(hist, f, pick["market_key"]), "play_id": None, "perche": pick["perche"]})
        lettura = {**lettura, "giocherei": resolved}

    exposure = None
    if exposure_of is not None:
        try:
            with db.begin_nested():  # un errore qui non deve impedire di salvare il giudizio
                exposure = exposure_of(db, f, plays)
        except Exception:  # noqa: BLE001
            logger.exception("canoni di esposizione non calcolati per la partita %s", fixture_id)
    report = db.execute(
        select(CecchinoV5AnalystReport).where(CecchinoV5AnalystReport.fixture_id == fixture_id)
    ).scalars().first()
    if report is None:
        db.add(CecchinoV5AnalystReport(
            fixture_id=fixture_id, day=f.match_date, checks_json=checks, summary=summary, sources_json=sources,
            exposure_json=exposure, lettura_json=lettura, author=author, revisions=1, created_at=now, updated_at=now,
        ))
    else:
        report.checks_json, report.summary, report.sources_json = checks, summary, sources
        if exposure is not None:
            report.exposure_json = exposure
        if lettura is not None:
            report.lettura_json = lettura
        report.author, report.revisions, report.updated_at = author, (report.revisions or 1) + 1, now
    if lettura is not None:
        # vale l'ultima lettura prima del calcio d'inizio: i consigli di prima restano, solo non attivi
        for old in db.execute(
            select(CecchinoV5AnalystProposal).where(CecchinoV5AnalystProposal.fixture_id == fixture_id, CecchinoV5AnalystProposal.active.is_(True))
        ).scalars():
            old.active, old.updated_at = False, now
        for r in lettura["giocherei"]:
            db.add(CecchinoV5AnalystProposal(
                fixture_id=fixture_id, day=f.match_date, play_id=r["play_id"], market_key=r["market_key"][:64],
                label=str(r["label"])[:160], probability=float(r["probability"]), model=(r.get("model") or None),
                reason=r.get("perche"), author=author, active=True, created_at=now, updated_at=now,
            ))
    existing = {
        int(v.play_id): v
        for v in db.execute(
            select(CecchinoV5AnalystVerdict).where(CecchinoV5AnalystVerdict.play_id.in_(list(sealed)))
        ).scalars()
    }
    for play_id, v in by_play.items():
        row = existing.get(play_id)
        if row is None:
            db.add(CecchinoV5AnalystVerdict(
                play_id=play_id, fixture_id=fixture_id, day=f.match_date, verdict=v["verdict"], reason=v["reason"],
                note=v["note"], author=author, revisions=1, created_at=now, updated_at=now,
            ))
        else:
            row.verdict, row.reason, row.note = v["verdict"], v["reason"], v["note"]
            row.author, row.revisions, row.updated_at = author, (row.revisions or 1) + 1, now
    db.commit()
    counts = {k: sum(1 for v in verdicts if v["verdict"] == k) for k in VERDICTS}
    out = {"saved": True, "fixture_id": fixture_id, "match": f"{f.home_team} - {f.away_team}", "verdicts": counts,
           "revision": 1 if report is None else report.revisions}
    if lettura is not None:
        out["lettura"] = {"punti": len(lettura["punti"]), "giocherei": [
            {"label": r["label"], "probability": r["probability"]} for r in lettura["giocherei"]], "niente": lettura["niente"]}
    return out


# --- letture -------------------------------------------------------------------------------------------------------------
def verdicts_for(db: Session, play_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Giudizio dell'analista per giocata (per la scheda)."""
    if not play_ids:
        return {}
    from app.models.cecchino_v5 import CecchinoV5AnalystVerdict

    return {
        int(v.play_id): {"verdict": v.verdict, "reason": v.reason, "note": v.note, "at": _rome(v.updated_at)}
        for v in db.execute(
            select(CecchinoV5AnalystVerdict).where(CecchinoV5AnalystVerdict.play_id.in_(play_ids))
        ).scalars()
    }


def _reports_for(db: Session, fixture_ids: list[int]) -> dict[int, Any]:
    if not fixture_ids:
        return {}
    from app.models.cecchino_v5 import CecchinoV5AnalystReport

    return {
        int(r.fixture_id): r
        for r in db.execute(
            select(CecchinoV5AnalystReport).where(CecchinoV5AnalystReport.fixture_id.in_(fixture_ids))
        ).scalars()
    }


def team_recent(matches: list[Any], teams: set[str], before: date, stats: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    """Ultime partite vere di ogni squadra prima del giorno, dalla piu' recente: valori fatti-subiti per statistica."""
    out: dict[str, list[tuple[date, dict[str, Any]]]] = {t: [] for t in teams}
    for m in matches:
        if m.day >= before:
            continue
        for team, venue, opp, mine in ((m.home, "C", m.away, 0), (m.away, "T", m.home, 1)):
            if team not in out:
                continue
            row: dict[str, Any] = {"d": m.day.isoformat(), "v": venue, "opp": opp}
            for stat in stats:
                v = m.values.get(stat)
                if v is not None:
                    row[stat] = f"{v[mine]:g}-{v[1 - mine]:g}"
            out[team].append((m.day, row))
    return {t: [r for _, r in sorted(rows, key=lambda x: x[0], reverse=True)[:RECENT_MATCHES]] for t, rows in out.items()}


def data_flags(f: Any, recent: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Segnali sui dati che l'analista deve guardare per il controllo 'dati'."""
    flags = []
    for side, team in (("casa", f.home_team_history), ("ospite", f.away_team_history)):
        if not team:
            flags.append(f"{side}: squadra non collegata allo storico")
            continue
        rows = recent.get(team) or []
        if not rows:
            flags.append(f"{side}: nessuna partita nello storico")
            continue
        gap = (f.match_date - date.fromisoformat(rows[0]["d"])).days
        if gap > STALE_DAYS:
            flags.append(f"{side}: ultima partita nello storico {gap} giorni fa")
    if not f.referee:
        flags.append("arbitro non noto")
    return flags


def player_recent(db: Session, picks: list[tuple[int, str]], before: date) -> dict[tuple[int, str], list[dict[str, Any]]]:
    """Ultime partite giocate (minuti > 0) dei giocatori delle giocate: minuti, titolare e la statistica della giocata."""
    ids = sorted({pid for pid, _ in picks})
    if not ids:
        return {}
    from app.models.cecchino_v4 import CecchinoV4Fixture, CecchinoV4PlayerMinutes as PM

    rows = db.execute(
        select(PM.player_api_id, CecchinoV4Fixture.match_date, PM.minutes, PM.started, PM.shots_total, PM.shots_on, PM.fouls_committed)
        .join(CecchinoV4Fixture, CecchinoV4Fixture.id == PM.fixture_id)
        .where(PM.player_api_id.in_(ids), PM.minutes > 0, CecchinoV4Fixture.match_date < before)
        .order_by(CecchinoV4Fixture.match_date.desc())
    ).all()
    out: dict[tuple[int, str], list[dict[str, Any]]] = {key: [] for key in picks}
    for pid, day, minutes, started, shots, sot, fouls in rows:
        values = {"shots_total": shots, "shots_on": sot, "fouls_committed": fouls}
        for key, bucket in out.items():
            if key[0] == int(pid) and len(bucket) < RECENT_MATCHES:
                bucket.append({"d": day.isoformat(), "min": minutes, "tit": bool(started), "val": values[_PLAYER_COLUMN[key[1]]]})
    return out


def _lineup(db: Session, f: Any) -> dict[str, Any] | None:
    from app.services.cecchino_v5.fixture_view import _lineup_block

    block = _lineup_block(db, f)
    if block is None:
        return None
    out: dict[str, Any] = {"source": block["source"], "probable_checked_at": block.get("probable_checked_at")}
    for side in ("home", "away"):
        s = block[side]
        out[side] = {
            "formation": s.get("formation"),
            "starters": ", ".join(str(p.get("name")) for p in s.get("starters") or [] if p.get("name")),
            "missing": [" ".join(str(x) for x in (m.get("name"), m.get("reason") or m.get("type")) if x) for m in s.get("missing") or []],
        }
    return out


def _pick_dict(p: Any, verdict: dict[str, Any] | None) -> dict[str, Any]:
    legs = p.legs_json if isinstance(p.legs_json, dict) else {}
    out: dict[str, Any] = {
        "play_id": int(p.id),
        "market": market_text(p.specialist),
        "pick": legs.get("pick_label") or p.label,
        "probability": p.probability,
        "expected": round(p.expected, 2) if p.expected is not None else None,
        "min_quota": legs.get("min_quota"),
        "shown": p.status == STATUS_CONS_SHOWN,
    }
    if legs.get("quality"):
        out["data_flags"] = legs["quality"]
    if legs.get("team"):
        out["team"] = legs["team"]
    if legs.get("lineup_source"):
        out["lineup_source"] = legs["lineup_source"]
    if legs.get("model"):
        out["model"] = legs["model"]
    if p.result:
        out["result"] = p.result
    if verdict is not None:
        out["analyst"] = verdict
    return out


def fixture_dossier(
    db: Session, hist: Any, f: Any, plays: list[Any], verdicts: dict[int, dict[str, Any]], report: Any,
    exposure: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Dossier completo di una partita: giocate, da dove viene ogni attesa, ultime partite vere, formazione."""
    from app.services.cecchino_v5.playable import team_breakdown

    team_stats: list[str] = []
    player_picks: list[tuple[int, str]] = []
    picks = []
    for p in plays:
        kind, stat = market_kind(p.specialist)
        d = _pick_dict(p, verdicts.get(int(p.id)))
        legs = p.legs_json if isinstance(p.legs_json, dict) else {}
        if kind == "team" and stat not in team_stats:
            team_stats.append(stat)
        if kind == "player" and legs.get("player_api_id") is not None and stat in _PLAYER_COLUMN:
            player_picks.append((int(legs["player_api_id"]), stat))
            d["_player"] = (int(legs["player_api_id"]), stat)
        picks.append(d)
    recent_players = player_recent(db, player_picks, f.match_date)
    for d in picks:
        key = d.pop("_player", None)
        if key is not None:
            d["recent"] = recent_players.get(key) or []

    teams = {t for t in (f.home_team_history, f.away_team_history) if t}
    recent = team_recent(hist.matches, teams, f.match_date, tuple(team_stats)) if hist is not None and teams else {}
    model = []
    if hist is not None and f.home_team_history and f.away_team_history:
        for stat in team_stats:
            b = team_breakdown(
                hist, stat, division=f.league_code, day=f.match_date, home=f.home_team_history, away=f.away_team_history,
                referee=f.referee,
            )
            if b is not None:
                model.append(b.as_dict())
    out: dict[str, Any] = {
        "fixture_id": int(f.id),
        "match": f"{f.home_team} - {f.away_team}",
        "competition": f.competition,
        "round": getattr(f, "round", None),
        "kickoff": _rome(f.kickoff_at),
        "city": getattr(f, "venue_city", None),
        "referee": f.referee,
        "exposure": exposure or [],
        "picks": picks,
        "model": model,
        "recent": {"home": recent.get(f.home_team_history) or [], "away": recent.get(f.away_team_history) or []},
        "data_flags": data_flags(f, recent),
        "lineup": _lineup(db, f),
    }
    # i fatti della lettura (lettura.py): arbitro, squadre, giocatori sotto la lente, precedenti, ognuno pesa / racconto
    from app.services.cecchino_v5.lettura import safe_facts

    out["facts"] = safe_facts(db, hist, f)
    if report is not None:
        out["analyst_report"] = {
            "checks": report.checks_json, "summary": report.summary, "sources": report.sources_json or [],
            "at": _rome(report.updated_at), "revisions": report.revisions, "exposure_when_judged": report.exposure_json,
            "lettura": getattr(report, "lettura_json", None),
        }
    return out


def dossier(
    db: Session, day: date, *, fixture_ids: list[int] | None = None, only_open: bool = True, now: datetime | None = None,
    hist: Any = None, include_all: bool = False, cap: int | None = None,
) -> dict[str, Any]:
    """Senza `fixture_ids`: elenco delle partite esposte del giorno (canoni di analyst_exposure.py, tetto `cap`) e il
    protocollo; `include_all` mostra anche le non esposte con il motivo. Con `fixture_ids` (al massimo 8): il dossier
    completo di quelle partite, esposte o no."""
    from app.services.cecchino_v5.analyst_exposure import DAILY_CAP, choose, fixture_reasons, load_context

    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5Play

    now = now or datetime.now(timezone.utc)
    q = select(CecchinoV4Fixture)
    if fixture_ids:
        q = q.where(CecchinoV4Fixture.id.in_(fixture_ids[:MAX_DETAIL_FIXTURES]))
    else:
        q = q.where(CecchinoV4Fixture.match_date == day)
    fixtures = sorted(db.execute(q).scalars(), key=lambda f: (_aware(f.kickoff_at) or now, f.id))
    by_fixture: dict[int, list[Any]] = {}
    ids = [int(f.id) for f in fixtures]
    if ids:
        for p in db.execute(select(CecchinoV5Play).where(CecchinoV5Play.fixture_id.in_(ids)).order_by(CecchinoV5Play.id)).scalars():
            if is_judged(p):
                by_fixture.setdefault(int(p.fixture_id), []).append(p)
    fixtures = [f for f in fixtures if by_fixture.get(int(f.id))]
    verdicts = verdicts_for(db, [int(p.id) for plays in by_fixture.values() for p in plays])
    reports = _reports_for(db, [int(f.id) for f in fixtures])
    shown_day = fixtures[0].match_date if fixture_ids and fixtures else day
    base = {"day": shown_day.isoformat(), "now": _rome(now), "trial": trial(db)["summary"]}
    if hist is None:
        from app.services.cecchino_v5.fixture_view import cached_history

        hist = cached_history(db)
    if not fixture_ids and only_open:
        fixtures = [f for f in fixtures if not _started(f.kickoff_at, now)]
    ctx = load_context(db, hist, fixtures, shown_day)
    exposure = {int(f.id): fixture_reasons(f, by_fixture[int(f.id)], ctx) for f in fixtures}
    if fixture_ids:
        return {
            **base,
            "fixtures": [
                {**fixture_dossier(db, hist, f, by_fixture[int(f.id)], verdicts, reports.get(int(f.id)), exposure[int(f.id)]),
                 "open": not _started(f.kickoff_at, now)}
                for f in fixtures
            ],
        }
    rows = []
    for f in fixtures:
        plays = by_fixture[int(f.id)]
        is_open = not _started(f.kickoff_at, now)
        judged = sum(1 for p in plays if int(p.id) in verdicts)
        rows.append({
            "fixture_id": int(f.id), "match": f"{f.home_team} - {f.away_team}", "competition": f.competition,
            "kickoff": _rome(f.kickoff_at), "open": is_open, "picks": len(plays),
            "shown": sum(1 for p in plays if p.status == STATUS_CONS_SHOWN), "judged": judged,
            "to_judge": is_open and judged < len(plays), "exposure": exposure[int(f.id)],
        })
    cap = DAILY_CAP if cap is None else cap
    choose(rows, cap)
    left_out: dict[str, int] = {}
    for r in rows:
        if not r["exposed"]:
            left_out[r["not_exposed"]] = left_out.get(r["not_exposed"], 0) + 1
    shown_rows = rows if include_all else [r for r in rows if r["exposed"]]
    return {**base, "protocol": PROTOCOL, "cap": cap, "with_picks": len(rows), "exposed": sum(1 for r in rows if r["exposed"]),
            "left_out": left_out, "fixtures": shown_rows}


# --- prova ---------------------------------------------------------------------------------------------------------------
def group_stats(rows: list[tuple[int, float, bool]]) -> dict[str, Any]:
    """rows = (partita, stima, vinta). Scarto = vinta - stima; errore della media calcolato per partita."""
    n = len(rows)
    if not n:
        return {"n": 0, "won": 0, "hit": None, "p_avg": None, "residual": None, "se": None}
    won = sum(1 for _, _, w in rows if w)
    residuals = [(fid, (1.0 if w else 0.0) - p) for fid, p, w in rows]
    mean = sum(r for _, r in residuals) / n
    clusters: dict[int, float] = {}
    for fid, r in residuals:
        clusters[fid] = clusters.get(fid, 0.0) + (r - mean)
    se = math.sqrt(sum(x * x for x in clusters.values())) / n
    return {"n": n, "won": won, "hit": won / n, "p_avg": sum(p for _, p, _ in rows) / n, "residual": mean, "se": se}


def judge_trial(confirmed: dict[str, Any], discarded: dict[str, Any], n_total: int) -> tuple[str, str | None, float | None, float | None]:
    """(stato, motivo, differenza, limite basso) secondo la preregistrazione."""
    diff = low = None
    if confirmed["n"] and discarded["n"]:
        diff = confirmed["residual"] - discarded["residual"]
        low = diff - CONS_Z * math.sqrt(confirmed["se"] ** 2 + discarded["se"] ** 2)
    if n_total >= TRIAL_N and discarded["n"] >= TRIAL_MIN_DISCARDED and low is not None:
        if low > 0:
            return STATE_PASSED, None, diff, low
        return STATE_FAILED, "Le giocate scartate vincono circa quanto le confermate: l'analista non aggiunge nulla.", diff, low
    if n_total >= TRIAL_MAX_N and discarded["n"] < TRIAL_MIN_DISCARDED:
        return STATE_FAILED, f"A {TRIAL_MAX_N} giocate gli scarti sono meno di {TRIAL_MIN_DISCARDED}: scarta troppo di rado per servire.", diff, low
    return STATE_TRIAL, None, diff, low


def _r(x: float | None, d: int = 4) -> float | None:
    return round(x, d) if x is not None else None


def _public(g: dict[str, Any]) -> dict[str, Any]:
    return {"n": g["n"], "won": g["won"], "hit": _r(g["hit"]), "p_avg": _r(g["p_avg"]), "residual": _r(g["residual"])}


def trial_from_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """rows = giudizi con la giocata: fixture_id, verdict, reason, probability, result, shown."""
    closed = [r for r in rows if r.get("result") in ("vinta", "persa")]

    def triple(sel: list[dict[str, Any]]) -> list[tuple[int, float, bool]]:
        return [(int(r["fixture_id"]), float(r["probability"]), r["result"] == "vinta") for r in sel]

    groups = {v: group_stats(triple([r for r in closed if r["verdict"] == v])) for v in VERDICTS}
    state, reason, diff, low = judge_trial(groups[V_CONFIRM], groups[V_DISCARD], len(closed))
    by_reason = {}
    for key in REASONS[1:]:
        sel = [r for r in closed if r["verdict"] == V_DISCARD and r["reason"] == key]
        if sel:
            by_reason[key] = _public(group_stats(triple(sel)))
    by_exposure = {}
    for key in sorted({k for r in closed for k in r.get("exposure") or []}):
        sel = [r for r in closed if key in (r.get("exposure") or [])]
        by_exposure[key] = {v: _public(group_stats(triple([r for r in sel if r["verdict"] == v]))) for v in (V_CONFIRM, V_DISCARD)}
    summary = {
        "state": state, "reason": reason, "judged": len(rows), "closed": len(closed), "needed": TRIAL_N,
        "discarded_closed": groups[V_DISCARD]["n"], "discarded_needed": TRIAL_MIN_DISCARDED,
        "difference": _r(diff), "difference_low": _r(low),
    }
    return {
        "summary": summary,
        "by_verdict": {v: _public(g) for v, g in groups.items()},
        "discarded_by_reason": by_reason,
        "by_exposure": by_exposure,
        "shown_only": {
            v: _public(group_stats(triple([r for r in closed if r["verdict"] == v and r.get("shown")]))) for v in VERDICTS
        },
        "rules": {"needed": TRIAL_N, "min_discarded": TRIAL_MIN_DISCARDED, "max_n": TRIAL_MAX_N, "from": ANALYST_FROM.isoformat(),
                  "doc": PROTOCOL["doc"]},
    }


def _verdict_rows(db: Session, date_from: date | None = None, date_to: date | None = None) -> list[dict[str, Any]]:
    from app.models.cecchino_v5 import CecchinoV5AnalystVerdict as V, CecchinoV5Play as P

    q = select(V, P).join(P, P.id == V.play_id)
    if date_from is not None:
        q = q.where(V.day >= date_from)
    if date_to is not None:
        q = q.where(V.day <= date_to)
    out = []
    pairs = db.execute(q.order_by(V.day, V.fixture_id, V.play_id)).all()
    reports = _reports_for(db, sorted({int(v.fixture_id) for v, _ in pairs}))
    exposure = {
        fid: sorted({str(x.get("key")) for x in (r.exposure_json or []) if isinstance(x, dict)}) for fid, r in reports.items()
    }
    for v, p in pairs:
        legs = p.legs_json if isinstance(p.legs_json, dict) else {}
        out.append({
            "exposure": exposure.get(int(p.fixture_id)) or [],
            "play_id": int(p.id), "fixture_id": int(p.fixture_id), "day": v.day.isoformat(),
            "market": market_text(p.specialist),
            "pick": legs.get("pick_label") or p.label, "probability": p.probability, "result": p.result,
            "shown": p.status == STATUS_CONS_SHOWN, "verdict": v.verdict, "reason": v.reason, "note": v.note,
        })
    return out


def trial(db: Session) -> dict[str, Any]:
    """Stato della prova su tutti i giudizi."""
    return trial_from_rows(_verdict_rows(db))


def verdict_list(db: Session, date_from: date, date_to: date) -> dict[str, Any]:
    """Giudizi di un periodo con l'esito delle giocate e la sintesi per partita: per rivedere dopo le partite dove il
    modello e l'analista hanno visto giusto."""
    rows = _verdict_rows(db, date_from, date_to)
    from app.models.cecchino_v4 import CecchinoV4Fixture

    fids = sorted({r["fixture_id"] for r in rows})
    reports = _reports_for(db, fids)
    names = {}
    if fids:
        for f in db.execute(select(CecchinoV4Fixture).where(CecchinoV4Fixture.id.in_(fids))).scalars():
            names[int(f.id)] = f"{f.home_team} - {f.away_team}"
    fixtures = []
    for fid in fids:
        rep = reports.get(fid)
        fixtures.append({
            "fixture_id": fid, "match": names.get(fid),
            "checks": rep.checks_json if rep is not None else None, "summary": rep.summary if rep is not None else None,
            "verdicts": [{k: v for k, v in r.items() if k not in ("fixture_id", "day")} for r in rows if r["fixture_id"] == fid],
        })
    return {"from": date_from.isoformat(), "to": date_to.isoformat(), "fixtures": fixtures, "trial": trial(db)}


# --- consigli dell'analista: prova (fase 4, 19/12/2026) -----------------------------------------------------------------
_FINISHED = ("FT", "AET", "PEN")  # come pipeline.FINISHED_STATUSES


def proposal_outcome(market_key: str, play: Any, f: Any) -> str | None:
    """Esito di un consiglio: dalla giocata se e' una giocata della partita, altrimenti dalle statistiche della partita
    finita (stesse regole delle giocate di squadra)."""
    if play is not None:
        return play.result
    if f is None or (f.status or "") not in _FINISHED or f.ft_home is None or f.ft_away is None:
        return None
    from app.services.cecchino_v4.selection.settlement import settle

    result = {"ft_home": f.ft_home, "ft_away": f.ft_away, "ht_home": f.ht_home, "ht_away": f.ht_away}
    return settle(market_key, result, f.stats_json)


def judge_proposals(stats: dict[str, Any]) -> tuple[str, str | None, float | None]:
    """(stato, motivo, limite basso): a PROPOSALS_N consigli chiusi promosso se anche nel caso peggiore vincono piu'
    della stima della V5, altrimenti bocciato. Prima: in prova. Nessun minimo di consigli al giorno."""
    low = stats["residual"] - CONS_Z * stats["se"] if stats["n"] and stats["se"] is not None else None
    if stats["n"] >= PROPOSALS_N and low is not None:
        if low > 0:
            return STATE_PASSED, None, low
        return STATE_FAILED, "I consigli dell'analista vincono quanto stima la V5: la lettura non aggiunge nulla ai numeri.", low
    return STATE_TRIAL, None, low


def proposals_trial(db: Session, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
    """Prova dei consigli «giocherei»: scarto medio (vinta - probabilita' della V5) dei consigli attivi chiusi, errore
    per partita, giudizio a PROPOSALS_N. Con date_from anche l'elenco dei consigli del periodo con l'esito."""
    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5AnalystProposal as Pr, CecchinoV5Play

    props = list(db.execute(select(Pr).where(Pr.active.is_(True), Pr.day >= PROPOSALS_FROM).order_by(Pr.day, Pr.fixture_id, Pr.id)).scalars())
    fids = sorted({int(p.fixture_id) for p in props})
    fixtures = {int(f.id): f for f in db.execute(select(CecchinoV4Fixture).where(CecchinoV4Fixture.id.in_(fids))).scalars()} if fids else {}
    pids = sorted({int(p.play_id) for p in props if p.play_id is not None})
    plays = {int(p.id): p for p in db.execute(select(CecchinoV5Play).where(CecchinoV5Play.id.in_(pids))).scalars()} if pids else {}
    rows = []
    for p in props:
        f = fixtures.get(int(p.fixture_id))
        result = proposal_outcome(p.market_key, plays.get(int(p.play_id)) if p.play_id is not None else None, f)
        rows.append({"fixture_id": int(p.fixture_id), "day": p.day.isoformat(), "match": f"{f.home_team} - {f.away_team}" if f else None,
                     "label": p.label, "probability": p.probability, "play_id": p.play_id, "market_key": p.market_key,
                     "perche": p.reason, "result": result})
    closed = [r for r in rows if r["result"] in ("vinta", "persa")]
    stats = group_stats([(r["fixture_id"], float(r["probability"]), r["result"] == "vinta") for r in closed])
    state, reason, low = judge_proposals(stats)
    by_source = {
        name: _public(group_stats([(r["fixture_id"], float(r["probability"]), r["result"] == "vinta") for r in closed if sel(r)]))
        for name, sel in (("giocate_della_v5", lambda r: r["play_id"] is not None), ("linee_scelte", lambda r: r["play_id"] is None))
    }
    out: dict[str, Any] = {
        "summary": {"state": state, "reason": reason, "proposals": len(rows), "closed": len(closed), "needed": PROPOSALS_N,
                    "hit": _r(stats["hit"]), "p_avg": _r(stats["p_avg"]), "residual": _r(stats["residual"]), "residual_low": _r(low)},
        "by_source": by_source,
        "rules": {"needed": PROPOSALS_N, "from": PROPOSALS_FROM.isoformat(), "doc": PROTOCOL["doc"]},
    }
    if date_from is not None:
        end = date_to or date_from
        out["proposals"] = [r for r in rows if date_from.isoformat() <= r["day"] <= end.isoformat()]
    return out


def lettura_for(db: Session, fixture_id: int) -> dict[str, Any] | None:
    """La lettura dell'analista di una partita per la scheda, se c'e'."""
    from app.models.cecchino_v5 import CecchinoV5AnalystReport

    rep = db.execute(select(CecchinoV5AnalystReport).where(CecchinoV5AnalystReport.fixture_id == fixture_id)).scalars().first()
    if rep is None or not getattr(rep, "lettura_json", None):
        return None
    return {**rep.lettura_json, "summary": rep.summary, "at": _rome(rep.updated_at), "checks": rep.checks_json}
