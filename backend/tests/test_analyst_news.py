"""Notizia dell'ultima ora (Parte B del 16/12/2026): calcoli puri e controlli prima di pubblicare."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.analyst import news as N

NOW = datetime(2026, 12, 18, 19, 0, tzinfo=timezone.utc)


def xi(keeper: int, field: list[int]) -> list[dict]:
    out = [{"id": keeper, "name": f"P{keeper}", "pos": "G"}]
    for pid in field:
        pos = "D" if pid < 20 else "M" if pid < 30 else "F"
        out.append({"id": pid, "name": f"P{pid}", "pos": pos})
    return out


BASE = [11, 12, 13, 14, 21, 22, 23, 24, 31, 32]


def test_habitual_six_of_ten_keeper_seven():
    # 10 gare: portiere 1 in 8, il 2 in 2; i 10 di movimento sempre, il 15 solo 5 volte (non abituale)
    games = [xi(1 if i < 8 else 2, BASE if i % 2 else BASE[:-1] + [15]) for i in range(10)]
    h = N.habitual(games)
    assert h["games"] == 10 and h["keeper"]["id"] == 1 and not h["keepers_alternate"]
    ids = {p["id"] for p in h["players"]}
    assert 1 in ids and 2 not in ids and 15 not in ids and 31 in ids
    assert 32 not in ids  # 32 titolare 5 volte su 10: non abituale


def test_only_last_ten_games_count():
    old = [xi(9, BASE)] * 5  # oltre le ultime 10: non contano
    recent = [xi(1, BASE)] * 10
    h = N.habitual(recent + old)
    assert h["games"] == 10 and h["keeper"]["id"] == 1 and 9 not in {p["id"] for p in h["players"]}


def test_keepers_alternate_no_alarm():
    games = [xi(1 if i % 2 else 2, BASE) for i in range(10)]  # 5 e 5
    h = N.habitual(games)
    assert h["keeper"] is None and h["keepers_alternate"]
    c = N.compare(xi(2, BASE), h)
    assert not c["keeper_missing"] and c["keepers_alternate"] and c["missing_count"] == 0
    assert N.propose(True, {"Casa": c}, {})["answer"] == "no"


def test_missing_habitual_keeper_proposes_with_reason():
    h = N.habitual([xi(1, BASE)] * 10)
    c = N.compare(xi(2, BASE), h)  # gioca il secondo portiere
    assert c["keeper_missing"] and c["missing_count"] == 1 and c["by_role"] == {"portiere": ["P1"]}
    p = N.propose(True, {"Casa": c, "Ospiti": N.compare(xi(1, BASE), h)}, {})
    assert p == {"answer": "formazione_sorpresa", "text": "Casa: manca 1 titolare abituale (portiere P1)"}


def test_two_missing_habituals_by_role_and_one_is_not_enough():
    h = N.habitual([xi(1, BASE)] * 10)
    one = N.compare(xi(1, BASE[:-1] + [40]), h)
    assert one["missing_count"] == 1 and N.propose(True, {"Ospiti": one}, {})["answer"] == "no"
    two = N.compare(xi(1, [40, 12, 13, 14, 21, 22, 23, 24, 31, 41]), h)
    assert two["missing_count"] == 2 and two["by_role"] == {"difensore": ["P11"], "attaccante": ["P32"]}
    assert N.propose(True, {"Ospiti": two}, {})["text"] == "Ospiti: mancano 2 titolari abituali (difensore P11, attaccante P32)"


def test_absences_before_lineups_propose_known_absence():
    h = N.habitual([xi(1, BASE)] * 10)
    inj = N.injured_habituals([{"player_id": 1, "player_name": "P1"}, {"player_id": 99, "player_name": "Riserva"}], h)
    assert inj["keeper_missing"] and inj["missing_count"] == 1
    # formazioni non uscite: conta solo il riquadro A
    assert N.propose(False, {}, {"Casa": inj})["answer"] == "assenza_nota"
    # formazioni uscite ma senza allarme: resta la proposta del riquadro A
    ok = N.compare(xi(1, BASE), h)
    assert N.propose(True, {"Casa": ok}, {"Casa": inj})["answer"] == "assenza_nota"


def test_short_history_never_alarms():
    h = N.habitual([xi(1, BASE)] * 4)
    assert h["short_history"] and h["players"] == [] and h["keeper"] is None
    c = N.compare(xi(2, [40] * 10), h)
    assert c["missing_count"] == 0 and N.propose(True, {"Casa": c}, {})["answer"] == "no"


def test_answer_is_optional_text_included():
    """30/12/2026 (risposta 4 di Giovanni): la domanda e il testo sono facoltativi; una risposta sconosciuta no."""
    assert N.clean_answer(None) is None and N.answer_error({}) is None
    assert N.clean_answer({"answer": "no", "text": "ignorato"}) == {"answer": "no", "text": ""}
    assert N.clean_answer({"answer": "altra"}) == {"answer": "altra", "text": ""}
    assert N.answer_error({"answer": "altra", "text": " "}) is None and "non valida" in N.answer_error({"answer": "boh"})
    assert N.clean_answer({"answer": "formazione_sorpresa", "text": "fuori il portiere titolare"})["answer"] == "formazione_sorpresa"
    assert N.clean_answer({"answer": "boh", "text": "x"}) is None


def _rss(items: list[tuple[str, str, datetime]]) -> str:
    body = "".join(
        f"<item><title>{t} - {s}</title><link>https://news.google.com/rss/articles/{i}</link>"
        f"<pubDate>{d.strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate><source url=\"https://x\">{s}</source></item>"
        for i, (t, s, d) in enumerate(items)
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{body}</channel></rss>'


def test_feed_last_48h_five_titles_without_duplicates():
    h = timedelta(hours=1)
    items = [
        ("Sommi out, gioca il vice", "Fonte X", NOW - 1 * h),
        ("Sommi OUT: gioca il vice!", "Fonte Z", NOW - 2 * h),  # doppione
        ("Verso la gara", "Fonte Y", NOW - 3 * h),
        ("Tre", "A", NOW - 4 * h),
        ("Quattro", "B", NOW - 5 * h),
        ("Cinque", "C", NOW - 6 * h),
        ("Sei", "D", NOW - 7 * h),
        ("Vecchia", "E", NOW - 49 * h),  # oltre 48 ore
    ]
    out = N.parse_feed(_rss(items), NOW)
    assert [i["title"] for i in out["items"]] == ["Sommi out, gioca il vice", "Verso la gara", "Tre", "Quattro", "Cinque"]
    assert out["items"][0]["source"] == "Fonte X" and out["duplicates"] == 1


def test_news_panel_states():
    ok = {"items": [{"title": "t"}], "duplicates": 0}
    empty = {"items": [], "duplicates": 0}
    assert N.news_panel({"Casa": ok, "Ospiti": None})["status"] == N.ST_OK
    assert N.news_panel({"Casa": None, "Ospiti": None})["status_label"] == "errore della fonte"
    assert N.news_panel({"Casa": empty, "Ospiti": empty})["status_label"] == "nessun dato"
    assert N.news_panel({"Casa": empty, "Ospiti": None})["status"] == N.ST_ERROR


def test_feed_url_language_of_the_country():
    assert "hl=it&gl=IT&ceid=IT:it" in N.feed_url("Juve Stabia", "Italy") and "calcio" in N.feed_url("Juve Stabia", "Italy")
    assert "hl=en&gl=GB" in N.feed_url("Al Hilal", "Saudi-Arabia")


# --- «Cerca notizie» sul database (fornitore e Google News finti: nessuna chiamata vera) ----------------------

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.dialects.postgresql import JSONB  # noqa: E402
from sqlalchemy.ext.compiler import compiles  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.models.analyst_extra import AnalystLineup  # noqa: E402
from app.models.analyst_journal import AnalystEntry  # noqa: E402
from app.models.analyst_news import AnalystNewsSearch  # noqa: E402
from app.models.app_user import AppUser  # noqa: E402
from app.models.cecchino_today_fixture import CecchinoTodayFixture  # noqa: E402
from app.services.analyst import news_db as ndb  # noqa: E402
from app.services.analyst.report_16dic import news_rows  # noqa: E402



@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(_type, _compiler, **_kw):  # noqa: ANN001 - le colonne JSONB di Today su sqlite di prova
    return "JSON"


FID = 9001
HOME, AWAY = 101, 202
PAST = {HOME: list(range(8001, 8011)), AWAY: list(range(8101, 8111))}


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for m in (AppUser, CecchinoTodayFixture, AnalystLineup, AnalystNewsSearch, AnalystEntry):
        m.__table__.create(engine)
    s = sessionmaker(bind=engine, expire_on_commit=False)()
    s.add_all([
        AppUser(id=2, email="cri@x.it", first_name="Cristian", last_name="Prova", role="user", password_hash="x", must_change_password=False, is_active=True),
        AppUser(id=3, email="gio@x.it", first_name="Giovanni", last_name="Prova", role="user", password_hash="x", must_change_password=False, is_active=True),
        CecchinoTodayFixture(
            id=1, scan_date=NOW.date(), provider_source="api_football", provider_fixture_id=FID, eligibility_status="eligible",
            home_team_name="Inter", away_team_name="Torino", country_name="Italy", league_name="Serie A", kickoff=NOW + timedelta(hours=1),
            kpi_panel_json={"rows": [{"market_key": "HOME", "quota_book": 1.55}]},
        ),
    ])
    s.commit()
    ndb.clear_cache()
    monkeypatch.setattr(ndb, "calls_today", lambda db, now: 0)
    monkeypatch.setattr(ndb, "coverage", lambda db, fx: {"lineups": True, "injuries": True})
    monkeypatch.setattr(
        ndb, "match_sides",
        lambda db, fx: {"Casa": {"name": "Inter", "api_team": HOME, "past": PAST[HOME]}, "Ospiti": {"name": "Torino", "api_team": AWAY, "past": PAST[AWAY]}},
    )
    yield s
    s.close()


def store_history(db, team, keeper_of=lambda i: 1, field=BASE):
    """10 gare di campionato gia' nel database, dalla piu' recente."""
    for i, fid in enumerate(PAST[team]):
        db.add(AnalystLineup(id=team * 1000 + i, provider_fixture_id=fid, provider_team_id=team, status="ok", starters_json=xi(keeper_of(i), field)))
    db.commit()


def lineup_item(home_xi, away_xi):
    def lu(team, players):
        return {"team": {"id": team}, "formation": "4-4-2", "startXI": [{"player": p} for p in players]}

    return {
        "fixture": {"id": FID, "status": {"short": "NS"}},
        "teams": {"home": {"id": HOME}, "away": {"id": AWAY}},
        "lineups": ([lu(HOME, home_xi), lu(AWAY, away_xi)] if home_xi else []),
        "events": [],
    }


class FakeApi:
    def __init__(self, items=None, injuries=None, fail=()):
        self.items, self.injuries, self.fail, self.calls = items or [], injuries or [], set(fail), []

    def get(self, path, params):
        self.calls.append((path, params.get("ids")))
        if "fixtures" in self.fail:
            raise RuntimeError("giu'")
        return {"response": self.items}

    def get_injuries_by_fixture(self, fid):
        self.calls.append(("injuries", fid))
        if "injuries" in self.fail:
            raise RuntimeError("giu'")
        return self.injuries

    def get_fixture_odds_by_fixture(self, fid):
        self.calls.append(("odds", fid))
        if "odds" in self.fail:
            raise RuntimeError("giu'")
        return [{"odds": "finte"}]


def rss_ok(url):
    return _rss([("Sommi out, gioca il vice", "Fonte X", NOW - timedelta(hours=1))])


def rss_down(url):
    raise TimeoutError("lento")


@pytest.fixture()
def bet365(monkeypatch):
    import app.services.analyst.closing as closing

    monkeypatch.setattr(closing, "book_quotes", lambda items, *a: {"HOME": 1.52} if items else {})


def test_search_lineups_out_missing_keeper_proposes_with_reason(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY, keeper_of=lambda i: 50 + i % 2)  # ospiti: portieri in alternanza
    api = FakeApi(items=[lineup_item(xi(2, BASE), xi(51, BASE))])
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    assert out["lineups_out"] and out["B"]["status_label"] == "dati presenti"
    casa, ospiti = out["B"]["teams"]["Casa"], out["B"]["teams"]["Ospiti"]
    assert casa["keeper_missing"] and casa["missing_count"] == 1 and casa["games"] == 10
    assert ospiti["keepers_alternate"] and not ospiti["keeper_missing"] and ospiti["missing_count"] == 0
    assert out["proposal"] == {"answer": "formazione_sorpresa", "text": "Casa: manca 1 titolare abituale (portiere P1)"}
    assert out["quota"] == 1.52 and out["quota_source"] == "bet365" and out["bookmaker"] == "Bet365"
    assert out["C"]["status"] == N.ST_OK and out["A"]["status"] == N.ST_EMPTY
    # storico gia' nel database: una sola chiamata fixtures con la sola gara
    assert ("fixtures", str(FID)) in api.calls and len(api.calls) == 3
    row = db.get(AnalystNewsSearch, out["search_id"])
    assert row.user_id == 2 and row.summary_json["panels"] == {"A": "nessun_dato", "B": "dati_presenti", "C": "dati_presenti"}


def test_search_before_lineups_and_injured_keeper_proposes_known_absence(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    api = FakeApi(items=[lineup_item(None, None)], injuries=[{"team": {"id": HOME}, "player": {"id": 1, "name": "P1", "type": "Missing Fixture", "reason": "Injury"}}])
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    assert not out["lineups_out"] and out["B"]["status_label"] == "nessun dato"
    assert out["B"]["note"] == "non ancora uscite alle 20:00"  # 20/12/2026: ora italiana della lettura (dentro l'ultima ora)
    a = out["A"]["teams"]["Casa"][0]
    assert out["A"]["status"] == N.ST_OK and a["habitual"] and a["role"] == "portiere" and a["reason"] == "Injury"
    assert out["proposal"]["answer"] == "assenza_nota" and "portiere P1" in out["proposal"]["text"]


def test_not_covered_league_and_rss_down_never_block(db, monkeypatch, bet365):
    monkeypatch.setattr(ndb, "coverage", lambda db, fx: {"lineups": False, "injuries": False})
    api = FakeApi()
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_down)
    assert out["A"]["status_label"] == "campionato non coperto" and out["B"]["status_label"] == "campionato non coperto"
    assert out["C"]["status_label"] == "errore della fonte"
    assert out["proposal"] == {"answer": "no", "text": ""}
    # nessuna chiamata per formazioni o assenze; la quota si legge lo stesso
    assert [c[0] for c in api.calls] == ["odds"] and out["quota"] == 1.52


def test_provider_down_shows_source_error_and_morning_quota(db):
    store_history(db, HOME)
    store_history(db, AWAY)
    api = FakeApi(fail={"fixtures", "injuries", "odds"})
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    assert out["A"]["status"] == N.ST_ERROR and out["B"]["status"] == N.ST_ERROR and out["C"]["status"] == N.ST_OK
    assert out["quota"] == 1.55 and out["quota_source"] == "mattino"


def test_daily_cap_no_calls(db, monkeypatch):
    monkeypatch.setattr(ndb, "calls_today", lambda db, now: ndb.DAILY_CALL_CAP)
    api = FakeApi()
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    assert api.calls == [] and out["A"]["note"] == "tetto giornaliero di chiamate raggiunto" and out["quota_source"] == "mattino"


def test_missing_history_fetched_in_the_same_call(db, monkeypatch, bet365):
    store_history(db, AWAY)
    stored = []
    monkeypatch.setattr(ndb, "store_items", lambda db, items, asked: stored.append(sorted(asked)) or 0)
    api = FakeApi(items=[lineup_item(xi(1, BASE), xi(1, BASE))])
    ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    ids = [c[1] for c in api.calls if c[0] == "fixtures"]
    assert len(ids) == 1 and ids[0].split("-")[0] == str(FID) and len(ids[0].split("-")) == 11
    assert stored == [PAST[HOME]]


def test_cache_five_minutes_per_fixture(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    api = FakeApi(items=[lineup_item(xi(1, BASE), xi(1, BASE))])
    fx = db.get(CecchinoTodayFixture, 1)
    ndb.search(db, 2, fx, "HOME", NOW, client=api, fetch_rss=rss_ok)
    ndb.search(db, 3, fx, "HOME", NOW, client=api, fetch_rss=rss_ok)
    assert len(api.calls) == 3  # il secondo analista non spende chiamate


def test_save_copies_search_of_same_analyst_and_fixture(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    api = FakeApi(items=[lineup_item(xi(2, BASE), xi(1, BASE))])
    out = ndb.search(db, 2, db.get(CecchinoTodayFixture, 1), "HOME", NOW, client=api, fetch_rss=rss_ok)
    with pytest.raises(ValueError, match="Notizia dell'ultima ora"):
        ndb.news_for_save(db, {"answer": "boh"}, 2, 1, "HOME", NOW)
    kept = ndb.news_for_save(db, {"answer": "formazione_sorpresa", "text": "fuori il portiere titolare", "search_id": out["search_id"]}, 2, 1, "HOME", NOW)
    assert kept["version"] == "notizia v1" and not kept["changed"] and kept["search"]["quota"] == 1.52 and kept["search"]["lineups_out"]
    changed = ndb.news_for_save(db, {"answer": "no", "search_id": out["search_id"]}, 2, 1, "HOME", NOW)
    assert changed["changed"] and changed["proposal"]["answer"] == "formazione_sorpresa"
    # ricerca di un altro analista o di un'altra partita: non vale
    assert ndb.news_for_save(db, {"answer": "no", "search_id": out["search_id"]}, 3, 1, "HOME", NOW)["search"] is None
    assert ndb.news_for_save(db, {"answer": "no", "search_id": out["search_id"]}, 2, 99, "HOME", NOW)["search"] is None
    # altro segno: la quota al clic non vale per questa giocata
    other = ndb.news_for_save(db, {"answer": "no", "search_id": out["search_id"]}, 2, 1, "AWAY", NOW)
    assert other["search"]["quota"] is None and other["search"]["quota_note"]
    # senza ricerca la giocata si salva lo stesso
    assert ndb.news_for_save(db, {"answer": "no"}, 2, 1, "HOME", NOW)["search"] is None


def test_monthly_rows_by_answer():
    def e(eid, uid, answer, outcome, quota, profit_units, closing_quota=None, closing_prob=None, click=None, clv=None):
        return AnalystEntry(
            id=eid, user_id=uid, match_date=NOW.date(), outcome=outcome, quota=quota, profit_units=profit_units, minutes_spent=0,
            closing_quota=closing_quota, closing_prob=closing_prob, clv=clv,
            news_json={"answer": answer, "search": {"quota": click} if click else None},
        )

    rows = [
        e(1, 2, "no", "won", 2.0, 1.0, closing_quota=1.9, closing_prob=0.5, click=2.0, clv=0.05),
        e(2, 2, "no", "lost", 2.0, -1.0, closing_quota=2.0, closing_prob=0.5, click=2.1, clv=-0.02),
        e(3, 3, "formazione_sorpresa", "won", 3.0, 2.0, closing_quota=2.5, closing_prob=0.4, click=2.8, clv=0.2),
        AnalystEntry(id=4, user_id=2, match_date=NOW.date(), outcome="won", quota=1.5, profit_units=0.5, minutes_spent=0, news_json=None),
    ]
    out = news_rows(rows, {1: (10.0, 10.0), 2: (10.0, -10.0), 3: (5.0, 10.0)}, {2: "Cristian", 3: "Giovanni"})
    assert len(out) == 12 and {r["user_name"] for r in out} == {"Cristian", "Giovanni", "Tutti"}
    tutti_no = next(r for r in out if r["user_name"] == "Tutti" and r["answer"] == "no")
    assert tutti_no["entries"] == 2 and tutti_no["won"] == 1 and tutti_no["avg_quota"] == 2.0 and tutti_no["expected_wins"] == 1.0
    assert tutti_no["profit"] == 0.0 and tutti_no["roi_pct"] == 0.0 and tutti_no["clv_avg_pct"] == 1.5
    # quota al clic contro chiusura: (2.0/1.9 - 1 + 2.1/2.0 - 1) / 2
    assert tutti_no["click_n"] == 2 and tutti_no["click_vs_closing_pct"] == round(100 * ((2.0 / 1.9 - 1) + (2.1 / 2.0 - 1)) / 2, 2)
    assert tutti_no["small_sample"] and tutti_no["user_id"] is None
    gio = next(r for r in out if r["user_name"] == "Giovanni" and r["answer"] == "formazione_sorpresa")
    assert gio["entries"] == 1 and gio["profit"] == 10.0 and gio["label"] == "Formazione a sorpresa"
    # la giocata senza domanda nuova non conta; le righe vuote ci sono lo stesso (4 risposte)
    assert sum(r["entries"] for r in out if r["user_name"] == "Tutti") == 3
    assert [r["label"] for r in out if r["user_name"] == "Cristian"] == ["No", "Assenza già nota", "Formazione a sorpresa", "Altra notizia"]


# --- 20/12/2026: ricerca da sola, una per gara e per giorno, quota riletta al salvataggio -----------------------------


def test_one_search_per_match_per_day_shared(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    api = FakeApi(items=[lineup_item(xi(2, BASE), xi(1, BASE))])
    fx = db.get(CecchinoTodayFixture, 1)
    first = ndb.search(db, 2, fx, "HOME", NOW, client=api, fetch_rss=rss_ok)
    ndb.clear_cache()  # anche senza la cache di 5 minuti: la ricerca del giorno si riusa
    calls = len(api.calls)
    later = ndb.search(db, 3, fx, "AWAY", NOW + timedelta(hours=2), client=api, fetch_rss=rss_ok)
    assert len(api.calls) == calls and not first["failed"]
    assert later["shared_from"] == first["search_id"] and later["search_id"] != first["search_id"]
    assert later["B"] == first["B"] and later["proposal"] == first["proposal"] and later["at"] == first["at"]
    # la copia vale per il secondo analista al salvataggio, senza i riquadri dentro la giocata
    saved = ndb.news_for_save(db, {"answer": "no", "search_id": later["search_id"]}, 3, 1, "AWAY", NOW)
    assert saved["search_id"] == later["search_id"] and "full" not in saved["search"]
    # il giorno dopo si cerca di nuovo
    ndb.search(db, 2, fx, "HOME", NOW + timedelta(days=1), client=api, fetch_rss=rss_ok)
    assert len(api.calls) > calls


def test_failed_search_is_not_shared(db):
    store_history(db, HOME)
    store_history(db, AWAY)
    fx = db.get(CecchinoTodayFixture, 1)
    down = ndb.search(db, 2, fx, "HOME", NOW, client=FakeApi(fail={"fixtures", "injuries", "odds"}), fetch_rss=rss_ok)
    assert down["failed"] and down["shared_from"] is None
    ndb.clear_cache()
    api = FakeApi(items=[lineup_item(xi(1, BASE), xi(1, BASE))])
    again = ndb.search(db, 2, fx, "HOME", NOW + timedelta(minutes=10), client=api, fetch_rss=rss_ok)
    assert again["shared_from"] is None and api.calls  # «Cerca di nuovo» rifa' la ricerca


def test_quota_now_reads_chosen_sign_or_morning(db, monkeypatch):
    import app.services.analyst.closing as closing

    monkeypatch.setattr(closing, "book_quotes", lambda items, *a: {"HOME": 1.52, "AWAY": 6.4} if items else {})
    fx = db.get(CecchinoTodayFixture, 1)
    api = FakeApi()
    assert ndb.quota_now(db, fx, "AWAY", NOW, client=api)["quota"] == 6.4  # il segno nuovo, non quello della ricerca
    q = ndb.quota_now(db, fx, "HOME", NOW, client=api)
    assert (q["quota"], q["source"], q["bookmaker"]) == (1.52, "bet365", "Bet365")
    ndb.clear_cache()
    morning = ndb.quota_now(db, fx, "HOME", NOW, client=FakeApi(fail={"odds"}))
    assert (morning["quota"], morning["source"]) == (1.55, "mattino")
    monkeypatch.setattr(ndb, "calls_today", lambda db, now: ndb.DAILY_CALL_CAP)
    ndb.clear_cache()
    assert ndb.quota_now(db, fx, "HOME", NOW)["source"] == "mattino"  # oltre il tetto nessuna chiamata
    saved = ndb.news_for_save(db, {"answer": "no"}, 2, 1, "HOME", NOW, quota_save=q)
    assert (saved["quota_save"], saved["quota_save_source"]) == (1.52, "bet365")


def test_monthly_click_uses_quota_at_save():
    e = AnalystEntry(
        id=1, user_id=2, match_date=NOW.date(), outcome="won", quota=2.0, profit_units=1.0, minutes_spent=0, closing_quota=2.0,
        market_key="HOME", news_json={"answer": "no", "quota_save": 2.2, "search": {"quota": 1.9}},
    )
    row = next(r for r in news_rows([e], {}, {2: "Cristian"}) if r["answer"] == "no" and r["user_id"] == 2)
    assert row["click_n"] == 1 and row["click_vs_closing_pct"] == 10.0


# --- 20/12/2026 (risposte di Giovanni): formazioni solo nell'ultima ora, una rilettura sola ---------------------------


class CountingRss:
    def __init__(self):
        self.calls = 0

    def __call__(self, url):
        self.calls += 1
        return rss_ok(url)


def test_before_last_hour_no_lineup_call_then_one_refresh(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    fx = db.get(CecchinoTodayFixture, 1)
    fx.kickoff = NOW + timedelta(hours=3)
    db.commit()
    injured = [{"team": {"id": HOME}, "player": {"id": 1, "name": "P1", "type": "Missing Fixture", "reason": "Injury"}}]
    api = FakeApi(items=[lineup_item(xi(2, BASE), xi(1, BASE))], injuries=injured)
    rss = CountingRss()
    # alle 20:00 italiane, tre ore prima: assenze (A) e notizie (C) si', la formazione della gara non si chiede
    first = ndb.search(db, 2, fx, "HOME", NOW, client=api, fetch_rss=rss)
    assert ("fixtures", str(FID)) not in api.calls and ("injuries", FID) in api.calls
    assert not first["lineups_out"] and first["B"]["status"] == N.ST_EMPTY and not first["failed"]
    assert first["B"]["note"] == "non ancora uscite: si rileggono una volta nell'ultima ora prima del via"
    assert first["A"]["status"] == N.ST_OK and first["proposal"]["answer"] == "assenza_nota" and "_absences" not in first
    # due ore dopo, sempre fuori dall'ultima ora: copia, nessuna chiamata
    ndb.clear_cache()
    n = len(api.calls)
    copy = ndb.search(db, 3, fx, "HOME", NOW + timedelta(hours=1, minutes=50), client=api, fetch_rss=rss)
    assert copy["shared_from"] == first["search_id"] and len(api.calls) == n
    # 40 minuti prima del via, prima apertura dentro l'ultima ora: si rilegge la sola formazione
    rss_before = rss.calls
    fresh = ndb.search(db, 3, fx, "HOME", NOW + timedelta(hours=2, minutes=20), client=api, fetch_rss=rss)
    new_calls = api.calls[n:]
    assert ("fixtures", str(FID)) in new_calls and not any(c[0] == "injuries" for c in new_calls) and rss.calls == rss_before
    assert fresh["shared_from"] is None and fresh["refreshed_from"] == first["search_id"] and fresh["lineups_out"]
    assert fresh["A"] == first["A"] and fresh["C"] == first["C"] and fresh["B"]["status"] == N.ST_OK
    assert fresh["proposal"]["answer"] == "formazione_sorpresa"  # formazione uscita: manca il portiere abituale
    # chi apre dopo riceve la rilettura, senza chiamate; chi aveva gia' cercato tiene la sua
    ndb.clear_cache()
    m = len(api.calls)
    after = ndb.search(db, 2, fx, "HOME", NOW + timedelta(hours=2, minutes=40), client=api, fetch_rss=rss)
    assert after["shared_from"] == fresh["search_id"] and len(api.calls) == m
    assert db.get(AnalystNewsSearch, first["search_id"]).summary_json["lineups_out"] is False


def test_refresh_without_lineups_says_when_and_is_not_redone(db, bet365):
    store_history(db, HOME)
    store_history(db, AWAY)
    fx = db.get(CecchinoTodayFixture, 1)
    fx.kickoff = NOW + timedelta(hours=3)
    db.commit()
    api = FakeApi(items=[lineup_item(None, None)])
    ndb.search(db, 2, fx, "HOME", NOW, client=api, fetch_rss=rss_ok)
    ndb.clear_cache()
    late = ndb.search(db, 2, fx, "HOME", NOW + timedelta(hours=2, minutes=30), client=api, fetch_rss=rss_ok)
    assert late["refreshed_from"] is not None and late["B"]["note"] == "non ancora uscite alle 22:30"
    ndb.clear_cache()
    n = len(api.calls)
    again = ndb.search(db, 3, fx, "HOME", NOW + timedelta(hours=2, minutes=45), client=api, fetch_rss=rss_ok)
    assert again["shared_from"] == late["search_id"] and len(api.calls) == n  # non si rifa' piu'
