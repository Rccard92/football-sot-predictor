"""Notizia dell'ultima ora (Parte B del prompt unico del 16/12/2026, docs/regole/REGOLE_16DIC_2026.md).

Solo calcoli puri, senza database e senza rete:
- titolari abituali: titolare in almeno 6 delle ultime 10 gare di campionato giocate prima della gara;
- portiere abituale: almeno 7 su 10; se nessuno ci arriva, «portieri in alternanza» (nessun allarme);
- confronto degli 11 titolari ufficiali con gli abituali, diviso per ruolo;
- risposta proposta: manca il portiere abituale, oppure mancano 2 o piu' titolari abituali -> «Formazione a sorpresa»
  (formazioni uscite) o «Assenza già nota» (assenza dal riquadro A); altrimenti «No»;
- titoli di Google News RSS: ultime 48 ore, 5 per squadra, senza doppioni. Non si riassumono.
"""

from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Iterable

VERSION = "notizia v1"

ANSWERS: list[dict[str, str]] = [
    {"key": "no", "label": "No"},
    {"key": "assenza_nota", "label": "Assenza già nota"},
    {"key": "formazione_sorpresa", "label": "Formazione a sorpresa"},
    {"key": "altra", "label": "Altra notizia"},
]
ANSWER_LABELS = {a["key"]: a["label"] for a in ANSWERS}
TEXT_MIN = 3

HABITUAL_OF = 10
HABITUAL_MIN = 6
KEEPER_MIN = 7
PROPOSE_MISSING = 2

# stato di ogni riquadro (sempre scritto in alto)
ST_OK = "dati_presenti"
ST_EMPTY = "nessun_dato"
ST_NOT_COVERED = "non_coperto"
ST_ERROR = "errore_fonte"
ST_LABELS = {
    ST_OK: "dati presenti",
    ST_EMPTY: "nessun dato",
    ST_NOT_COVERED: "campionato non coperto",
    ST_ERROR: "errore della fonte",
}

ROLES = {"G": "portiere", "D": "difensore", "M": "centrocampista", "F": "attaccante"}
ROLE_ORDER = ["G", "D", "M", "F"]
ROLE_SHORT = {"G": "POR", "D": "DIF", "M": "CEN", "F": "ATT"}

NEWS_HOURS = 48
NEWS_PER_TEAM = 5


def clean_answer(raw: Any) -> dict[str, Any] | None:
    """La risposta della domanda unica: None se manca o non e' valida (la giocata allora non si salva)."""
    if not isinstance(raw, dict):
        return None
    key = str(raw.get("answer") or "").strip()
    if key not in ANSWER_LABELS:
        return None
    text = str(raw.get("text") or "").strip()[:300]
    if key != "no" and len(text) < TEXT_MIN:
        return None
    return {"answer": key, "text": text if key != "no" else ""}


def answer_error(raw: Any) -> str | None:
    if not isinstance(raw, dict) or str(raw.get("answer") or "").strip() not in ANSWER_LABELS:
        return "Rispondi alla domanda «Notizia dell'ultima ora?»"
    if str(raw.get("answer")).strip() != "no" and len(str(raw.get("text") or "").strip()) < TEXT_MIN:
        return "Scrivi in una riga qual è la notizia"
    return None


# --- titolari abituali ------------------------------------------------------------------------------------------


def _pos(p: dict[str, Any]) -> str:
    pos = str(p.get("pos") or "").strip().upper()[:1]
    return pos if pos in ROLES else ""


def habitual(past_xis: list[list[dict[str, Any]]]) -> dict[str, Any]:
    """past_xis: gli 11 titolari delle gare di campionato prima di questa, dalla piu' recente. Si guardano le ultime 10.

    Torna i titolari abituali (>= 6 presenze da titolare), il portiere abituale (>= 7) o «portieri in alternanza».
    Con meno di 6 gare nello storico nessuno puo' arrivare a 6: lo si scrive (storico corto) e non si danno allarmi.
    """
    games = [xi for xi in past_xis if xi][:HABITUAL_OF]
    starts: Counter[int] = Counter()
    info: dict[int, dict[str, Any]] = {}
    keeper_starts: Counter[int] = Counter()
    for xi in games:
        seen: set[int] = set()
        for p in xi:
            pid = p.get("id")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            starts[pid] += 1
            pos = _pos(p)
            prev = info.get(pid)
            # il ruolo piu' recente vince (le gare arrivano dalla piu' recente)
            if prev is None:
                info[pid] = {"id": pid, "name": p.get("name") or "", "pos": pos}
            if pos == "G":
                keeper_starts[pid] += 1
    players = [
        {**info[pid], "starts": n}
        for pid, n in starts.items()
        if n >= HABITUAL_MIN
    ]
    players.sort(key=lambda p: (ROLE_ORDER.index(p["pos"]) if p["pos"] in ROLE_ORDER else 9, -p["starts"], p["name"]))
    keeper = None
    if keeper_starts:
        pid, n = keeper_starts.most_common(1)[0]
        if n >= KEEPER_MIN:
            keeper = {**info[pid], "pos": "G", "starts": n}
    return {
        "games": len(games),
        "short_history": len(games) < HABITUAL_MIN,
        "players": players,
        "keeper": keeper,
        "keepers_alternate": bool(len(games) >= KEEPER_MIN and keeper is None and keeper_starts),
    }


def compare(starters: list[dict[str, Any]] | None, hab: dict[str, Any]) -> dict[str, Any]:
    """Titolari abituali che non sono negli 11 ufficiali, per ruolo, e se manca il portiere abituale."""
    xi_ids = {p.get("id") for p in (starters or []) if p.get("id")}
    keeper = hab.get("keeper")
    missing = [p for p in hab.get("players") or [] if p["id"] not in xi_ids]
    # il portiere abituale conta una volta sola anche se e' fra gli abituali di movimento
    keeper_missing = bool(keeper and keeper["id"] not in xi_ids)
    if keeper_missing and not any(p["id"] == keeper["id"] for p in missing):
        missing.insert(0, keeper)
    by_role: dict[str, list[str]] = {}
    for p in missing:
        role = ROLES.get(p["pos"], "altro")
        by_role.setdefault(role, []).append(p["name"])
    return {
        "missing": [{"id": p["id"], "name": p["name"], "pos": p["pos"], "role": ROLES.get(p["pos"], "altro"), "keeper": bool(keeper and p["id"] == keeper["id"])} for p in missing],
        "missing_count": len(missing),
        "by_role": by_role,
        "keeper": keeper,
        "keeper_missing": keeper_missing,
        "keepers_alternate": bool(hab.get("keepers_alternate")),
        "games": hab.get("games", 0),
        "short_history": bool(hab.get("short_history")),
    }


def _names(missing: list[dict[str, Any]]) -> str:
    return ", ".join(f"{'portiere' if m.get('keeper') else m.get('role') or 'giocatore'} {m['name']}" for m in missing)


def _alarm(c: dict[str, Any]) -> bool:
    return bool(c.get("keeper_missing") or c.get("missing_count", 0) >= PROPOSE_MISSING)


def injured_habituals(injuries: list[dict[str, Any]], hab: dict[str, Any]) -> dict[str, Any]:
    """Gli abituali fra gli infortunati e squalificati del riquadro A (stessa regola: portiere o 2 o piu')."""
    hab_ids = {p["id"]: p for p in hab.get("players") or []}
    keeper = hab.get("keeper")
    if keeper:
        hab_ids.setdefault(keeper["id"], keeper)
    out = []
    for inj in injuries:
        p = hab_ids.get(inj.get("player_id"))
        if p is None:
            continue
        is_keeper = bool(keeper and p["id"] == keeper["id"])
        out.append({"id": p["id"], "name": p["name"] or inj.get("player_name") or "", "pos": p["pos"], "role": ROLES.get(p["pos"], "altro"), "keeper": is_keeper})
    return {"missing": out, "missing_count": len(out), "keeper_missing": any(m["keeper"] for m in out)}


def propose(lineups_out: bool, sides: dict[str, dict[str, Any]], absences: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """sides/absences: {"Casa": confronto, "Ospiti": ...}. Prima le formazioni ufficiali, se sono uscite."""
    if lineups_out:
        for side, c in sides.items():
            if _alarm(c):
                return {"answer": "formazione_sorpresa", "text": _reason(side, c)}
    for side, c in absences.items():
        if _alarm(c):
            return {"answer": "assenza_nota", "text": _reason(side, c)}
    return {"answer": "no", "text": ""}


def _reason(side: str, c: dict[str, Any]) -> str:
    n = c.get("missing_count", 0)
    what = "manca 1 titolare abituale" if n == 1 else f"mancano {n} titolari abituali"
    return f"{side}: {what} ({_names(c.get('missing') or [])})"


# --- Google News RSS ----------------------------------------------------------------------------------------------

# lingua e paese del feed per il paese del campionato; il resto in inglese
_LANG = {
    "italy": ("it", "IT", "calcio"),
    "spain": ("es", "ES", "fútbol"),
    "france": ("fr", "FR", "football"),
    "germany": ("de", "DE", "Fußball"),
    "austria": ("de", "AT", "Fußball"),
    "switzerland": ("de", "CH", "Fußball"),
    "portugal": ("pt-PT", "PT", "futebol"),
    "brazil": ("pt-BR", "BR", "futebol"),
    "netherlands": ("nl", "NL", "voetbal"),
    "belgium": ("nl", "BE", "voetbal"),
    "turkey": ("tr", "TR", "futbol"),
    "argentina": ("es-419", "AR", "fútbol"),
    "mexico": ("es-419", "MX", "fútbol"),
    "chile": ("es-419", "CL", "fútbol"),
    "colombia": ("es-419", "CO", "fútbol"),
    "greece": ("el", "GR", "ποδόσφαιρο"),
    "poland": ("pl", "PL", "piłka nożna"),
    "czech-republic": ("cs", "CZ", "fotbal"),
    "romania": ("ro", "RO", "fotbal"),
    "denmark": ("da", "DK", "fodbold"),
    "norway": ("no", "NO", "fotball"),
    "sweden": ("sv", "SE", "fotboll"),
}


def feed_params(country: str | None) -> tuple[str, str, str]:
    key = (country or "").strip().lower().replace(" ", "-")
    return _LANG.get(key, ("en", "GB", "football"))


def feed_url(team: str, country: str | None) -> str:
    from urllib.parse import quote_plus

    hl, gl, word = feed_params(country)
    lang = hl.split("-")[0]
    q = quote_plus(f'"{team}" {word} when:2d')
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{lang}"


def _norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def parse_feed(xml_text: str, now: datetime, *, hours: int = NEWS_HOURS, limit: int = NEWS_PER_TEAM) -> dict[str, Any]:
    """Titolo, fonte, ora e link dei piu' recenti nelle ultime 48 ore, senza doppioni (stesso titolo da piu' fonti).

    Google aggiunge « - Fonte» in coda al titolo: si toglie, la fonte sta nel suo campo."""
    root = ET.fromstring(xml_text)
    since = now - timedelta(hours=hours)
    items: list[dict[str, Any]] = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None and src_el.text else ""
        try:
            at = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if at < since or not title or not link.startswith("https://"):
            continue
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].strip()
        items.append({"title": title, "source": source, "at": at, "link": link})
    items.sort(key=lambda i: i["at"], reverse=True)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    dupes = 0
    for i in items:
        k = _norm_title(i["title"])
        if k in seen:
            dupes += 1
            continue
        seen.add(k)
        if len(out) < limit:
            out.append({**i, "at": i["at"].astimezone(timezone.utc).isoformat()})
    return {"items": out, "duplicates": dupes}


def news_panel(per_team: dict[str, dict[str, Any] | None]) -> dict[str, Any]:
    """per_team: {"Casa": parse_feed(...) oppure None se la fonte non ha risposto}."""
    if all(v is None for v in per_team.values()):
        status = ST_ERROR
    elif any(v and v["items"] for v in per_team.values()):
        status = ST_OK
    else:
        status = ST_EMPTY if all(v is not None for v in per_team.values()) else ST_ERROR
    return {
        "status": status,
        "status_label": ST_LABELS[status],
        "teams": {side: (v or {"items": [], "duplicates": 0, "error": True}) for side, v in per_team.items()},
        "duplicates": sum((v or {}).get("duplicates", 0) for v in per_team.values()),
    }


def iter_roles(missing: Iterable[dict[str, Any]]) -> list[str]:
    return [f"{ROLE_SHORT.get(m.get('pos') or '', '')} {m['name']}".strip() for m in missing]
