"""Probabili formazioni SportAPI (06/12/2026): lettura, collegamento all'evento e ai giocatori, job con client finto,
scelta della formazione per i motori giocatori e quanti titolari indovina la probabile."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.models.cecchino_v4 import CecchinoV4Fixture, CecchinoV4PlayerMinutes, CecchinoV4ProbableLineup, CecchinoV4SportApiEvent
from app.services.cecchino_v4.live import probable_lineups as pl
from app.services.sportapi.sportapi_client import SportApiError

NOW = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
KICK = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)
HOME = [f"Mario Rossi{i}" for i in range(11)]
AWAY = [f"Luca Bianchi{i}" for i in range(11)]


def _row(name: str, pid: int, sub: bool = False, pos: str = "M") -> dict:
    return {"player": {"id": pid, "name": name, "shortName": f"{name[0]}. {name.split()[-1]}", "position": pos,
                       "fieldTranslations": {"nameTranslation": {"ar": "x"}}}, "position": pos, "substitute": sub}


def _body(home=HOME, away=AWAY, confirmed=False) -> dict:
    return {
        "confirmed": confirmed,
        "home": {"formation": "4-3-3", "players": [_row(n, 100 + i, pos="G" if i == 0 else "M") for i, n in enumerate(home)] + [_row("Panchina Uno", 199, True)],
                 "missingPlayers": [{"type": "missing", "player": {"id": 150, "name": "Bomber Assente"}, "description": "injury"}]},
        "away": {"formation": "3-5-2", "players": [_row(n, 200 + i) for i, n in enumerate(away)], "missingPlayers": []},
    }


def _event(eid=555, home="AC Milan", away="Inter", ts=KICK) -> dict:
    return {"id": eid, "startTimestamp": int(ts.timestamp()), "homeTeam": {"name": home}, "awayTeam": {"name": away}}


class FakeSportApi:
    def __init__(self, lineups=None, events=None, quota="5000"):
        self.calls, self.quota, self.paths = 0, {}, []
        self._lineups = lineups if lineups is not None else _body()
        self._events = events if events is not None else [_event(), _event(556, "Juventus", "Roma")]
        self._q = quota

    def _hit(self, path):
        self.calls += 1
        self.paths.append(path)
        self.quota = {"x-ratelimit-requests-remaining": self._q}

    def get_unique_tournament_events(self, ut, day):
        self._hit(f"events/{ut}/{day}")
        if self._events == 403:
            raise SportApiError("HTTP 403: calendario")
        if self._events == 404:
            raise SportApiError(f"HTTP 404: api/v1/unique-tournament/{ut}/scheduled-events/{day}/0")
        return {"events": self._events}

    def get_lineups(self, eid):
        self._hit(f"lineups/{eid}")
        if self._lineups == 404:
            raise SportApiError(f"HTTP 404: api/v1/event/{eid}/lineups")
        return self._lineups


def _fixture(db, *, status="non_note", lineups=None) -> CecchinoV4Fixture:
    f = CecchinoV4Fixture(api_fixture_id=9001, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
                          match_date=date(2026, 12, 6), kickoff_at=KICK, status="NS", home_team_api_id=1, away_team_api_id=2,
                          home_team="AC Milan", away_team="Inter", home_team_history="Milan", away_team_history="Inter",
                          lineups_status=status, lineups_json=lineups)
    db.add(f)
    db.flush()
    old = CecchinoV4Fixture(api_fixture_id=9000, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
                            match_date=date(2026, 11, 29), kickoff_at=KICK - timedelta(days=7), status="FT", home_team_api_id=1,
                            away_team_api_id=2, home_team="AC Milan", away_team="Inter")
    db.add(old)
    db.flush()
    for team, names, base in ((1, HOME, 1000), (2, AWAY, 2000)):
        for i, n in enumerate(names):  # API-Football scrive "M. Rossi3": si collega per cognome e iniziale
            db.add(CecchinoV4PlayerMinutes(fixture_id=old.id, team_api_id=team, player_api_id=base + i,
                                           player_name=f"{n[0]}. {n.split()[-1]}", minutes=90, started=True))
    db.commit()
    return f


def test_parse_lineups_reads_starters_bench_missing():
    parsed = pl.parse_lineups(_body())
    assert parsed["confirmed"] is False
    assert len(parsed["home"]["starters"]) == 11 and len(parsed["home"]["bench"]) == 1
    assert parsed["home"]["starters"][0]["pos"] == "G" and parsed["home"]["formation"] == "4-3-3"
    assert parsed["home"]["missing"] == [{"sportapi_id": 150, "name": "Bomber Assente", "short": None, "pos": None, "type": "missing", "reason": "injury"}]
    assert pl.parse_lineups({"confirmed": False, "home": {"players": []}, "away": {"players": []}}) is None
    assert "fieldTranslations" not in str(pl._strip(_body()))


def test_match_event_needs_names_and_time():
    f = type("F", (), {"kickoff_at": KICK, "home_team": "AC Milan", "away_team": "Inter", "home_team_history": "Milan", "away_team_history": "Inter"})
    assert pl.match_event(f, [_event(), _event(556, "Juventus", "Roma")])[0] == 555
    assert pl.match_event(f, [_event(ts=KICK + timedelta(hours=5))]) is None  # troppo lontana
    assert pl.match_event(f, [_event(home="Genoa", ts=KICK + timedelta(hours=1))]) is None  # un nome solo e orario diverso
    assert pl.match_event(f, [_event(home="Genoa")])[0] == 555  # un nome solo ma orario identico
    assert pl.match_event(f, [_event(), _event(557)]) is None  # due eventi uguali: non si sceglie


def test_job_matches_fetches_links_and_refreshes(v4_db):
    f = _fixture(v4_db)
    api = FakeSportApi()
    out = pl.run(v4_db, now=NOW, client=api)
    assert out["matched_new"] == 1 and out["new_snapshots"] == 1 and api.paths == ["events/23/2026-12-06", "lineups/555"]
    row = v4_db.scalars(select(CecchinoV4ProbableLineup)).one()
    assert row.lineups_json["linked"] == {"home": 11, "away": 11}
    assert row.lineups_json["home"]["starters"][3]["id"] == 1003
    lu, source, _ = pl.best_lineup(v4_db, f)
    assert source == "probabile" and len(lu["home"]["starters"]) == 11 and lu["away"]["starters"][0]["id"] == 2000

    # 5 ore al via: ricontrollo ogni ora, non prima
    out = pl.run(v4_db, now=NOW + timedelta(minutes=30), client=api)
    assert out["fetched"] == 0 and api.calls == 2
    # dopo un'ora: stessi titolari -> nessuna riga nuova, solo il controllo
    out = pl.run(v4_db, now=NOW + timedelta(hours=1), client=api)
    assert out["unchanged"] == 1 and v4_db.scalars(select(CecchinoV4ProbableLineup)).all().__len__() == 1
    # cambia un titolare -> riga nuova
    api._lineups = _body(home=HOME[:10] + ["Nuovo Arrivato"])
    out = pl.run(v4_db, now=NOW + timedelta(hours=2), client=api)
    assert out["new_snapshots"] == 1
    lu, source, prob = pl.best_lineup(v4_db, f)
    assert prob.lineups_json["linked"]["home"] == 10 and lu is None  # un titolare non collegato: niente motori


def test_job_stops_on_low_quota_and_waits_after_404(v4_db):
    _fixture(v4_db)
    api = FakeSportApi(lineups=404, quota="100")
    out = pl.run(v4_db, now=NOW, client=api)
    assert out["stopped"].startswith("quota RapidAPI") and api.calls == 1  # solo il calendario
    api = FakeSportApi(lineups=404)
    out = pl.run(v4_db, now=NOW, client=api)
    assert out["no_lineup_yet"] == 1
    out = pl.run(v4_db, now=NOW + timedelta(minutes=15), client=api)
    assert out["fetched"] == 0 and api.calls == 1  # evento gia' collegato, 404 recente: nessuna chiamata
    assert api.paths == ["lineups/555"]
    assert v4_db.scalars(select(CecchinoV4SportApiEvent)).one().event_id == 555


def test_official_wins_and_accuracy_counts_guessed_starters(v4_db):
    f = _fixture(v4_db)
    pl.run(v4_db, now=NOW, client=FakeSportApi())
    official = {
        "home": {"starters": [{"id": 1000 + i, "name": f"x{i}", "pos": "M"} for i in range(9)] + [{"id": 1500, "name": "Altro A", "pos": "M"}, {"id": 1501, "name": "Altro B", "pos": "M"}]},
        "away": {"starters": [{"id": 2000 + i, "name": f"y{i}", "pos": "M"} for i in range(11)]},
        "fetched_at": (NOW + timedelta(hours=4)).isoformat(),
    }
    f.lineups_status, f.lineups_json = "ufficiali", official
    v4_db.commit()
    lu, source, _ = pl.best_lineup(v4_db, f)
    assert source == "ufficiale" and lu is official
    acc = pl.accuracy(v4_db, [f])
    assert acc["rows"][0]["home"] == 9 and acc["rows"][0]["away"] == 11 and acc["avg_per_11"] == 10.0
    # con l'ufficiale non si scarica piu' nulla
    api = FakeSportApi()
    assert pl.run(v4_db, now=NOW + timedelta(hours=4), client=api)["fixtures"] == 0 and api.calls == 0


def test_refresh_every():
    assert pl.refresh_every(600) == timedelta(hours=3)
    assert pl.refresh_every(200) == timedelta(hours=1)
    assert pl.refresh_every(60) == timedelta(minutes=20)


def test_calendar_error_marks_nothing_and_retries_next_run(v4_db):
    _fixture(v4_db)
    api = FakeSportApi(events=403)
    out = pl.run(v4_db, now=NOW, client=api)
    assert out["errors"] == 1 and out["not_found"] == 0
    assert v4_db.scalars(select(CecchinoV4SportApiEvent)).all() == []
    api = FakeSportApi()
    out = pl.run(v4_db, now=NOW + timedelta(minutes=15), client=api)
    assert out["matched_new"] == 1 and api.paths[0] == "events/23/2026-12-06"


def test_empty_calendar_is_retried_without_waiting(v4_db):
    _fixture(v4_db)
    pl.run(v4_db, now=NOW, client=FakeSportApi(events=[]))
    row = v4_db.scalars(select(CecchinoV4SportApiEvent)).one()
    assert row.event_id is None and row.match_json["events"] == 0
    out = pl.run(v4_db, now=NOW + timedelta(minutes=15), client=FakeSportApi())
    assert out["matched_new"] == 1


def test_every_league_has_a_sportapi_id():
    assert set(pl.UNIQUE_TOURNAMENTS) == {"E0", "E1", "E2", "E3", "SP1", "SP2", "I1", "I2", "D1", "D2", "F1", "F2", "N1", "P1", "T1", "B1"}


def test_calendar_404_means_no_matches_that_day(v4_db):
    _fixture(v4_db)
    out = pl.run(v4_db, now=NOW, client=FakeSportApi(events=404))
    assert out["errors"] == 0 and out["not_found"] == 1
    row = v4_db.scalars(select(CecchinoV4SportApiEvent)).one()
    assert row.event_id is None and row.match_json["events"] == 0


def test_every_name_of_a_player_links_and_old_snapshot_is_relinked(v4_db):
    f = _fixture(v4_db)
    pm = v4_db.scalars(select(CecchinoV4PlayerMinutes).where(CecchinoV4PlayerMinutes.player_api_id == 1000)).one()
    pm.player_name = "Mario"  # come "Yuri" per Yuri Berchiche: il nome breve non basta a collegare
    v4_db.commit()
    api = FakeSportApi()
    pl.run(v4_db, now=NOW, client=api)
    row = v4_db.scalars(select(CecchinoV4ProbableLineup)).one()
    assert row.lineups_json["linked"] == {"home": 10, "away": 11}
    assert pl.best_lineup(v4_db, f)[1] is None  # 10 su 11: la V5 non la usa ancora

    other = CecchinoV4Fixture(api_fixture_id=8999, league_code="I1", api_league_id=135, competition="Serie A", season_label="2026/2027",
                              match_date=date(2026, 11, 22), kickoff_at=KICK - timedelta(days=14), status="FT", home_team_api_id=1,
                              away_team_api_id=2, home_team="AC Milan", away_team="Inter")
    v4_db.add(other)
    v4_db.flush()
    v4_db.add(CecchinoV4PlayerMinutes(fixture_id=other.id, team_api_id=1, player_api_id=1000, player_name="Mario Rossi0",
                                      minutes=90, started=True))
    v4_db.commit()
    out = pl.run(v4_db, now=NOW + timedelta(minutes=61), client=api)
    assert out["unchanged"] == 1 and out["relinked"] == 1 and out["new_snapshots"] == 0
    row = v4_db.scalars(select(CecchinoV4ProbableLineup)).one()
    assert row.lineups_json["linked"] == {"home": 11, "away": 11} and row.lineups_json["home"]["starters"][0]["id"] == 1000
    assert pl.best_lineup(v4_db, f)[1] == "probabile"


def test_fold_name_reads_html_entities():
    from app.services.cecchino_v4.live.normalize import fold_name

    assert fold_name("L. O&apos;Nien") == fold_name("L. O'Nien") == "l o nien"
