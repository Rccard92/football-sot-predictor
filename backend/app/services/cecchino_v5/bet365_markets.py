"""Mercati che su Bet365 non si possono giocare, campionato per campionato (08/12/2026).

Richiesta dell'utente: il Cecchino deve proporre solo cio' che si gioca su Bet365. Si procede come se tutti i campionati
avessero tutti i mercati, tranne dove l'assenza e' certa (`MISSING`). Per il resto l'utente, quando va a giocare e il
mercato non c'e', lo segnala con il pulsante «Non c'è su Bet365» nella scheda della partita: la segnalazione si salva
(`cecchino_v5_market_reports`) e, quando l'utente lo chiede dalla chat, si legge l'elenco (`summary`), si verifica e si
aggiorna `MISSING`. Niente si cancella: una segnalazione annullata resta, con la data di annullamento.

Un mercato in `MISSING` non si mostra piu' in quel campionato: la giocata si sigilla lo stesso come nascosta (o come
osservata, per i colpi scelti), cosi' il mercato continua a misurarsi.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.cecchino_v4.constants import LEAGUE_BY_CODE
from app.services.cecchino_v5.constants import COLPI_PREFIXES, COLPI_SHOWN_STATUSES, CONS_MARKETS, CONS_PREFIX, STATUS_CONS_SHOWN

# campionato -> mercati della scheda assenti su Bet365. Entra qui solo cio' che e' stato verificato.
MISSING: dict[str, frozenset[str]] = {
    # Serie B: sito letto il 08/12/2026 (Sampdoria-Modena, tutte le schede della partita) e nessuna quota Bet365 su
    # tiri e tiri in porta di squadra in 110 partite dal 01/10/2026; falli e parate assenti da sito e archivio.
    "I2": frozenset({"tiri_squadra", "porta_squadra", "falli_giocatore", "parate"}),
    # Championship: 3 segnalazioni dell'utente sui falli (08/12/2026) e sito letto lo stesso giorno su Millwall-Sheff Utd,
    # Wrexham-Charlton e Swansea-Bolton: in «Bet Builder Max», «Rapide giocatori» e «Cartellini/falli» non ci sono ne'
    # i falli del giocatore ne' le parate. Il fornitore passa una quota Bet365 sulle parate (Swansea-Bolton), ma sul
    # sito italiano la sezione non c'e': conta il sito, perche' e' li' che si gioca.
    "E1": frozenset({"falli_giocatore", "parate"}),
}
# campionato -> mercati segnalati dall'utente ma che sul sito ci sono: dove si trovano. Non si escludono.
PRESENT: dict[str, dict[str, str]] = {
    # Championship, 5 segnalazioni del 08/12/2026: le schede «Tiri» e «Altro» sono vuote, ma le linee ci sono in
    # «Bet Builder Max» (Millwall 1,5-6,5 e totale 4,5-9,5, piu' di e meno di). L'utente ha confermato lo stesso giorno
    # che li' Bet365 accetta anche una sola selezione: il mercato vale quindi anche come singola. Dal 11/12/2026 la regola
    # dei tiri (SHOT_LEAGUES, decisione dell'utente) lo esclude comunque fuori dai cinque campionati maggiori: la riga
    # resta per le giocate gia' sigillate prima.
    "E1": {"porta_squadra": "Bet Builder Max › Totale tiri in porta"},
}
# passo in piu' per le linee di una sola squadra (la sezione si apre sul totale della partita)
PRESENT_TEAM_STEP: dict[str, dict[str, str]] = {
    "E1": {"porta_squadra": "scegli la squadra dal menu"},
}
# Tiri e tiri in porta di squadra (11/12/2026, decisione dell'utente dopo 13 segnalazioni dello stesso giorno su Ligue 2,
# 2. Bundesliga, Segunda, Championship, Belgio, Portogallo, Turchia e un under in Liga): su Bet365 si giocano solo nei
# cinque campionati maggiori, e li' solo come «piu' di». Fuori da questi cinque il mercato si sigilla nascosto (si
# continua a misurare); nei cinque l'«under» non si propone. Vale per la scheda e per singole e multiple.
SHOT_MARKETS: frozenset[str] = frozenset({"tiri_squadra", "porta_squadra"})
SHOT_LEAGUES: frozenset[str] = frozenset({"E0", "SP1", "I1", "D1", "F1"})
OVER_ONLY: dict[str, frozenset[str]] = {code: SHOT_MARKETS for code in SHOT_LEAGUES}
REASON = "Su Bet365 questo mercato non c'è in questo campionato."
REASON_UNDER = "Su Bet365 per questo mercato c'è solo il «più di»."
MARKET_LABELS: dict[str, str] = {key: label for key, label, _kind, _stat in CONS_MARKETS}
COLPI_MARKET = "porta_squadra"  # singole e multiple sono linee sui tiri in porta di squadra


def missing(league_code: str | None, market: str | None) -> bool:
    if not (league_code and market):
        return False
    if market in SHOT_MARKETS and league_code not in SHOT_LEAGUES:
        return True
    return market in MISSING.get(league_code, frozenset())


def direction_of(market_key: str | None) -> str | None:
    """STAT:<stat>:<lato>:<over|under>:<linea> -> over/under; None per le altre chiavi."""
    parts = (market_key or "").split(":")
    return parts[3] if len(parts) == 5 and parts[0] == "STAT" else None


def direction_ok(league_code: str | None, market: str | None, market_key: str | None) -> bool:
    """La direzione della linea si gioca su Bet365? Falso solo per l'«under» dove c'e' solo il «piu' di»."""
    return not (market in OVER_ONLY.get(league_code or "", frozenset()) and direction_of(market_key) == "under")


def playable_cands(league_code: str | None, market: str, cands: list[Any] | None) -> list[Any] | None:
    """Le linee candidate della scheda che su Bet365 si possono giocare (None resta None: partita non stimabile)."""
    if cands is None:
        return None
    return [c for c in cands if direction_ok(league_code, market, c.market_key)]


def present(league_code: str | None, market: str | None) -> str | None:
    """Dove si trova sul sito un mercato segnalato come assente ma verificato presente; None se non e' stato verificato."""
    return PRESENT.get(league_code or "", {}).get(market or "")


def market_of_play(play: Any) -> str | None:
    from app.services.cecchino_v5.scheda import market_of

    return market_of(play.market_key or "")


def where_of_play(play: Any, league_code: str | None = None) -> str | None:
    """Riga «dove si trova su Bet365» di una giocata (dal 08/12/2026, chiesta dall'utente): solo per i mercati verificati
    presenti in un punto del sito diverso da quello atteso. Solo informazione, non cambia la giocata."""
    league, market = league_code or getattr(play, "league_code", None), market_of_play(play)
    where = present(league, market)
    parts = (play.market_key or "").split(":")
    step = PRESENT_TEAM_STEP.get(league or "", {}).get(market or "") if len(parts) == 5 and parts[2] in ("home", "away") else None
    return f"{where} › {step}" if where and step else where


class ReportError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _who(principal: Any) -> tuple[str, str]:
    user = getattr(principal, "user", None)
    if user is None:
        return "admin", "admin"
    return f"u{user.id}", f"{user.first_name} {user.last_name}".strip()[:80]


def reports_for(db: Session, play_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Segnalazione attiva per giocata (l'ultima non annullata, di qualunque utente)."""
    if not play_ids:
        return {}
    from app.models.cecchino_v5 import CecchinoV5MarketReport as R

    out: dict[int, dict[str, Any]] = {}
    for r in db.execute(select(R).where(R.play_id.in_(play_ids), R.cancelled_at.is_(None)).order_by(R.updated_at)).scalars():
        out[int(r.play_id)] = {"by": r.user_label, "at": r.updated_at.isoformat() if r.updated_at else None}
    return out


def safe_reports(db: Session, play_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Come `reports_for`, ma un errore di lettura non rovina la card: senza segnalazioni la scheda resta com'e'."""
    if not play_ids:
        return {}
    try:
        with db.begin_nested():
            return reports_for(db, play_ids)
    except Exception:  # noqa: BLE001
        return {}


def save_report(db: Session, principal: Any, play_id: int, *, cancel: bool = False, now: datetime | None = None) -> dict[str, Any]:
    """Salva (o annulla) la segnalazione «non c'è su Bet365» di chi chiama per una giocata mostrata."""
    from app.models.cecchino_v4 import CecchinoV4Fixture
    from app.models.cecchino_v5 import CecchinoV5MarketReport as R
    from app.models.cecchino_v5 import CecchinoV5Play

    play = db.get(CecchinoV5Play, play_id)
    shown = play is not None and (
        (play.specialist.startswith(CONS_PREFIX) and play.status == STATUS_CONS_SHOWN)
        or (play.specialist.startswith(COLPI_PREFIXES) and play.status in COLPI_SHOWN_STATUSES)
    )
    if play is None or not shown:
        raise ReportError(404, "Giocata non trovata.")
    market = market_of_play(play)
    if market is None:
        raise ReportError(422, "Mercato della giocata non riconosciuto.")
    now = now or datetime.now(timezone.utc)
    key, label = _who(principal)
    row = db.execute(select(R).where(R.play_id == play_id, R.user_key == key)).scalars().first()
    if row is None:
        if cancel:
            raise ReportError(404, "Nessuna segnalazione da annullare.")
        f = db.get(CecchinoV4Fixture, play.fixture_id)
        db.add(R(
            play_id=play_id, fixture_id=play.fixture_id, league_code=(f.league_code if f is not None else play.league_code) or "?",
            market=market, market_key=(play.market_key or "")[:80], label=(play.label or "")[:200],
            user_key=key, user_label=label, created_at=now, updated_at=now, cancelled_at=None,
        ))
    else:
        row.cancelled_at = now if cancel else None
        row.updated_at = now
    db.commit()
    return {"play_id": play_id, "report": reports_for(db, [play_id]).get(play_id)}


def summary(db: Session) -> dict[str, Any]:
    """Elenco per la chat: segnalazioni attive per campionato e mercato, e cosa e' gia' escluso."""
    from app.models.cecchino_v5 import CecchinoV5MarketReport as R

    groups: dict[tuple[str, str], dict[str, Any]] = {}
    cancelled = 0
    for r in db.execute(select(R).order_by(R.updated_at)).scalars():
        if r.cancelled_at is not None:
            cancelled += 1
            continue
        lg = LEAGUE_BY_CODE.get(r.league_code)
        g = groups.setdefault((r.league_code, r.market), {
            "league_code": r.league_code, "competition": lg.competition if lg else r.league_code,
            "market": r.market, "market_label": MARKET_LABELS.get(r.market, r.market),
            "reports": 0, "fixtures": set(), "users": set(), "first": None, "last": None, "examples": [],
            "already_excluded": missing(r.league_code, r.market),
            "verified_present": present(r.league_code, r.market),
        })
        g["reports"] += 1
        g["fixtures"].add(int(r.fixture_id))
        g["users"].add(r.user_label or r.user_key)
        when = r.updated_at.isoformat() if r.updated_at else None
        g["first"] = g["first"] or when
        g["last"] = when
        if len(g["examples"]) < 3:
            g["examples"].append(r.label)
    rows = [
        {**g, "fixtures": len(g["fixtures"]), "users": sorted(g["users"])}
        for g in sorted(groups.values(), key=lambda g: (g["already_excluded"] or bool(g["verified_present"]), g["competition"], g["market"]))
    ]
    return {
        "reports": rows,
        "to_review": sum(1 for g in rows if not g["already_excluded"] and not g["verified_present"]),
        "cancelled": cancelled,
        "excluded": [
            {"league_code": code, "competition": LEAGUE_BY_CODE[code].competition if code in LEAGUE_BY_CODE else code,
             "markets": [{"market": m, "label": MARKET_LABELS.get(m, m)} for m in sorted(markets)]}
            for code, markets in sorted(MISSING.items())
        ],
        "present": [
            {"league_code": code, "competition": LEAGUE_BY_CODE[code].competition if code in LEAGUE_BY_CODE else code,
             "markets": [{"market": m, "label": MARKET_LABELS.get(m, m), "where": where} for m, where in sorted(markets.items())]}
            for code, markets in sorted(PRESENT.items())
        ],
        "shots_rule": {
            "markets": sorted(SHOT_MARKETS), "leagues": sorted(SHOT_LEAGUES), "only": "over",
            "text": "Tiri e tiri in porta di squadra solo in Premier, Liga, Serie A, Bundesliga e Ligue 1, solo «più di» (11/12/2026).",
        },
        "note": "Una segnalazione non esclude da sola il mercato: si verifica e si aggiorna MISSING (assente) o PRESENT "
                "(c'e', con il punto del sito dove si trova) in bet365_markets.py.",
    }
