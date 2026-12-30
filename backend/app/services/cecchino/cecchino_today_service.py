"""Orchestrazione Cecchino Today — discovery manuale giornaliera."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.services.reserve_teams import reserve_in
from app.core.config import get_settings
from app.models import CecchinoTodayFixture, Competition, Fixture
from app.models.cecchino_today_fixture import (
    ELIGIBILITY_DISCOVERED,
    ELIGIBILITY_ELIGIBLE,
    ELIGIBILITY_ERROR,
    ELIGIBILITY_EXCLUDED_CECCHINO_NOT_CALCULABLE,
    ELIGIBILITY_EXCLUDED_CUP,
    ELIGIBILITY_EXCLUDED_DATA_ERROR,
    ELIGIBILITY_EXCLUDED_FRIENDLY,
    ELIGIBILITY_EXCLUDED_INSUFFICIENT_STATS,
    ELIGIBILITY_EXCLUDED_KPI_NOT_CALCULABLE,
    ELIGIBILITY_EXCLUDED_LEAKAGE_FAILED,
    ELIGIBILITY_EXCLUDED_MAPPING,
    ELIGIBILITY_EXCLUDED_MISSING_1X2,
    ELIGIBILITY_EXCLUDED_MISSING_BOOKMAKER,
    ELIGIBILITY_EXCLUDED_MISSING_PICCHETTO,
    ELIGIBILITY_EXCLUDED_STARTED,
    ELIGIBILITY_EXCLUDED_WOMEN,
    ELIGIBILITY_EXCLUDED_YOUTH,
    ELIGIBILITY_EXCLUDED_ZERO_PROBABILITY,
    MATCH_FINISHED,
    MATCH_LIVE,
    MATCH_UPCOMING,
    PROVIDER_API_FOOTBALL,
)
from app.services.api_football_client import (
    ApiFootballClient,
    ApiFootballError,
    ApiFootballQuotaExhausted,
)
from app.services.api_usage_context import ApiUsageContext
from app.services.api_usage_service import (
    build_api_usage_debug_for_fixture,
    get_api_usage_summary,
    read_provider_quota,
)
from app.services.bookmakers.fixture_bookmaker_odds_repository import upsert_selection_odds
from app.services.cecchino.cecchino_bookmaker_odds_detail import build_bookmaker_odds_detail
from app.services.cecchino.cecchino_api_football_odds import parse_api_football_odds_response
from app.services.cecchino.cecchino_bookmaker_sync_service import SLEEP_BETWEEN_CALLS_S
from app.services.cecchino.cecchino_betfair_odds_payload import (
    build_betfair_payload_from_raw,
    build_betfair_payload_from_snapshot,
)
from app.services.cecchino.cecchino_bookmaker_odds_service import load_betfair_odds_payload
from app.services.cecchino.cecchino_constants import (
    CECCHINO_BOOKMAKER,
    CECCHINO_KPI_V2_ACCEPTED_VERSIONS,
    CECCHINO_KPI_V2_VERSION_LEGACY_BETFAIR,
    CECCHINO_TODAY_BOOKMAKERS,
    KEY_AWAY_CONTEXT,
    KEY_AWAY_TOTAL,
    KEY_HOME_CONTEXT,
    KEY_HOME_TOTAL,
    PROVIDER_API_FOOTBALL as BM_PROVIDER,
    STATUS_AVAILABLE,
)
from app.services.cecchino.cecchino_balance_analysis import build_balance_analysis_from_final
from app.services.cecchino.cecchino_current_season_xg import maybe_ensure_xg_for_eligible_row
from app.services.datetime_utils import (
    build_datetime_debug,
    classify_datetime_blocking_reason,
    ensure_datetime_utc,
    is_datetime_error_message,
    safe_isoformat,
    utc_now,
)
from app.services.cecchino.cecchino_goal_intensity_analysis import (
    build_goal_intensity_for_today_row,
)
from app.services.cecchino.cecchino_icm_analysis import build_cecchino_icm_analysis
from app.services.cecchino.cecchino_signal_goal_refs import (
    rebuild_signals_matrix_for_output,
    sample_home_away_split_from_stats,
)
from app.services.cecchino.cecchino_signal_evaluation import evaluate_activations_for_fixture
from app.services.cecchino.cecchino_signal_backfill import sync_signals_for_scan_date
from app.services.cecchino.cecchino_technical_analysis_context import (
    resolve_cecchino_technical_analysis_context,
)
from app.services.cecchino.cecchino_signal_sync import sync_cecchino_signal_activations
from app.services.cecchino.cecchino_picchetti_debug import (
    build_cecchino_picchetti_debug,
    build_picchetti_debug_summary,
)
from app.services.cecchino.cecchino_kpi_panel_v2_betfair import (
    KPI_V2_VERSION,
    build_cecchino_kpi_panel_v2_betfair,
    normalize_kpi_panel_rows,
)
from app.services.cecchino.cecchino_purchasability_snapshot import (
    attach_purchasability_preview_to_output,
    resolve_purchasability_preview_for_detail,
)
from app.services.cecchino.cecchino_purchasability_v2_snapshot import (
    attach_purchasability_preview_v2_to_output,
    build_purchasability_comparison,
    resolve_purchasability_preview_v2_for_detail,
)
from app.services.cecchino.cecchino_purchasability_v3_snapshot import (
    attach_purchasability_preview_v3_to_output,
    resolve_purchasability_preview_v3_for_detail,
)
from app.services.cecchino.cecchino_purchasability_v31_snapshot import (
    attach_purchasability_preview_v31_to_output,
    resolve_purchasability_preview_v31_for_detail,
    resolve_valid_persisted_purchasability_v31,
)
from app.services.cecchino.cecchino_purchasability_v35_snapshot import (
    attach_purchasability_preview_v35_to_output,
    resolve_purchasability_preview_v35_for_detail,
)
from app.services.cecchino.cecchino_purchasability_v35_v2_snapshot import (
    EXISTING_PREVIEW_MISSING,
    attach_purchasability_preview_v35_v2_to_output,
    resolve_purchasability_preview_v35_v2_for_detail,
)
from app.services.cecchino.cecchino_purchasability_v31_hr import (
    build_hr_history_context,
    resolve_hr_by_market_for_fixture,
)
from app.services.cecchino.cecchino_hr_history_cache import (
    get_or_build_hr_history_context,
)
from app.services.cecchino.cecchino_balance_v5_monitoring import (
    attach_balance_v5_monitoring_to_output,
)
from app.services.cecchino.cecchino_fixture_history import (
    build_fixture_contexts,
    build_goal_market_contexts,
)
from app.services.cecchino.cecchino_goal_formulas import build_goal_market_cecchino_odds
from app.services.cecchino.cecchino_selection_keys import MARKET_1X2, MARKET_1X2_FH, MARKET_DC, MARKET_OU, MARKET_OU_FH
from app.services.cecchino.cecchino_service import (
    build_calculation_input_for_fixture,
    calculate_and_persist_for_fixture,
)
from app.services.cecchino.cecchino_today_bookmaker_gate import verify_complete_1x2_odds
from app.services.cecchino.cecchino_today_bootstrap import ensure_competition_and_history, history_needs_refresh
from app.services.cecchino.cecchino_today_reschedule import (
    apply_old_today_rescheduled_postponed,
    assert_post_upsert_invariant,
    parse_provider_kickoff,
    parse_provider_status_short,
    provider_kickoff_moved_to_other_day,
    reconcile_canonical_fixture_from_api,
    today_row_needs_past_kickoff_id_reconciliation,
)
from app.services.cecchino.cecchino_today_competition_filter import is_cecchino_allowed_competition
from app.services.cecchino.cecchino_today_constants import (
    CECCHINO_TODAY_VERSION,
    CECCHINO_CLEANUP_CONFIRM_TOKEN,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_TODAY_TIMEZONE,
    CECCHINO_TODAY_TIMELINE_WINDOW_DAYS,
)
from app.services.cecchino.cecchino_today_display import (
    apply_display_from_api,
    extract_display_assets,
    map_fixture_display_status,
    recommended_prediction_placeholder,
    row_score_payload,
    status_label_for_row,
)
from app.services.cecchino.cecchino_today_fixture_filter import (
    fixture_belongs_to_scan_date,
    is_fixture_not_started,
)
from app.services.cecchino.league_ingest_helpers import recover_session_if_inactive
from app.services.cecchino.cecchino_today_final_eligibility import (
    build_cecchino_debug,
    build_kpi_debug,
    partition_scan_warnings,
    validate_cecchino_today_final_eligibility,
)
from app.services.cecchino.cecchino_today_stats_gate import check_cecchino_today_stats_eligible
from app.services.cecchino.cecchino_today_odds_fetch import (
    STRATEGY_ODDS_FETCH_ERROR,
    enrich_fixture_odds_full_canonical,
    fetch_fixture_odds_for_cecchino_1x2_gate,
    prefetch_day_primary_odds,
    write_negative_odds_cache,
)
from app.services.cecchino.cecchino_today_odds_meta import attach_scan_odds_meta, read_odds_meta
from app.services.cecchino.cecchino_today_eligible_guard import (
    TRANSITION_ELIGIBLE_PRESERVED_REFRESH_FAILED,
    TRANSITION_STARTED_NEVER_ELIGIBLE,
    apply_match_state_only,
    classify_eligible_success_transition,
    freeze_eligible_after_kickoff,
    is_protected_eligible,
    preserve_eligible_snapshot,
    warning_code_for_incoming_status,
)
from app.services.cecchino.cecchino_today_scan_metrics import (
    ScanRunMetrics,
    book_coverage_integrity_warning,
)

logger = logging.getLogger(__name__)

ProgressReporter = Callable[..., None]
SCAN_BATCH_SIZE = 10
# Errori di lettura quote (429/rete): passaggi extra a fine giro, dopo una pausa.
ODDS_FETCH_RETRY_ROUNDS = 2
ODDS_FETCH_RETRY_COOLDOWN_S = 65.0

_BOOK_REASON_TO_STATUS = {
    "missing_bookmaker": ELIGIBILITY_EXCLUDED_MISSING_BOOKMAKER,
    "missing_1x2_market": ELIGIBILITY_EXCLUDED_MISSING_1X2,
}

_COMPETITION_EXCLUDED_STATUSES = frozenset(
    {
        ELIGIBILITY_EXCLUDED_WOMEN,
        ELIGIBILITY_EXCLUDED_CUP,
        ELIGIBILITY_EXCLUDED_FRIENDLY,
        ELIGIBILITY_EXCLUDED_YOUTH,
    },
)

_BOOKMAKER_NAMES = ("Bet365",)  # bookmaker principale (policy v2)


def _mapping_blocking_reasons(exc: Exception) -> list[str]:
    from sqlalchemy.exc import IntegrityError

    reasons = ["league_upsert_error"]
    if isinstance(exc, IntegrityError):
        reasons.append("integrity_error")
    msg = str(exc).lower()
    if "uq_leagues_api_league_id" in msg or "api_league_id" in msg:
        reasons.append("duplicate_league_api_id")
    if "uq_seasons_league_year" in msg:
        reasons.append("duplicate_season")
    if "uq_competitions_key" in msg:
        reasons.append("duplicate_competition_key")
    if "uq_teams_api_team_id" in msg:
        reasons.append("duplicate_team")
    return reasons


def _merge_stats_import_info(
    stats_snapshot: dict[str, Any] | None,
    import_info: list[str],
) -> dict[str, Any] | None:
    if not import_info and not stats_snapshot:
        return stats_snapshot
    merged = dict(stats_snapshot or {})
    existing = list(merged.get("import_info") or [])
    for item in import_info:
        if item not in existing:
            existing.append(item)
    if existing:
        merged["import_info"] = existing
    return merged


def _team_data_problems(db: Session, local_fixture_id: int) -> list[str]:
    """Controllo dei dati delle squadre (vedi analyst/form.py); un errore del controllo non ferma lo scan."""
    try:
        from app.services.analyst.table import fixture_data_problems

        return fixture_data_problems(db, int(local_fixture_id))
    except Exception:  # pragma: no cover - il controllo non deve mai bloccare lo scan
        logger.exception("cecchino_today team data check failed fixture=%s", local_fixture_id)
        return []


def _extract_leakage_status(stats_snapshot: dict[str, Any] | None) -> str:
    if not stats_snapshot:
        return "undefined"
    return str(stats_snapshot.get("leakage_status") or "undefined")


def _persist_post_calc_snapshot(
    db: Session,
    *,
    scan_date: date,
    api_item: dict[str, Any],
    local_fixture_id: int,
    competition_id: int,
    odds_snapshot: dict[str, Any],
    stats_snapshot: dict[str, Any],
    cecchino_output: dict[str, Any] | None,
    kpi_panel: dict[str, Any] | None,
    row_warnings: list[str],
    calc: dict[str, Any],
    leakage_status: str,
    existing_map: dict[int, CecchinoTodayFixture] | None = None,
    run_metrics: ScanRunMetrics | None = None,
    previous_status: str | None = None,
) -> tuple[CecchinoTodayFixture, str]:
    cec_status = str(calc.get("calculation_status") or calc.get("status") or "")
    all_warnings = row_warnings + list(calc.get("warnings") or [])
    import_info, _, _ = partition_scan_warnings(all_warnings)
    stats_with_import = _merge_stats_import_info(stats_snapshot, import_info)

    if calc.get("status") != "ok":
        eligibility_status = ELIGIBILITY_ERROR
        raw_reason = str(calc.get("message") or calc.get("code") or "calculation_error")[:500]
        if is_datetime_error_message(raw_reason):
            blocking_code = classify_datetime_blocking_reason(raw_reason)
            eligibility_reason = raw_reason
            blocking_reasons = [blocking_code]
        else:
            eligibility_reason = raw_reason
            blocking_reasons = [str(calc.get("code") or "calculation_error")]
        stored_warnings: list[str] = []
    else:
        eligibility = validate_cecchino_today_final_eligibility(
            odds_snapshot=odds_snapshot,
            stats_snapshot=stats_with_import,
            cecchino_output=cecchino_output,
            kpi_panel=kpi_panel,
            warnings=all_warnings,
            leakage_status=leakage_status,
            calc_status=cec_status,
        )
        if eligibility.is_eligible:
            eligibility_status = ELIGIBILITY_ELIGIBLE
            eligibility_reason = eligibility.eligibility_reason
            blocking_reasons = []
            stored_warnings = eligibility.warnings
        else:
            eligibility_status = eligibility.eligibility_status
            eligibility_reason = eligibility.eligibility_reason
            blocking_reasons = eligibility.blocking_reasons
            stored_warnings = eligibility.warnings
        if eligibility_status == ELIGIBILITY_ELIGIBLE:
            # 18/11/2026: squadre con dati sbagliati (stesso codice per due squadre) fuori da tutto il tool
            problems = _team_data_problems(db, local_fixture_id)
            if problems:
                eligibility_status = ELIGIBILITY_EXCLUDED_DATA_ERROR
                eligibility_reason = "Dati della squadra da verificare: " + "; ".join(problems)
                blocking_reasons = ["team_data_error"]

    brief = _item_brief(api_item)
    provider_fixture_id = brief["provider_fixture_id"]
    existing = _lookup_today_row(
        db,
        scan_date=scan_date,
        provider_fixture_id=provider_fixture_id,
        existing_map=existing_map,
    )
    was_eligible = previous_status == ELIGIBILITY_ELIGIBLE or is_protected_eligible(existing)
    # i dati sbagliati della squadra escludono anche una gara gia' eleggibile (scan del giorno prima)
    if was_eligible and eligibility_status not in (ELIGIBILITY_ELIGIBLE, ELIGIBILITY_EXCLUDED_DATA_ERROR) and existing is not None:
        outcome = preserve_eligible_snapshot(
            existing,
            reason_code=warning_code_for_incoming_status(eligibility_status),
            incoming_status=eligibility_status,
            api_item=api_item,
            brief=brief,
        )
        if run_metrics is not None:
            run_metrics.protected_snapshot_overwrite_blocked += 1
            run_metrics.record_transition(TRANSITION_ELIGIBLE_PRESERVED_REFRESH_FAILED)
        db.flush()
        if existing_map is not None:
            existing_map[provider_fixture_id] = outcome.row
        return outcome.row, ELIGIBILITY_ELIGIBLE

    row = _upsert_today_snapshot(
        db,
        scan_date=scan_date,
        api_item=api_item,
        eligibility_status=eligibility_status,
        eligibility_reason=eligibility_reason,
        local_fixture_id=local_fixture_id,
        competition_id=competition_id,
        bookmaker_status="ok",
        stats_status="ok" if eligibility_status == ELIGIBILITY_ELIGIBLE else "insufficient",
        cecchino_status=cec_status,
        odds_snapshot=odds_snapshot,
        stats_snapshot=stats_with_import,
        cecchino_output=cecchino_output,
        kpi_panel=kpi_panel,
        warnings=stored_warnings,
        blocking_reasons=blocking_reasons,
        existing_map=existing_map,
        run_metrics=run_metrics,
        previous_status=previous_status,
    )
    if eligibility_status == ELIGIBILITY_ELIGIBLE:
        if run_metrics is not None and run_metrics.defer_xg:
            # profilo xG a fine scansione: prima quote ed eleggibilita' di tutte le partite
            run_metrics.deferred_xg_row_ids.append(int(row.id))
        else:
            maybe_ensure_xg_for_eligible_row(db, row)
        # Segnali KPI con la copia v3/v3.1: riaccesi il 30/12/2026 (Word unico di Giovanni, punto 1). La validazione
        # dell'Acquistabilita' resta congelata dal 05/12/2026: non serve ne' al Diario ne' alla V5
        _maybe_sync_kpi_signals_for_fixture(db, int(row.id))
        if _legacy_modules_enabled():
            _maybe_sync_purchasability_validation_for_fixture(db, int(row.id))
        # Balance V5 resta acceso: il Diario analisi legge cecchino_balance_v5_evaluations (analyst/table.py)
        _maybe_sync_balance_empirical_for_fixture(db, int(row.id))
        if run_metrics is not None:
            run_metrics.record_transition(
                classify_eligible_success_transition(previous_status)
            )
    return row, eligibility_status


def _legacy_modules_enabled() -> bool:
    """Moduli congelati il 05/12/2026 (vedi app/core/legacy_freeze.py)."""
    from app.core.legacy_freeze import legacy_modules_enabled

    return legacy_modules_enabled()


def _maybe_sync_kpi_signals_for_fixture(db: Session, today_fixture_id: int) -> None:
    try:
        from app.services.cecchino.cecchino_kpi_signals import sync_kpi_signals_for_fixture

        sync_kpi_signals_for_fixture(db, today_fixture_id)
    except Exception:
        logger.exception("KPI signals sync skipped fixture_id=%s", today_fixture_id)


def _maybe_sync_purchasability_validation_for_fixture(
    db: Session, today_fixture_id: int
) -> None:
    """Sync coorte validazione Acquistabilità — non bloccante."""
    try:
        from app.services.cecchino.cecchino_purchasability_validation import (
            sync_purchasability_validation_for_fixture,
        )

        with db.begin_nested():
            sync_purchasability_validation_for_fixture(db, int(today_fixture_id))
    except Exception:
        logger.exception(
            "purchasability validation sync skipped fixture_id=%s", today_fixture_id
        )


def _maybe_sync_balance_empirical_for_fixture(
    db: Session, today_fixture_id: int
) -> None:
    """Upsert dataset empirico Balance — non bloccante."""
    try:
        from app.services.cecchino.cecchino_balance_v5_empirical import (
            upsert_balance_empirical_for_fixture_id,
        )

        with db.begin_nested():
            upsert_balance_empirical_for_fixture_id(
                db, int(today_fixture_id), commit=False
            )
    except Exception:
        logger.exception(
            "balance empirical upsert skipped fixture_id=%s", today_fixture_id
        )


def rome_today(tz_name: str = DEFAULT_TODAY_TIMEZONE) -> date:
    return datetime.now(ZoneInfo(tz_name)).date()


def rome_tomorrow(tz_name: str = DEFAULT_TODAY_TIMEZONE) -> date:
    return rome_today(tz_name) + timedelta(days=1)


def resolve_scan_date(scan_date: date | None, tz_name: str = DEFAULT_TODAY_TIMEZONE) -> date:
    if scan_date is not None:
        return scan_date
    return datetime.now(ZoneInfo(tz_name)).date()


def _parse_kickoff(item: dict[str, Any]) -> datetime | None:
    fx = item.get("fixture") or {}
    raw = fx.get("date")
    if not raw:
        return None
    return ensure_datetime_utc(raw, field_name="fixture.date")


def _item_brief(item: dict[str, Any]) -> dict[str, Any]:
    league = item.get("league") or {}
    teams = item.get("teams") or {}
    home = teams.get("home") or {}
    away = teams.get("away") or {}
    fx = item.get("fixture") or {}
    return {
        "provider_fixture_id": int(fx.get("id") or 0),
        "provider_league_id": int(league.get("id") or 0),
        "provider_season": int(league.get("season") or 0),
        "country_name": str(league.get("country") or ""),
        "league_name": str(league.get("name") or ""),
        "home_team_name": str(home.get("name") or ""),
        "away_team_name": str(away.get("name") or ""),
        "kickoff": _parse_kickoff(item),
        "fixture_status": str((fx.get("status") or {}).get("short") or "NS"),
    }


def fetch_today_bookmaker_odds(
    client: ApiFootballClient,
    api_fixture_id: int,
) -> tuple[dict[int, list[dict[str, Any]]], list[str]]:
    """Fetch quote 1X2 Betfair (legacy helper)."""
    odds_by_book: dict[int, list[dict[str, Any]]] = {}
    warnings: list[str] = []
    bid = int(CECCHINO_BOOKMAKER["provider_bookmaker_id"])
    name = str(CECCHINO_BOOKMAKER["name"])
    try:
        odds_by_book[bid] = client.get_fixture_odds(api_fixture_id, bid)
    except ApiFootballError as exc:
        warnings.append(f"fixture {api_fixture_id} {name}: {exc}")
        odds_by_book[bid] = []
    return odds_by_book, warnings


def sync_today_bookmaker_odds(
    db: Session,
    *,
    competition_id: int,
    fixture_id: int,
    api_fixture_id: int,
    odds_by_bookmaker: dict[int, list[dict[str, Any]]],
) -> int:
    """Persiste quote 1X2/DC/OU parsed in fixture_bookmaker_odds."""
    saved = 0
    now = utc_now()
    wanted = [MARKET_1X2, MARKET_1X2_FH, MARKET_DC, MARKET_OU, MARKET_OU_FH]
    for bm in CECCHINO_TODAY_BOOKMAKERS:
        bid = int(bm["provider_bookmaker_id"])
        raw = odds_by_bookmaker.get(bid) or []
        parsed, _ = parse_api_football_odds_response(raw, requested_markets=wanted)
        for pr in parsed:
            upsert_selection_odds(
                db,
                competition_id=competition_id,
                fixture_id=fixture_id,
                provider_source=BM_PROVIDER,
                provider_bookmaker_id=str(bid),
                bookmaker_name=bm["name"],
                normalized_market=pr["normalized_market"],
                selection_key=pr["selection_key"],
                selection_label=pr.get("selection_label"),
                odds_value=pr["odds_value"],
                market_label=pr.get("market_label"),
                provider_fixture_id=api_fixture_id,
                provider_market_id=pr.get("provider_market_id"),
                raw_payload_json=pr.get("raw_payload_json"),
                odds_updated_at=now,
            )
            saved += 1
    return saved


def _lookup_today_row(
    db: Session,
    *,
    scan_date: date,
    provider_fixture_id: int,
    existing_map: dict[int, CecchinoTodayFixture] | None = None,
) -> CecchinoTodayFixture | None:
    if existing_map is not None and provider_fixture_id in existing_map:
        return existing_map[provider_fixture_id]
    return db.scalar(
        select(CecchinoTodayFixture).where(
            CecchinoTodayFixture.scan_date == scan_date,
            CecchinoTodayFixture.provider_source == PROVIDER_API_FOOTBALL,
            CecchinoTodayFixture.provider_fixture_id == provider_fixture_id,
        ),
    )


def _upsert_today_snapshot(
    db: Session,
    *,
    scan_date: date,
    api_item: dict[str, Any],
    eligibility_status: str,
    eligibility_reason: str | None = None,
    local_fixture_id: int | None = None,
    competition_id: int | None = None,
    bookmaker_status: str | None = None,
    stats_status: str | None = None,
    cecchino_status: str | None = None,
    odds_snapshot: dict[str, Any] | None = None,
    stats_snapshot: dict[str, Any] | None = None,
    cecchino_output: dict[str, Any] | None = None,
    kpi_panel: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    blocking_reasons: list[str] | None = None,
    odds_check_status: str | None = None,
    odds_checked_at: datetime | None = None,
    negative_cache_until: datetime | None = None,
    existing_map: dict[int, CecchinoTodayFixture] | None = None,
    run_metrics: ScanRunMetrics | None = None,
    previous_status: str | None = None,
    census_mode: bool = False,
) -> CecchinoTodayFixture:
    brief = _item_brief(api_item)
    provider_fixture_id = brief["provider_fixture_id"]
    existing = _lookup_today_row(
        db,
        scan_date=scan_date,
        provider_fixture_id=provider_fixture_id,
        existing_map=existing_map,
    )

    # Census / demotion: fixture già eligible → solo metadati partita
    was_eligible = is_protected_eligible(existing) or previous_status == ELIGIBILITY_ELIGIBLE
    if existing is not None and was_eligible and (
        census_mode or eligibility_status != ELIGIBILITY_ELIGIBLE
    ):
        if census_mode:
            apply_match_state_only(existing, api_item, brief=brief)
            db.flush()
            if existing_map is not None:
                existing_map[provider_fixture_id] = existing
            return existing
        outcome = preserve_eligible_snapshot(
            existing,
            reason_code=warning_code_for_incoming_status(eligibility_status),
            incoming_status=eligibility_status,
            api_item=api_item,
            brief=brief,
        )
        if run_metrics is not None:
            run_metrics.protected_snapshot_overwrite_blocked += 1
        db.flush()
        if existing_map is not None:
            existing_map[provider_fixture_id] = outcome.row
        return outcome.row

    if existing is None:
        row = CecchinoTodayFixture(
            scan_date=scan_date,
            provider_source=PROVIDER_API_FOOTBALL,
            provider_fixture_id=provider_fixture_id,
        )
        db.add(row)
    else:
        row = existing

    if local_fixture_id is not None or existing is None:
        row.local_fixture_id = local_fixture_id
    if competition_id is not None or existing is None:
        row.competition_id = competition_id
    row.provider_league_id = brief["provider_league_id"]
    row.provider_season = brief["provider_season"]
    row.country_name = brief["country_name"] or None
    row.league_name = brief["league_name"] or None
    row.home_team_name = brief["home_team_name"] or None
    row.away_team_name = brief["away_team_name"] or None
    row.kickoff = brief["kickoff"]
    row.fixture_status = brief["fixture_status"]
    row.eligibility_status = eligibility_status
    row.eligibility_reason = eligibility_reason
    row.bookmaker_status = bookmaker_status
    row.stats_status = stats_status
    row.cecchino_status = cecchino_status
    row.odds_snapshot_json = odds_snapshot
    row.stats_snapshot_json = stats_snapshot
    row.cecchino_output_json = cecchino_output
    row.kpi_panel_json = kpi_panel
    row.raw_fixture_json = api_item
    # xg_profiles_json: non azzerare su upsert — preserva cache profili xG automatici (Fase 53)
    row.warnings_json = warnings or []
    row.blocking_reasons_json = blocking_reasons or []
    if odds_check_status is not None:
        row.odds_check_status = odds_check_status
    if odds_checked_at is not None:
        row.odds_checked_at = odds_checked_at
    if negative_cache_until is not None:
        row.negative_cache_until = negative_cache_until
    apply_display_from_api(row, api_item)
    if eligibility_status == ELIGIBILITY_ELIGIBLE and row.match_display_status not in (
        MATCH_LIVE,
        MATCH_FINISHED,
    ):
        row.match_display_status = MATCH_UPCOMING
    db.flush()
    if eligibility_status == ELIGIBILITY_ELIGIBLE and isinstance(cecchino_output, dict) and _legacy_modules_enabled():
        sync_cecchino_signal_activations(db, int(row.id))
    if existing_map is not None:
        existing_map[provider_fixture_id] = row
    return row


def _record_effective_status(
    by_status: dict[str, int],
    run_metrics: ScanRunMetrics,
    *,
    effective_status: str,
    transition: str | None = None,
) -> None:
    by_status[effective_status] = by_status.get(effective_status, 0) + 1
    if transition:
        run_metrics.record_transition(transition)


def _preserve_protected_failure(
    row: CecchinoTodayFixture,
    *,
    api_item: dict[str, Any],
    incoming_status: str,
    by_status: dict[str, int],
    run_metrics: ScanRunMetrics,
    existing_map: dict[int, CecchinoTodayFixture] | None = None,
) -> CecchinoTodayFixture:
    brief = _item_brief(api_item)
    outcome = preserve_eligible_snapshot(
        row,
        reason_code=warning_code_for_incoming_status(incoming_status),
        incoming_status=incoming_status,
        api_item=api_item,
        brief=brief,
    )
    run_metrics.protected_snapshot_overwrite_blocked += 1
    _record_effective_status(
        by_status,
        run_metrics,
        effective_status=ELIGIBILITY_ELIGIBLE,
        transition=TRANSITION_ELIGIBLE_PRESERVED_REFRESH_FAILED,
    )
    if existing_map is not None:
        existing_map[int(row.provider_fixture_id)] = outcome.row
    return outcome.row


def build_cecchino_today_report(
    *,
    scan_date: date,
    total: int,
    by_status: dict[str, int],
    warnings: list[str],
    errors: list[str] | None = None,
) -> dict[str, Any]:
    eligible = by_status.get(ELIGIBILITY_ELIGIBLE, 0)
    excluded = {k: v for k, v in by_status.items() if k != ELIGIBILITY_ELIGIBLE}
    top = sorted(excluded.items(), key=lambda x: x[1], reverse=True)[:5]
    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "scan_date": scan_date.isoformat(),
        "fixtures_found": total,
        "total_discovered": total,
        "eligible": eligible,
        "excluded": excluded,
        "excluded_summary": dict(excluded),
        "excluded_total": sum(excluded.values()),
        "top_exclusion_reasons": [{"status": k, "count": v} for k, v in top],
        "warnings": warnings,
        "errors": list(errors or []),
    }


def _emit_progress(
    progress: ProgressReporter | None,
    *,
    current_step: str | None = None,
    progress_current: int | None = None,
    progress_total: int | None = None,
    progress_pct: float | None = None,
    fixtures_found: int | None = None,
    fixtures_checked: int | None = None,
    odds_checked: int | None = None,
    fixtures_censused: int | None = None,
    fixtures_after_competition_gate: int | None = None,
    fixtures_after_bookmaker_gate: int | None = None,
    fixtures_after_stats_gate: int | None = None,
    odds_cache_hits: int | None = None,
    negative_cache_hits: int | None = None,
    api_calls_total: int | None = None,
    api_calls: dict[str, int] | None = None,
    eligible_count: int | None = None,
    excluded_count: int | None = None,
    excluded_summary: dict[str, int] | None = None,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
    provider_items_received: int | None = None,
    provider_out_of_scan_date_skipped: int | None = None,
    fixtures_in_scan_date: int | None = None,
    result_summary: dict[str, Any] | None = None,
) -> None:
    if progress is None:
        return
    payload: dict[str, Any] = {}
    if current_step is not None:
        payload["current_step"] = current_step
    if progress_current is not None:
        payload["progress_current"] = progress_current
    if progress_total is not None:
        payload["progress_total"] = progress_total
    if progress_pct is not None:
        payload["progress_pct"] = progress_pct
    if fixtures_found is not None:
        payload["fixtures_found"] = fixtures_found
    if fixtures_checked is not None:
        payload["fixtures_checked"] = fixtures_checked
    if odds_checked is not None:
        payload["odds_checked"] = odds_checked
    if fixtures_censused is not None:
        payload["fixtures_censused"] = fixtures_censused
    if fixtures_after_competition_gate is not None:
        payload["fixtures_after_competition_gate"] = fixtures_after_competition_gate
    if fixtures_after_bookmaker_gate is not None:
        payload["fixtures_after_bookmaker_gate"] = fixtures_after_bookmaker_gate
    if fixtures_after_stats_gate is not None:
        payload["fixtures_after_stats_gate"] = fixtures_after_stats_gate
    if odds_cache_hits is not None:
        payload["odds_cache_hits"] = odds_cache_hits
    if negative_cache_hits is not None:
        payload["negative_cache_hits"] = negative_cache_hits
    if api_calls_total is not None:
        payload["api_calls_total"] = api_calls_total
    if api_calls is not None:
        payload["api_calls_json"] = dict(api_calls)
    if eligible_count is not None:
        payload["eligible_count"] = eligible_count
    if excluded_count is not None:
        payload["excluded_count"] = excluded_count
    if excluded_summary is not None:
        payload["excluded_summary_json"] = dict(excluded_summary)
    if warnings is not None:
        payload["warnings_json"] = list(warnings)
    if errors is not None:
        payload["errors_json"] = list(errors)
    if provider_items_received is not None:
        payload["provider_items_received"] = provider_items_received
    if provider_out_of_scan_date_skipped is not None:
        payload["provider_out_of_scan_date_skipped"] = provider_out_of_scan_date_skipped
    if fixtures_in_scan_date is not None:
        payload["fixtures_in_scan_date"] = fixtures_in_scan_date
    if result_summary is not None:
        payload["result_summary_json"] = dict(result_summary)
    if payload:
        progress(**payload)


def _run_deferred_xg(
    db: Session,
    run_metrics: ScanRunMetrics,
    *,
    client: ApiFootballClient,
    usage_ctx: ApiUsageContext,
    provider_quota_stopped: bool,
    progress: ProgressReporter | None,
    warnings: list[str],
) -> None:
    """Profili xG delle eleggibili a scansione finita. Mai bloccante; con la quota gia' finita si salta
    (il profilo si calcola all'apertura del dettaglio)."""
    row_ids = list(run_metrics.deferred_xg_row_ids)
    if not row_ids:
        return
    if provider_quota_stopped:
        run_metrics.xg_phase = {"status": "skipped_quota_exhausted", "rows": len(row_ids)}
        return
    from app.services.cecchino.cecchino_xg_statistics_fetch import run_deferred_xg_phase

    _emit_progress(progress, current_step="fetching_xg_statistics")
    try:
        client.set_usage_context(usage_ctx)
        run_metrics.xg_phase = run_deferred_xg_phase(
            db, row_ids, client=client, on_call=run_metrics.count_statistics_call
        )
    except Exception:  # noqa: BLE001 - gli xG non fermano mai la scansione
        logger.exception("xg phase failed rows=%s", len(row_ids))
        recover_session_if_inactive(db)
        run_metrics.xg_phase = {"status": "error", "rows": len(row_ids)}
    if (run_metrics.xg_phase or {}).get("status") == "quota_exhausted":
        warnings.append("xg_phase_quota_exhausted")


def run_scan(
    db: Session,
    *,
    scan_date: date | None = None,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    client: ApiFootballClient | None = None,
    force_rescan: bool = False,
    progress: ProgressReporter | None = None,
    metrics: ScanRunMetrics | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Pipeline completa discovery Cecchino Today."""
    resolved_date = resolve_scan_date(scan_date, timezone)
    now_rome = datetime.now(ZoneInfo(timezone))
    usage_ctx = ApiUsageContext(
        job_id=job_id,
        scan_date=resolved_date,
        record_events=True,
    )
    af_client = client or ApiFootballClient()
    af_client.set_usage_db(db)
    af_client.set_usage_context(usage_ctx)
    warnings: list[str] = []
    errors: list[str] = []
    by_status: dict[str, int] = defaultdict(int)
    run_metrics = metrics or ScanRunMetrics(started_at=time.time())
    if run_metrics.started_at <= 0:
        run_metrics.started_at = time.time()
    run_metrics.defer_xg = True
    bootstrapped_leagues: set[tuple[int, int]] = set()
    provider_quota_stopped = False
    provider_quota_message = (
        "API-Football ha confermato che non sono disponibili altre richieste. "
        "I risultati già elaborati sono stati conservati."
    )
    provider_quota_endpoint: str | None = None
    provider_quota_fixture: int | None = None
    provider_quota_league: int | None = None
    execution_date = datetime.now(ZoneInfo(timezone)).date()
    v31_hr_context: dict[str, Any] | None = None

    _emit_progress(progress, current_step="fetching_fixtures")

    try:
        raw_items = af_client.get_fixtures_by_date(resolved_date.isoformat(), timezone=timezone)
        run_metrics.api_calls["fixtures"] = run_metrics.api_calls.get("fixtures", 0) + 1
        run_metrics.sync_api_calls_total()
    except ApiFootballQuotaExhausted as exc:
        err_report = {
            "status": "provider_quota_exhausted",
            "version": CECCHINO_TODAY_VERSION,
            "scan_date": resolved_date.isoformat(),
            "execution_date": execution_date.isoformat(),
            "diagnostic_code": "provider_quota_exhausted",
            "message": str(exc) or provider_quota_message,
            "stopped_at_endpoint": getattr(exc, "endpoint", None) or "fixtures",
            "stopped_at_fixture": None,
            "fixtures_discovered": 0,
            "fixtures_processed": 0,
            "fixtures_remaining": 0,
            "unprocessed_count": 0,
            "total_discovered": 0,
            "eligible": 0,
            "excluded": {},
            "excluded_total": 0,
            "warnings": [],
            "errors": [str(exc) or provider_quota_message],
        }
        _emit_progress(progress, current_step="provider_quota_exhausted", errors=err_report["errors"])
        return err_report
    except ApiFootballError as exc:
        err_report = {
            "status": "error",
            "version": CECCHINO_TODAY_VERSION,
            "scan_date": resolved_date.isoformat(),
            "execution_date": execution_date.isoformat(),
            "message": str(exc),
            "total_discovered": 0,
            "eligible": 0,
            "excluded": {},
            "warnings": [str(exc)],
            "errors": [str(exc)],
        }
        _emit_progress(progress, current_step="completed", errors=[str(exc)])
        return err_report

    provider_items_received = len(raw_items)
    in_scope_items: list[dict[str, Any]] = []
    out_of_scan_date_examples: list[dict[str, Any]] = []

    for item in raw_items:
        belongs, date_debug = fixture_belongs_to_scan_date(item, resolved_date, timezone)
        if belongs:
            in_scope_items.append(item)
            continue
        if date_debug.get("reason") != "fixture_out_of_scan_date":
            continue
        if len(out_of_scan_date_examples) >= 10:
            continue
        brief = _item_brief(item)
        out_of_scan_date_examples.append(
            {
                "provider_fixture_id": brief["provider_fixture_id"],
                "home": brief["home_team_name"],
                "away": brief["away_team_name"],
                "scan_date": resolved_date.isoformat(),
                "fixture_local_date": date_debug.get("fixture_local_date"),
                "timezone": timezone,
            },
        )

    provider_out_of_scan_date_skipped = provider_items_received - len(in_scope_items)
    fixtures_in_scan_date = len(in_scope_items)
    raw_items = in_scope_items
    total = fixtures_in_scan_date
    run_metrics.fixtures_found = total
    after_filter_count = 0
    fixtures_checked = 0
    odds_checked = 0

    # Prefetch righe esistenti (una query) — nessuna N+1 nei gate
    provider_ids: list[int] = []
    for item in raw_items:
        pid = _item_brief(item)["provider_fixture_id"]
        if pid:
            provider_ids.append(int(pid))
    existing_rows_by_provider_id: dict[int, CecchinoTodayFixture] = {}
    previous_status_by_provider_id: dict[int, str | None] = {}
    if provider_ids:
        fetched = db.scalars(
            select(CecchinoTodayFixture).where(
                CecchinoTodayFixture.scan_date == resolved_date,
                CecchinoTodayFixture.provider_source == PROVIDER_API_FOOTBALL,
                CecchinoTodayFixture.provider_fixture_id.in_(provider_ids),
            ),
        ).all()
        # Evita iterazione infinita su MagicMock nei test unitari
        if isinstance(fetched, (list, tuple)):
            prefetched_rows = list(fetched)
        else:
            prefetched_rows = []
        for row in prefetched_rows:
            existing_rows_by_provider_id[int(row.provider_fixture_id)] = row
            previous_status_by_provider_id[int(row.provider_fixture_id)] = row.eligibility_status
    run_metrics.protected_eligible_total = sum(
        1
        for st in previous_status_by_provider_id.values()
        if st == ELIGIBILITY_ELIGIBLE
    )

    for item in raw_items:
        brief = _item_brief(item)
        pid = int(brief["provider_fixture_id"])
        prev = previous_status_by_provider_id.get(pid)
        _upsert_today_snapshot(
            db,
            scan_date=resolved_date,
            api_item=item,
            eligibility_status=ELIGIBILITY_DISCOVERED,
            eligibility_reason="discovered",
            existing_map=existing_rows_by_provider_id,
            run_metrics=run_metrics,
            previous_status=prev,
            census_mode=True,
        )
    run_metrics.fixtures_censused = total
    db.commit()

    _emit_progress(
        progress,
        current_step="fetching_fixtures",
        fixtures_found=total,
        fixtures_censused=total,
        progress_total=total,
        progress_current=0,
    )

    def _progress_metrics_payload() -> dict[str, Any]:
        run_metrics.sync_api_calls_total()
        excluded_count = sum(v for k, v in by_status.items() if k != ELIGIBILITY_ELIGIBLE)
        live_summary: dict[str, Any] = {
            "api_calls": dict(run_metrics.api_calls),
            "api_calls_total": run_metrics.api_calls_total,
            "api_calls_by_endpoint": dict(run_metrics.api_calls),
            "odds_from_api": run_metrics.odds_from_api,
            "odds_from_cache": run_metrics.odds_from_cache,
            "odds_cache_hits": run_metrics.odds_cache_hits,
            "negative_cache_hits": run_metrics.negative_cache_hits,
            "odds_strategy": dict(run_metrics.odds_strategy),
        }
        live_summary.update(run_metrics.book_coverage_fields())
        return {
            "fixtures_found": total,
            "provider_items_received": provider_items_received,
            "provider_out_of_scan_date_skipped": provider_out_of_scan_date_skipped,
            "fixtures_in_scan_date": fixtures_in_scan_date,
            "fixtures_checked": fixtures_checked,
            "fixtures_censused": run_metrics.fixtures_censused,
            "fixtures_after_competition_gate": run_metrics.fixtures_after_competition_gate,
            "fixtures_after_bookmaker_gate": run_metrics.fixtures_after_bookmaker_gate,
            "fixtures_after_stats_gate": run_metrics.fixtures_after_stats_gate,
            "odds_checked": odds_checked,
            "odds_cache_hits": run_metrics.odds_cache_hits,
            "negative_cache_hits": run_metrics.negative_cache_hits,
            "api_calls_total": run_metrics.api_calls_total,
            "eligible_count": by_status.get(ELIGIBILITY_ELIGIBLE, 0),
            "excluded_count": excluded_count,
            "excluded_summary": {k: v for k, v in by_status.items() if k != ELIGIBILITY_ELIGIBLE},
            "warnings": warnings,
            "errors": errors,
            # Live API + Book coverage (merge shallow in progress reporter).
            "result_summary": live_summary,
        }

    signal_sync_summary = {
        "fixtures": 0,
        "created": 0,
        "updated": 0,
        "deactivated": 0,
        "skipped": 0,
    }

    # Quote del bookmaker primario per l'intera giornata a pagine: evita una chiamata
    # per partita (e i 429 che ne derivano). Le partite non in elenco restano sulla
    # chiamata singola, quindi l'elenco non può escludere nulla.
    day_odds: dict[int, list[dict[str, Any]]] = {}
    if client is None and get_settings().cecchino_day_odds_listing_enabled:
        _emit_progress(progress, current_step="fetching_odds")
        try:
            day_odds, day_odds_info = prefetch_day_primary_odds(
                af_client,
                scan_date=resolved_date,
                timezone_name=timezone,
                metrics=run_metrics,
            )
            run_metrics.day_odds_listing = day_odds_info
        except ApiFootballQuotaExhausted:
            day_odds = {}
        except Exception:
            logger.exception("day odds listing failed scan_date=%s", resolved_date)
            day_odds = {}

    # Partite con quote non lette per errore API (429/rete): nuovo passaggio a fine giro.
    odds_retry_items: list[dict[str, Any]] = []
    odds_retry_round = 0
    work_items: list[dict[str, Any]] = list(raw_items)
    odds_fetch_errors_final = 0

    while work_items:
        if provider_quota_stopped:
            break
        is_retry_round = odds_retry_round > 0
        for item in work_items:
            if not is_retry_round:
                fixtures_checked += 1
            api_fid: int | None = None
            try:
                brief = _item_brief(item)
                api_fid = brief["provider_fixture_id"]
                row_warnings: list[str] = []
                af_client.set_usage_context(usage_ctx.with_fixture(api_fid))
                prev_status = previous_status_by_provider_id.get(int(api_fid))
                protected_row = existing_rows_by_provider_id.get(int(api_fid))
                was_eligible = prev_status == ELIGIBILITY_ELIGIBLE or is_protected_eligible(
                    protected_row
                )

                _emit_progress(
                    progress,
                    current_step="filtering_competitions",
                    progress_current=fixtures_checked,
                    progress_total=total,
                    **_progress_metrics_payload(),
                )

                allowed, excl_status = is_cecchino_allowed_competition(item)
                if not allowed:
                    incoming = excl_status or ELIGIBILITY_EXCLUDED_CUP
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=incoming,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=incoming,
                            eligibility_reason=excl_status,
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[incoming] += 1
                    continue

                if not is_fixture_not_started(item, now_rome):
                    if was_eligible and protected_row is not None:
                        outcome = freeze_eligible_after_kickoff(
                            protected_row,
                            item,
                            brief=brief,
                        )
                        run_metrics.protected_snapshot_overwrite_blocked += 1
                        _record_effective_status(
                            by_status,
                            run_metrics,
                            effective_status=ELIGIBILITY_ELIGIBLE,
                            transition=outcome.transition,
                        )
                        existing_rows_by_provider_id[int(api_fid)] = outcome.row
                        db.flush()
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=ELIGIBILITY_EXCLUDED_STARTED,
                            eligibility_reason="fixture_already_started_or_finished",
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        _record_effective_status(
                            by_status,
                            run_metrics,
                            effective_status=ELIGIBILITY_EXCLUDED_STARTED,
                            transition=TRANSITION_STARTED_NEVER_ELIGIBLE,
                        )
                    continue

                if not is_retry_round:
                    after_filter_count += 1
                    run_metrics.after_competition_filter = after_filter_count
                    run_metrics.fixtures_after_competition_gate = after_filter_count

                _emit_progress(progress, current_step="fetching_odds")
                odds_by_book, odds_warnings, odds_strategy, neg_cache_hit = fetch_fixture_odds_for_cecchino_1x2_gate(
                    af_client,
                    api_fid,
                    db=db,
                    scan_date=resolved_date,
                    force_rescan=force_rescan,
                    metrics=run_metrics,
                    day_odds=day_odds,
                )
                if not is_retry_round:
                    odds_checked += 1
                    run_metrics.odds_checked = odds_checked
                row_warnings.extend(odds_warnings)

                if odds_strategy == STRATEGY_ODDS_FETCH_ERROR:
                    if odds_retry_round < ODDS_FETCH_RETRY_ROUNDS:
                        # Riga lasciata in "discovered": verrà rielaborata nel passaggio successivo.
                        odds_retry_items.append(item)
                        continue
                    odds_fetch_errors_final += 1

                if neg_cache_hit:
                    neg_status = ELIGIBILITY_EXCLUDED_MISSING_BOOKMAKER
                    if odds_warnings and "negative_cache:" in odds_warnings[0]:
                        reason = odds_warnings[0].split(":", 1)[-1]
                        if "1x2" in reason:
                            neg_status = ELIGIBILITY_EXCLUDED_MISSING_1X2
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=neg_status,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=neg_status,
                            eligibility_reason=odds_warnings[0] if odds_warnings else "negative_cache",
                            bookmaker_status="missing",
                            blocking_reasons=[odds_warnings[0]] if odds_warnings else ["negative_cache"],
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[neg_status] += 1
                    continue

                bm_ok, odds_snapshot, bm_reason, bm_blocking = verify_complete_1x2_odds(odds_by_book)
                if bm_ok:
                    odds_snapshot = attach_scan_odds_meta(
                        odds_snapshot,
                        from_cache=(odds_strategy == "cached"),
                    )
                if not bm_ok:
                    status = _BOOK_REASON_TO_STATUS.get(bm_reason or "", ELIGIBILITY_EXCLUDED_MISSING_1X2)
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=status,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        fetch_failed = odds_strategy == STRATEGY_ODDS_FETCH_ERROR
                        if not fetch_failed:
                            write_negative_odds_cache(
                                db,
                                None,
                                scan_date=resolved_date,
                                provider_fixture_id=api_fid,
                                odds_check_status=bm_reason or "missing_bookmaker",
                            )
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=status,
                            eligibility_reason=STRATEGY_ODDS_FETCH_ERROR if fetch_failed else bm_reason,
                            bookmaker_status="missing",
                            odds_snapshot=odds_snapshot,
                            warnings=row_warnings,
                            blocking_reasons=(
                                [STRATEGY_ODDS_FETCH_ERROR, *bm_blocking] if fetch_failed else bm_blocking
                            ),
                            odds_check_status=(
                                STRATEGY_ODDS_FETCH_ERROR if fetch_failed else (bm_reason or "missing_bookmaker")
                            ),
                            odds_checked_at=utc_now(),
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[status] += 1
                    continue

                run_metrics.fixtures_after_bookmaker_gate += 1

                local_fx = db.scalar(select(Fixture).where(Fixture.api_fixture_id == api_fid))
                comp: Competition | None = None
                if local_fx is not None and local_fx.competition_id:
                    comp = db.get(Competition, int(local_fx.competition_id))

                league_meta = item.get("league") or {}
                provider_league_id = int(league_meta.get("id") or 0)
                af_client.set_usage_context(
                    usage_ctx.with_fixture(api_fid).with_league(provider_league_id or None),
                )

                # Partita gia' nel nostro archivio (calendario importato prima, o scansione del giorno
                # prima): dal 06/11/2026 si aggiornano comunque i risultati del campionato se sono
                # arrivate partite finite dopo l'ultimo import. Un errore qui non esclude la partita.
                history_key = (provider_league_id, int(league_meta.get("season") or 0))
                if local_fx is not None and comp is not None and history_key not in bootstrapped_leagues:
                    try:
                        refresh_history = history_needs_refresh(
                            db,
                            provider_league_id=history_key[0],
                            season=history_key[1],
                            league_id=int(local_fx.league_id),
                            season_id=int(local_fx.season_id),
                        )
                    except Exception:  # noqa: BLE001
                        logger.exception("history refresh check failed fixture=%s", api_fid)
                        recover_session_if_inactive(db)
                        refresh_history = False
                    if refresh_history:
                        _emit_progress(progress, current_step="importing_stats")
                        try:
                            with db.begin_nested():
                                _comp, _fx, boot_warnings = ensure_competition_and_history(
                                    db,
                                    api_item=item,
                                    client=af_client,
                                    bootstrapped_leagues=bootstrapped_leagues,
                                    metrics=run_metrics,
                                )
                            row_warnings.extend(boot_warnings)
                        except ApiFootballQuotaExhausted:
                            raise
                        except Exception:  # noqa: BLE001
                            logger.exception("history refresh failed fixture=%s", api_fid)
                            recover_session_if_inactive(db)
                            row_warnings.append("history_refresh_failed")
                    else:
                        bootstrapped_leagues.add(history_key)

                if local_fx is None or comp is None:
                    _emit_progress(progress, current_step="importing_stats")
                    try:
                        with db.begin_nested():
                            comp, local_fx, boot_warnings = ensure_competition_and_history(
                                db,
                                api_item=item,
                                client=af_client,
                                bootstrapped_leagues=bootstrapped_leagues,
                                metrics=run_metrics,
                            )
                        row_warnings.extend(boot_warnings)
                    except ApiFootballQuotaExhausted:
                        raise
                    except Exception as exc:
                        logger.exception("Bootstrap Cecchino Today failed fixture=%s", api_fid)
                        recover_session_if_inactive(db)
                        if isinstance(exc, ApiFootballError) and odds_retry_round < ODDS_FETCH_RETRY_ROUNDS:
                            # Import storico non letto per errore API: ritenta nel passaggio successivo.
                            odds_retry_items.append(item)
                            continue
                        detail = str(exc)[:200]
                        if was_eligible and protected_row is not None:
                            _preserve_protected_failure(
                                protected_row,
                                api_item=item,
                                incoming_status=ELIGIBILITY_EXCLUDED_MAPPING,
                                by_status=by_status,
                                run_metrics=run_metrics,
                                existing_map=existing_rows_by_provider_id,
                            )
                        else:
                            _upsert_today_snapshot(
                                db,
                                scan_date=resolved_date,
                                api_item=item,
                                eligibility_status=ELIGIBILITY_EXCLUDED_MAPPING,
                                eligibility_reason=f"Errore import lega/team/fixture: {detail}",
                                bookmaker_status="ok",
                                odds_snapshot=odds_snapshot,
                                warnings=row_warnings,
                                blocking_reasons=_mapping_blocking_reasons(exc),
                                existing_map=existing_rows_by_provider_id,
                                run_metrics=run_metrics,
                                previous_status=prev_status,
                            )
                            by_status[ELIGIBILITY_EXCLUDED_MAPPING] += 1
                        continue

                if comp is None or local_fx is None:
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            eligibility_reason="local_fixture_or_competition_missing",
                            bookmaker_status="ok",
                            odds_snapshot=odds_snapshot,
                            warnings=row_warnings,
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[ELIGIBILITY_EXCLUDED_MAPPING] += 1
                    continue

                # Reschedule safety: allinea kickoff canonico anche se bootstrap è saltato
                reconcile = reconcile_canonical_fixture_from_api(db, local_fx, item)
                if reconcile.rescheduled and reconcile.classification:
                    row_warnings.append(reconcile.classification)
                if not reconcile.ok:
                    reason = reconcile.reason or "reschedule_reconcile_failed"
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            eligibility_reason=reason,
                            local_fixture_id=int(local_fx.id),
                            competition_id=int(comp.id),
                            bookmaker_status="ok",
                            odds_snapshot=odds_snapshot,
                            warnings=row_warnings,
                            blocking_reasons=[reason],
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[ELIGIBILITY_EXCLUDED_MAPPING] += 1
                    continue

                invariant = assert_post_upsert_invariant(db, local_fx, item)
                if not invariant.ok:
                    reason = invariant.reason or "local_fixture_kickoff_not_reconciled"
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=ELIGIBILITY_EXCLUDED_MAPPING,
                            eligibility_reason=reason,
                            local_fixture_id=int(local_fx.id),
                            competition_id=int(comp.id),
                            bookmaker_status="ok",
                            odds_snapshot=odds_snapshot,
                            warnings=row_warnings,
                            blocking_reasons=[reason],
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[ELIGIBILITY_EXCLUDED_MAPPING] += 1
                    continue

                _emit_progress(progress, current_step="importing_stats")
                bundle = build_calculation_input_for_fixture(db, local_fx)
                leakage_check = bundle.data_quality.get("leakage_check") or {}
                if isinstance(leakage_check, dict):
                    leakage_status = str(leakage_check.get("status") or "undefined")
                else:
                    leakage_status = str(leakage_check)

                ctx = build_fixture_contexts(db, local_fx)
                run_metrics.stats_checked += 1
                stats_ok, stats_snapshot, stats_reason = check_cecchino_today_stats_eligible(
                    ctx,
                    leakage_status=leakage_status,
                )
                if not stats_ok:
                    incoming_stats = stats_reason or ELIGIBILITY_EXCLUDED_INSUFFICIENT_STATS
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=incoming_stats,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=incoming_stats,
                            eligibility_reason=(stats_snapshot.get("failures") or [""])[0],
                            local_fixture_id=int(local_fx.id),
                            competition_id=int(comp.id),
                            bookmaker_status="ok",
                            stats_status="insufficient",
                            odds_snapshot=odds_snapshot,
                            stats_snapshot=stats_snapshot,
                            warnings=row_warnings,
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[incoming_stats] += 1
                    continue

                run_metrics.fixtures_after_stats_gate += 1

                # Phase B: full Book enrichment solo su fixture stats-qualified.
                odds_by_book, enrich_warnings, _did_b365 = enrich_fixture_odds_full_canonical(
                    af_client,
                    api_fid,
                    odds_by_book,
                    metrics=run_metrics,
                )
                row_warnings.extend(enrich_warnings)
                if odds_snapshot and isinstance(odds_snapshot, dict):
                    # Aggiorna raw nello snapshot operativo per cache successiva.
                    raw_map = dict(odds_snapshot.get("raw_by_bookmaker_id") or {})
                    for bid, payload in odds_by_book.items():
                        if payload:
                            raw_map[str(bid)] = list(payload)
                    odds_snapshot = {**odds_snapshot, "raw_by_bookmaker_id": raw_map}

                _emit_progress(progress, current_step="calculating_cecchino")
                try:
                    sync_today_bookmaker_odds(
                        db,
                        competition_id=int(comp.id),
                        fixture_id=int(local_fx.id),
                        api_fixture_id=api_fid,
                        odds_by_bookmaker=odds_by_book,
                    )
                    db.flush()
                    calc = calculate_and_persist_for_fixture(db, comp, local_fx, persist=True)
                except Exception as exc:
                    logger.exception("Cecchino Today calc failed fixture=%s", api_fid)
                    recover_session_if_inactive(db)
                    if was_eligible and protected_row is not None:
                        _preserve_protected_failure(
                            protected_row,
                            api_item=item,
                            incoming_status=ELIGIBILITY_ERROR,
                            by_status=by_status,
                            run_metrics=run_metrics,
                            existing_map=existing_rows_by_provider_id,
                        )
                    else:
                        _upsert_today_snapshot(
                            db,
                            scan_date=resolved_date,
                            api_item=item,
                            eligibility_status=ELIGIBILITY_ERROR,
                            eligibility_reason=str(exc)[:500],
                            local_fixture_id=int(local_fx.id),
                            competition_id=int(comp.id),
                            bookmaker_status="ok",
                            stats_status="ok",
                            cecchino_status="error",
                            odds_snapshot=odds_snapshot,
                            stats_snapshot=stats_snapshot,
                            warnings=row_warnings + [f"calc_error:{exc!s}"[:200]],
                            existing_map=existing_rows_by_provider_id,
                            run_metrics=run_metrics,
                            previous_status=prev_status,
                        )
                        by_status[ELIGIBILITY_ERROR] += 1
                    errors.append(f"fixture {api_fid}: {exc!s}"[:200])
                    continue

                _emit_progress(progress, current_step="validating_eligibility")
                cecchino_output = calc.get("output") or {}
                if local_fx is not None:
                    goal_ctx = build_goal_market_contexts(db, local_fx)
                    cecchino_output["goal_markets"] = build_goal_market_cecchino_odds(
                        db,
                        local_fx,
                        goal_ctx,
                    )
                    rebuilt = rebuild_signals_matrix_for_output(
                        cecchino_output,
                        sample_home_away_split=sample_home_away_split_from_stats(stats_snapshot),
                    )
                    if isinstance(rebuilt, dict) and rebuilt.get("status") == STATUS_AVAILABLE:
                        cecchino_output["signals_matrix"] = rebuilt
                odds_source = "cached_betfair_odds" if odds_strategy == "cached" else "betfair"
                teams = item.get("teams") or {}
                home_name = (teams.get("home") or {}).get("name")
                away_name = (teams.get("away") or {}).get("name")
                betfair_payload = build_betfair_payload_from_raw(
                    odds_by_book,
                    source=odds_source,
                    home_team_name=home_name,
                    away_team_name=away_name,
                )
                if betfair_payload.get("status") == "not_available":
                    betfair_payload = build_betfair_payload_from_snapshot(
                        odds_snapshot,
                        source=odds_source,
                        home_team_name=home_name,
                        away_team_name=away_name,
                    )
                if betfair_payload.get("status") == "not_available":
                    betfair_payload = load_betfair_odds_payload(
                        db,
                        competition_id=int(comp.id),
                        fixture_id=int(local_fx.id),
                    )
                kpi_panel = build_cecchino_kpi_panel_v2_betfair(
                    final_odds=cecchino_output.get("final") or {},
                    betfair_payload=betfair_payload,
                    goal_markets=cecchino_output.get("goal_markets"),
                )
                meta = read_odds_meta(odds_snapshot)
                if meta:
                    kpi_panel["odds_meta"] = meta
                # Compact Acquistabilità preview → cecchino_output (pre-match only)
                existing_prev = None
                existing_row = existing_rows_by_provider_id.get(int(api_fid))
                if existing_row is None:
                    existing_row = db.scalar(
                        select(CecchinoTodayFixture).where(
                            CecchinoTodayFixture.scan_date == resolved_date,
                            CecchinoTodayFixture.provider_source == PROVIDER_API_FOOTBALL,
                            CecchinoTodayFixture.provider_fixture_id == api_fid,
                        )
                    )
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_prev = existing_row.cecchino_output_json.get(
                        "purchasability_preview"
                    )
                snap_at = None
                snap_src = None
                snap_verified = False
                if isinstance(meta, dict):
                    for fld in ("odds_fetched_at", "fetched_at", "snapshot_at"):
                        if meta.get(fld):
                            snap_at = meta.get(fld)
                            snap_src = f"odds_meta.{fld}"
                            snap_verified = True
                            break
                attach_purchasability_preview_to_output(
                    cecchino_output=cecchino_output,
                    kpi_panel=kpi_panel,
                    fixture_meta={
                        "today_fixture_id": (
                            int(existing_row.id) if existing_row is not None else None
                        ),
                        "local_fixture_id": int(local_fx.id),
                        "provider_fixture_id": api_fid,
                        "competition_id": int(comp.id),
                        "scan_date": resolved_date,
                        "kickoff": getattr(local_fx, "kickoff", None)
                        or (item.get("fixture") or {}).get("date"),
                    },
                    snapshot_info={
                        "snapshot_at": snap_at,
                        "snapshot_source": snap_src,
                        "snapshot_fidelity": (
                            "verified_panel_odds_meta" if snap_verified else "missing"
                        ),
                        "snapshot_timestamp_verified": snap_verified,
                    },
                    existing_preview=existing_prev
                    if isinstance(existing_prev, dict)
                    else None,
                )
                existing_prev_v2 = None
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_prev_v2 = existing_row.cecchino_output_json.get(
                        "purchasability_preview_v2"
                    )
                try:
                    attach_purchasability_preview_v2_to_output(
                        cecchino_output=cecchino_output,
                        kpi_panel=kpi_panel,
                        fixture_meta={
                            "today_fixture_id": (
                                int(existing_row.id)
                                if existing_row is not None
                                else None
                            ),
                            "local_fixture_id": int(local_fx.id),
                            "provider_fixture_id": api_fid,
                            "competition_id": int(comp.id),
                            "scan_date": resolved_date,
                            "kickoff": getattr(local_fx, "kickoff", None)
                            or (item.get("fixture") or {}).get("date"),
                        },
                        snapshot_info={
                            "snapshot_at": snap_at,
                            "snapshot_source": snap_src,
                            "snapshot_fidelity": (
                                "verified_panel_odds_meta"
                                if snap_verified
                                else "missing"
                            ),
                            "snapshot_timestamp_verified": snap_verified,
                        },
                        existing_preview_v2=existing_prev_v2
                        if isinstance(existing_prev_v2, dict)
                        else None,
                        db=db,
                    )
                except Exception:
                    # v2 non bloccante: non invalida eleggibilità né v1.1
                    pass
                existing_prev_v3 = None
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_prev_v3 = existing_row.cecchino_output_json.get(
                        "purchasability_preview_v3"
                    )
                try:
                    attach_purchasability_preview_v3_to_output(
                        cecchino_output=cecchino_output,
                        kpi_panel=kpi_panel,
                        fixture_meta={
                            "today_fixture_id": (
                                int(existing_row.id)
                                if existing_row is not None
                                else None
                            ),
                            "local_fixture_id": int(local_fx.id),
                            "provider_fixture_id": api_fid,
                            "competition_id": int(comp.id),
                            "scan_date": resolved_date,
                            "kickoff": getattr(local_fx, "kickoff", None)
                            or (item.get("fixture") or {}).get("date"),
                        },
                        snapshot_info={
                            "snapshot_at": snap_at,
                            "snapshot_source": snap_src,
                            "snapshot_fidelity": (
                                "verified_panel_odds_meta"
                                if snap_verified
                                else "missing"
                            ),
                            "snapshot_timestamp_verified": snap_verified,
                        },
                        existing_preview_v3=existing_prev_v3
                        if isinstance(existing_prev_v3, dict)
                        else None,
                    )
                except Exception:
                    # v3 non bloccante: non invalida eleggibilità né v1.1/v2
                    pass
                existing_prev_v31 = None
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_prev_v31 = existing_row.cecchino_output_json.get(
                        "purchasability_preview_v31"
                    )
                try:
                    if v31_hr_context is None:
                        v31_hr_context = build_hr_history_context(
                            db, date_to=resolved_date
                        )
                    hr_by_market = resolve_hr_by_market_for_fixture(
                        db,
                        existing_row,
                        kpi_panel,
                        history_context=v31_hr_context,
                        today_fixture_id=(
                            int(existing_row.id) if existing_row is not None else None
                        ),
                        competition_id=int(comp.id),
                        kickoff=getattr(local_fx, "kickoff", None)
                        or (item.get("fixture") or {}).get("date"),
                        scan_date=resolved_date,
                    )
                    attach_purchasability_preview_v31_to_output(
                        cecchino_output=cecchino_output,
                        kpi_panel=kpi_panel,
                        fixture_meta={
                            "today_fixture_id": (
                                int(existing_row.id)
                                if existing_row is not None
                                else None
                            ),
                            "local_fixture_id": int(local_fx.id),
                            "provider_fixture_id": api_fid,
                            "competition_id": int(comp.id),
                            "scan_date": resolved_date,
                            "kickoff": getattr(local_fx, "kickoff", None)
                            or (item.get("fixture") or {}).get("date"),
                        },
                        snapshot_info={
                            "snapshot_at": snap_at,
                            "snapshot_source": snap_src,
                            "snapshot_fidelity": (
                                "verified_panel_odds_meta"
                                if snap_verified
                                else "missing"
                            ),
                            "snapshot_timestamp_verified": snap_verified,
                        },
                        existing_preview_v31=existing_prev_v31
                        if isinstance(existing_prev_v31, dict)
                        else None,
                        historical_by_market=hr_by_market,
                    )
                except Exception:
                    # v3.1 shadow non bloccante
                    pass
                existing_prev_v35 = None
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_prev_v35 = existing_row.cecchino_output_json.get(
                        "purchasability_preview_v35"
                    )
                try:
                    attach_purchasability_preview_v35_to_output(
                        cecchino_output=cecchino_output,
                        kpi_panel=kpi_panel,
                        fixture_meta={
                            "today_fixture_id": (
                                int(existing_row.id)
                                if existing_row is not None
                                else None
                            ),
                            "local_fixture_id": int(local_fx.id),
                            "provider_fixture_id": api_fid,
                            "competition_id": int(comp.id),
                            "scan_date": resolved_date,
                            "kickoff": getattr(local_fx, "kickoff", None)
                            or (item.get("fixture") or {}).get("date"),
                        },
                        snapshot_info={
                            "snapshot_at": snap_at,
                            "snapshot_source": snap_src,
                            "snapshot_fidelity": (
                                "verified_panel_odds_meta"
                                if snap_verified
                                else "missing"
                            ),
                            "snapshot_timestamp_verified": snap_verified,
                        },
                        existing_preview_v35=existing_prev_v35
                        if isinstance(existing_prev_v35, dict)
                        else None,
                    )
                except Exception as exc:
                    logger.warning(
                        "purchasability_v35_attach_failed fixture=%s error=%s",
                        api_fid,
                        type(exc).__name__,
                        exc_info=True,
                    )
                # Structural V2 holdout (paired with V1) — error-isolated from V1
                existing_prev_v35_v2 = EXISTING_PREVIEW_MISSING
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    _out_json = existing_row.cecchino_output_json
                    if "purchasability_preview_v35_v2" in _out_json:
                        # RAW value including None / non-dict → PRESENT_BUT_INVALID
                        existing_prev_v35_v2 = _out_json[
                            "purchasability_preview_v35_v2"
                        ]
                try:
                    attach_purchasability_preview_v35_v2_to_output(
                        cecchino_output=cecchino_output,
                        kpi_panel=kpi_panel,
                        fixture_meta={
                            "today_fixture_id": (
                                int(existing_row.id)
                                if existing_row is not None
                                else None
                            ),
                            "local_fixture_id": int(local_fx.id),
                            "provider_fixture_id": api_fid,
                            "competition_id": int(comp.id),
                            "scan_date": resolved_date,
                            "kickoff": getattr(local_fx, "kickoff", None)
                            or (item.get("fixture") or {}).get("date"),
                        },
                        snapshot_info={
                            "snapshot_at": snap_at,
                            "snapshot_source": snap_src,
                            "snapshot_fidelity": (
                                "verified_panel_odds_meta"
                                if snap_verified
                                else "missing"
                            ),
                            "snapshot_timestamp_verified": snap_verified,
                        },
                        existing_preview_v35_v2=existing_prev_v35_v2,
                    )
                except Exception as exc:
                    logger.warning(
                        "purchasability_v35_v2_attach_failed fixture=%s error=%s",
                        api_fid,
                        type(exc).__name__,
                        exc_info=True,
                    )
                existing_bal = None
                if existing_row is not None and isinstance(
                    existing_row.cecchino_output_json, dict
                ):
                    existing_bal = existing_row.cecchino_output_json.get(
                        "balance_v5_monitoring"
                    )
                attach_balance_v5_monitoring_to_output(
                    cecchino_output=cecchino_output,
                    kpi_panel=kpi_panel,
                    fixture_meta={
                        "today_fixture_id": (
                            int(existing_row.id) if existing_row is not None else None
                        ),
                        "local_fixture_id": int(local_fx.id),
                        "provider_fixture_id": api_fid,
                        "competition_id": int(comp.id),
                        "scan_date": resolved_date,
                        "kickoff": getattr(local_fx, "kickoff", None)
                        or (item.get("fixture") or {}).get("date"),
                    },
                    snapshot_info={
                        "snapshot_at": snap_at,
                        "snapshot_source": snap_src,
                        "snapshot_fidelity": (
                            "verified_panel_odds_meta" if snap_verified else "missing"
                        ),
                        "snapshot_timestamp_verified": snap_verified,
                    },
                    existing_monitoring=existing_bal
                    if isinstance(existing_bal, dict)
                    else None,
                )
                _emit_progress(progress, current_step="saving_snapshots")
                _, eligibility_status = _persist_post_calc_snapshot(
                    db,
                    scan_date=resolved_date,
                    api_item=item,
                    local_fixture_id=int(local_fx.id),
                    competition_id=int(comp.id),
                    odds_snapshot=odds_snapshot,
                    stats_snapshot=stats_snapshot,
                    cecchino_output=cecchino_output,
                    kpi_panel=kpi_panel,
                    row_warnings=row_warnings,
                    calc=calc,
                    leakage_status=leakage_status,
                    existing_map=existing_rows_by_provider_id,
                    run_metrics=run_metrics,
                    previous_status=prev_status,
                )
                by_status[eligibility_status] += 1
            except ApiFootballQuotaExhausted as exc:
                # Non trasformare in missing_bookmaker / excluded: interrompi il ciclo.
                provider_quota_stopped = True
                provider_quota_endpoint = getattr(exc, "endpoint", None)
                provider_quota_fixture = api_fid
                try:
                    league_raw = (item.get("league") or {}).get("id")
                    provider_quota_league = int(league_raw) if league_raw is not None else None
                except (TypeError, ValueError):
                    provider_quota_league = None
                msg = str(exc) or provider_quota_message
                if msg not in errors:
                    errors.append(msg)
                # La fixture corrente non è stata completata: non contarla come elaborata.
                if not is_retry_round:
                    fixtures_checked = max(0, fixtures_checked - 1)
                logger.warning(
                    "CecchinoTodayJob provider_quota_exhausted job_id=%s fixture=%s endpoint=%s",
                    job_id,
                    api_fid,
                    provider_quota_endpoint,
                )
                break
            except Exception as exc:
                logger.exception(
                    "CecchinoTodayJob fixture_error job_id=%s provider_fixture_id=%s error=%s",
                    job_id,
                    api_fid,
                    exc,
                )
                recover_session_if_inactive(db)
                err_msg = str(exc)[:200]
                errors.append(err_msg)
                if is_datetime_error_message(err_msg):
                    blocking = [classify_datetime_blocking_reason(err_msg)]
                else:
                    blocking = ["calculation_error"]
                if api_fid is not None:
                    try:
                        prev_ex = previous_status_by_provider_id.get(int(api_fid))
                        prot = existing_rows_by_provider_id.get(int(api_fid))
                        if prev_ex == ELIGIBILITY_ELIGIBLE or is_protected_eligible(prot):
                            if prot is not None:
                                _preserve_protected_failure(
                                    prot,
                                    api_item=item,
                                    incoming_status=ELIGIBILITY_ERROR,
                                    by_status=by_status,
                                    run_metrics=run_metrics,
                                    existing_map=existing_rows_by_provider_id,
                                )
                            else:
                                by_status[ELIGIBILITY_ELIGIBLE] += 1
                        else:
                            _upsert_today_snapshot(
                                db,
                                scan_date=resolved_date,
                                api_item=item,
                                eligibility_status=ELIGIBILITY_ERROR,
                                eligibility_reason=err_msg,
                                warnings=[err_msg],
                                blocking_reasons=blocking,
                                existing_map=existing_rows_by_provider_id,
                                run_metrics=run_metrics,
                                previous_status=prev_ex,
                            )
                            by_status[ELIGIBILITY_ERROR] += 1
                    except Exception:
                        logger.exception(
                            "CecchinoTodayJob fixture_error_persist failed provider_fixture_id=%s",
                            api_fid,
                        )
                        recover_session_if_inactive(db)
                        by_status[ELIGIBILITY_ERROR] += 1
                else:
                    by_status[ELIGIBILITY_ERROR] += 1
            finally:
                _emit_progress(
                    progress,
                    progress_current=fixtures_checked,
                    progress_total=total,
                    **_progress_metrics_payload(),
                )
                if job_id:
                    logger.info(
                        "CecchinoTodayJob job_id=%s fixture=%s/%s provider_fixture_id=%s step=%s",
                        job_id,
                        fixtures_checked,
                        total,
                        api_fid,
                        "provider_quota_exhausted" if provider_quota_stopped else "ok",
                    )
            if provider_quota_stopped:
                break

        if provider_quota_stopped or not odds_retry_items:
            break
        # Pausa per far liberare la finestra al minuto, poi nuovo passaggio.
        db.commit()
        odds_retry_round += 1
        logger.warning(
            "CecchinoTodayJob job_id=%s odds_retry_round=%s fixtures=%s",
            job_id,
            odds_retry_round,
            len(odds_retry_items),
        )
        run_metrics.odds_retry_rounds = odds_retry_round
        run_metrics.odds_retry_fixtures += len(odds_retry_items)
        time.sleep(ODDS_FETCH_RETRY_COOLDOWN_S)
        work_items = odds_retry_items
        odds_retry_items = []

    run_metrics.odds_fetch_errors_final = odds_fetch_errors_final
    if odds_fetch_errors_final:
        warnings.append(f"odds_fetch_error_final:{odds_fetch_errors_final}")
    db.commit()
    _run_deferred_xg(
        db,
        run_metrics,
        client=af_client,
        usage_ctx=usage_ctx,
        provider_quota_stopped=provider_quota_stopped,
        progress=progress,
        warnings=warnings,
    )
    if _legacy_modules_enabled():
        signal_sync_summary = sync_signals_for_scan_date(db, resolved_date)
    else:
        signal_sync_summary = {"frozen": 1}  # Monitoraggio segnali congelato il 05/12/2026
    db.commit()

    logger.info("Cecchino retention cleanup disabled: historical data is preserved")
    warnings.extend([w for w in warnings if w])
    report = build_cecchino_today_report(
        scan_date=resolved_date,
        total=total,
        by_status=dict(by_status),
        warnings=warnings,
        errors=errors,
    )
    fixtures_processed = fixtures_checked if provider_quota_stopped else total
    fixtures_remaining = max(0, total - fixtures_processed)
    report["fixtures_discovered"] = total
    report["fixtures_processed"] = fixtures_processed
    report["fixtures_remaining"] = fixtures_remaining
    report["unprocessed_count"] = fixtures_remaining
    report["execution_date"] = execution_date.isoformat()
    report["provider_items_received"] = provider_items_received
    report["provider_out_of_scan_date_skipped"] = provider_out_of_scan_date_skipped
    report["fixtures_in_scan_date"] = fixtures_in_scan_date
    if out_of_scan_date_examples:
        report["out_of_scan_date_examples"] = out_of_scan_date_examples
    report["signal_sync_summary"] = signal_sync_summary
    if job_id:
        report["job_id"] = job_id

    duration = time.time() - run_metrics.started_at
    excluded_summary = {k: v for k, v in by_status.items() if k != ELIGIBILITY_ELIGIBLE}
    run_metrics.excluded_summary = dict(excluded_summary)
    # Consumo API attribuito al giorno reale di esecuzione, non a scan_date.
    api_usage_summary = get_api_usage_summary(db, usage_date=execution_date)
    run_metrics.budget_remaining_estimated = api_usage_summary.get("estimated_remaining_daily_budget")
    # contatore ufficiale (chiamata `status`, gratuita): non registrata come consumo
    af_client.set_usage_context(ApiUsageContext(record_events=False))
    run_metrics.provider_quota = read_provider_quota(af_client)
    af_client.set_usage_context(usage_ctx)
    report["result_summary"] = run_metrics.to_result_summary(
        fixtures_found=total,
        after_competition_filter=after_filter_count,
        odds_checked=odds_checked,
        eligible_count=by_status.get(ELIGIBILITY_ELIGIBLE, 0),
        excluded_count=sum(excluded_summary.values()),
        excluded_summary=excluded_summary,
        duration_seconds=duration,
        api_usage=api_usage_summary,
        provider_items_received=provider_items_received,
        provider_out_of_scan_date_skipped=provider_out_of_scan_date_skipped,
        fixtures_in_scan_date=fixtures_in_scan_date,
        out_of_scan_date_examples=out_of_scan_date_examples,
    )
    result_summary = report["result_summary"]
    if isinstance(result_summary, dict):
        result_summary["scan_date"] = resolved_date.isoformat()
        result_summary["execution_date"] = execution_date.isoformat()
        result_summary["fixtures_discovered"] = total
        result_summary["fixtures_processed"] = fixtures_processed
        result_summary["fixtures_remaining"] = fixtures_remaining
        result_summary["unprocessed_count"] = fixtures_remaining
        integrity_warn = book_coverage_integrity_warning(result_summary)
        if integrity_warn:
            report_warnings = report.get("warnings")
            if not isinstance(report_warnings, list):
                report_warnings = []
                report["warnings"] = report_warnings
            if integrity_warn not in report_warnings:
                report_warnings.append(integrity_warn)

    if provider_quota_stopped:
        report["status"] = "provider_quota_exhausted"
        report["diagnostic_code"] = "provider_quota_exhausted"
        report["message"] = provider_quota_message
        report["stopped_at_endpoint"] = provider_quota_endpoint
        report["stopped_at_fixture"] = provider_quota_fixture
        report["stopped_at_league"] = provider_quota_league
        report["eligible"] = by_status.get(ELIGIBILITY_ELIGIBLE, 0)
        report["excluded_total"] = sum(excluded_summary.values())
        if provider_quota_message not in report["errors"]:
            report["errors"].append(provider_quota_message)
        progress_pct = (
            round(100.0 * fixtures_processed / total, 2) if total > 0 else 0.0
        )
        _emit_progress(
            progress,
            current_step="provider_quota_exhausted",
            progress_current=fixtures_processed,
            progress_total=total,
            progress_pct=progress_pct,
            fixtures_checked=fixtures_processed,
            eligible_count=by_status.get(ELIGIBILITY_ELIGIBLE, 0),
            excluded_count=sum(excluded_summary.values()),
            errors=list(report["errors"]),
        )
    else:
        _emit_progress(
            progress,
            current_step="completed",
            progress_current=total,
            progress_total=total,
            progress_pct=100.0,
            fixtures_checked=total,
            eligible_count=by_status.get(ELIGIBILITY_ELIGIBLE, 0),
            excluded_count=sum(excluded_summary.values()),
        )
    if job_id:
        logger.info(
            "CecchinoTodayJob job_id=%s scan pipeline finished eligible=%s excluded=%s duration=%.1fs",
            job_id,
            by_status.get(ELIGIBILITY_ELIGIBLE, 0),
            sum(excluded_summary.values()),
            duration,
        )
    try:
        from app.services.cecchino.cecchino_balance_v5_readiness import (
            BALANCE_READINESS_SNAPSHOT_FAILED_NON_BLOCKING,
            safe_upsert_balance_readiness_daily_snapshot,
        )

        readiness_out = safe_upsert_balance_readiness_daily_snapshot(
            phase="after_today_scan",
            scan_date=resolved_date,
            job_id=job_id,
        )
        if readiness_out.get("status") == "skipped":
            code = str(
                readiness_out.get("warning_code")
                or BALANCE_READINESS_SNAPSHOT_FAILED_NON_BLOCKING
            )
            if code not in report["warnings"]:
                report["warnings"].append(code)
    except Exception:
        logger.exception("balance readiness snapshot skipped after scan")
    return report


def run_scan_today(
    db: Session,
    *,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    client: ApiFootballClient | None = None,
) -> dict[str, Any]:
    return run_scan(db, scan_date=rome_today(timezone), timezone=timezone, client=client)


def run_scan_tomorrow(
    db: Session,
    *,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    client: ApiFootballClient | None = None,
) -> dict[str, Any]:
    return run_scan(db, scan_date=rome_tomorrow(timezone), timezone=timezone, client=client)


def run_scan_day(
    db: Session,
    *,
    scan_date: date,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    force_rescan: bool = False,
    client: ApiFootballClient | None = None,
    job_id: str | None = None,
    progress: ProgressReporter | None = None,
    metrics: ScanRunMetrics | None = None,
) -> dict[str, Any]:
    meta = get_day_scan_meta(db, scan_date, timezone=timezone)
    if not force_rescan and meta.get("has_scan"):
        return {
            "status": "already_scanned",
            "version": CECCHINO_TODAY_VERSION,
            "scan_date": scan_date.isoformat(),
            "message": "Giornata già scansionata. Usa force_rescan=true per aggiornare.",
            "scan_meta": meta,
        }
    report = run_scan(
        db,
        scan_date=scan_date,
        timezone=timezone,
        client=client,
        force_rescan=force_rescan,
        progress=progress,
        metrics=metrics,
        job_id=job_id,
    )
    report["scan_meta"] = get_day_scan_meta(db, scan_date, timezone=timezone)
    return report


def revalidate_cecchino_today_day(
    db: Session,
    *,
    scan_date: date,
) -> dict[str, Any]:
    """Ricalcola eleggibilità finale su snapshot persistiti (senza API-Football)."""
    rows = list(
        db.scalars(
            select(CecchinoTodayFixture).where(CecchinoTodayFixture.scan_date == scan_date),
        ).all(),
    )
    kept_eligible = 0
    moved_to_excluded = 0
    preserved_eligible = 0
    reasons: dict[str, int] = defaultdict(int)
    checked = 0

    for row in rows:
        if row.cecchino_output_json is None:
            continue
        checked += 1
        was_eligible = row.eligibility_status == ELIGIBILITY_ELIGIBLE
        leakage_status = _extract_leakage_status(row.stats_snapshot_json)
        combined_warnings: list[str] = list(row.warnings_json or [])
        output = row.cecchino_output_json or {}
        for w in output.get("warnings") or []:
            combined_warnings.append(str(w))
        for w in (output.get("final") or {}).get("warnings") or []:
            combined_warnings.append(str(w))

        result = validate_cecchino_today_final_eligibility(
            odds_snapshot=row.odds_snapshot_json,
            stats_snapshot=row.stats_snapshot_json,
            cecchino_output=output,
            kpi_panel=row.kpi_panel_json,
            warnings=combined_warnings,
            leakage_status=leakage_status,
            calc_status=str(row.cecchino_status or ""),
        )

        if was_eligible and not result.is_eligible:
            preserve_eligible_snapshot(
                row,
                reason_code=warning_code_for_incoming_status(result.eligibility_status),
                incoming_status=result.eligibility_status,
            )
            kept_eligible += 1
            preserved_eligible += 1
            continue

        row.eligibility_status = result.eligibility_status
        row.eligibility_reason = result.eligibility_reason
        row.blocking_reasons_json = result.blocking_reasons
        row.warnings_json = result.warnings
        if result.is_eligible:
            row.stats_status = "ok"
            kept_eligible += 1
            maybe_ensure_xg_for_eligible_row(db, row)
        else:
            reasons[result.eligibility_status] += 1
            if was_eligible:
                moved_to_excluded += 1
            if result.eligibility_status == ELIGIBILITY_EXCLUDED_INSUFFICIENT_STATS:
                row.stats_status = "insufficient"

    db.commit()
    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "date": scan_date.isoformat(),
        "checked": checked,
        "kept_eligible": kept_eligible,
        "moved_to_excluded": moved_to_excluded,
        "preserved_eligible": preserved_eligible,
        "reasons": dict(reasons),
    }


def _resolve_row_match_status(row: CecchinoTodayFixture) -> str:
    if row.match_display_status:
        return row.match_display_status
    short = row.fixture_status or "NS"
    display, _ = map_fixture_display_status(short, row.elapsed_minutes)
    return display


def _count_eligible_by_status(rows: list[CecchinoTodayFixture]) -> dict[str, int]:
    counts = {"upcoming": 0, "live": 0, "finished": 0, "postponed": 0, "cancelled": 0, "unknown": 0}
    for row in rows:
        st = _resolve_row_match_status(row)
        if st in counts:
            counts[st] += 1
        else:
            counts["unknown"] += 1
    return counts


def _build_list_filters(rows: list[CecchinoTodayFixture]) -> dict[str, Any]:
    countries: list[str] = []
    leagues: list[str] = []
    statuses: set[str] = set()
    seen_c: set[str] = set()
    seen_l: set[str] = set()
    for row in rows:
        c = row.country_name or "Unknown"
        l = row.league_name or "Unknown"
        if c not in seen_c:
            countries.append(c)
            seen_c.add(c)
        key = f"{c}::{l}"
        if key not in seen_l:
            leagues.append(l)
            seen_l.add(key)
        statuses.add(_resolve_row_match_status(row))
    return {
        "countries": sorted(countries),
        "leagues": sorted(leagues),
        "statuses": sorted(statuses),
    }


def _row_list_item(row: CecchinoTodayFixture) -> dict[str, Any]:
    display_status = _resolve_row_match_status(row)
    kpi_panel = row.kpi_panel_json or {}
    output = row.cecchino_output_json or {}
    return {
        "today_fixture_id": int(row.id),
        "id": int(row.id),
        "provider_fixture_id": int(row.provider_fixture_id),
        "local_fixture_id": int(row.local_fixture_id) if row.local_fixture_id else None,
        "competition_id": int(row.competition_id) if row.competition_id else None,
        "home_team_name": row.home_team_name,
        "away_team_name": row.away_team_name,
        "home_team_logo_url": row.home_team_logo_url,
        "away_team_logo_url": row.away_team_logo_url,
        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
        "status": display_status,
        "status_label": status_label_for_row(row),
        "score": row_score_payload(row),
        "cecchino_recommended_prediction": recommended_prediction_placeholder(),
        "kpi_status": "available" if kpi_panel else "pending",
        "signals_status": "available" if output.get("signals_matrix") else "pending",
    }


# Ordine dei 16 campionati principali nella lista di Cecchino Today (id API-Football): Italia, Inghilterra,
# Spagna, Germania, Francia, poi gli altri campionati della V4.
MAJOR_LEAGUE_ORDER: tuple[int, ...] = (135, 136, 39, 40, 41, 42, 140, 141, 78, 79, 61, 62, 88, 94, 144, 203)
MAJOR_RANK_NONE = len(MAJOR_LEAGUE_ORDER)


def major_league_rank(provider_league_id: int | None) -> int:
    """Posizione nella lista dei 16 campionati principali; MAJOR_RANK_NONE per tutti gli altri."""
    try:
        return MAJOR_LEAGUE_ORDER.index(int(provider_league_id))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return MAJOR_RANK_NONE


def list_eligible_today(
    db: Session,
    *,
    scan_date: date | None = None,
    country: str | None = None,
    league: str | None = None,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
) -> dict[str, Any]:
    resolved = resolve_scan_date(scan_date, timezone)
    meta = get_day_scan_meta(db, resolved, timezone=timezone)
    q = select(CecchinoTodayFixture).where(
        CecchinoTodayFixture.scan_date == resolved,
        CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE,
    )
    all_rows = list(db.scalars(q.order_by(CecchinoTodayFixture.kickoff.asc())).all())
    # 05/12/2026 sera (prompt L, AbbaPadre): le gare con una squadra riserva restano visibili con l'etichetta
    # «squadra riserva» ma non entrano in nessun conteggio
    reserve = {int(r.id): reserve_in(r.home_team_name, r.away_team_name) for r in all_rows}
    counted = [r for r in all_rows if not reserve[int(r.id)]]
    status_counts = _count_eligible_by_status(counted)

    rows = all_rows
    if country:
        c_low = country.strip().lower()
        rows = [r for r in rows if (r.country_name or "").lower().find(c_low) >= 0]
    if league:
        l_low = league.strip().lower()
        rows = [r for r in rows if (r.league_name or "").lower().find(l_low) >= 0]

    # Prima i 16 campionati principali (paese per paese, serie maggiore prima), poi tutti gli altri in ordine
    # alfabetico, come Diretta: un paese con campionati in entrambe le parti compare due volte (decisione 22/10/2026).
    def _group(part: list[CecchinoTodayFixture]) -> dict[str, dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for r in part:
            cname = r.country_name or "Unknown"
            lname = r.league_name or "Unknown"
            if cname not in grouped:
                grouped[cname] = {
                    "country_name": cname,
                    "country_flag_url": r.country_flag_url,
                    "leagues": {},
                    "_rank": MAJOR_RANK_NONE,
                }
            grouped[cname]["_rank"] = min(grouped[cname]["_rank"], major_league_rank(r.provider_league_id))
            if not grouped[cname]["country_flag_url"] and r.country_flag_url:
                grouped[cname]["country_flag_url"] = r.country_flag_url
            leagues_map = grouped[cname]["leagues"]
            if lname not in leagues_map:
                leagues_map[lname] = {
                    "league_name": lname,
                    "league_logo_url": r.league_logo_url,
                    "fixtures": [],
                    "_rank": major_league_rank(r.provider_league_id),
                }
            if not leagues_map[lname]["league_logo_url"] and r.league_logo_url:
                leagues_map[lname]["league_logo_url"] = r.league_logo_url
            item = _row_list_item(r)
            if reserve.get(int(r.id)):
                item["reserve_team"] = reserve[int(r.id)]
            leagues_map[lname]["fixtures"].append(item)
        return grouped

    def _countries(grouped: dict[str, dict[str, Any]], *, is_major: bool) -> list[dict[str, Any]]:
        out = []
        for group in grouped.values():
            leagues = sorted(group["leagues"].values(), key=lambda lg: (lg["_rank"], lg["league_name"]))
            for lg in leagues:
                lg.pop("_rank", None)
            out.append(
                {
                    "country_name": group["country_name"],
                    "country_flag_url": group["country_flag_url"],
                    "is_major": is_major,
                    "leagues": leagues,
                    "_rank": group["_rank"] if is_major else MAJOR_RANK_NONE,
                },
            )
        out.sort(key=lambda c: (c["_rank"], c["country_name"]))
        for c in out:
            c.pop("_rank", None)
        return out

    major_rows = [r for r in rows if major_league_rank(r.provider_league_id) < MAJOR_RANK_NONE]
    other_rows = [r for r in rows if major_league_rank(r.provider_league_id) >= MAJOR_RANK_NONE]
    countries = _countries(_group(major_rows), is_major=True) + _countries(_group(other_rows), is_major=False)

    summary = {
        "eligible_count": len(counted),
        "reserve_count": len(all_rows) - len(counted),
        "upcoming_count": status_counts["upcoming"],
        "live_count": status_counts["live"],
        "finished_count": status_counts["finished"],
        "excluded_count": int(meta.get("excluded_count") or 0),
        "last_scan_at": meta.get("last_scan_at"),
    }

    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "date": resolved.isoformat(),
        "scan_date": resolved.isoformat(),
        "is_scanned": bool(meta.get("has_scan")),
        "total": len([r for r in rows if not reserve[int(r.id)]]),
        "summary": summary,
        "filters": _build_list_filters(all_rows),
        "countries": countries,
        "scan_meta": meta,
    }


def update_today_fixture_results(
    db: Session,
    *,
    scan_date: date | None = None,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    client: ApiFootballClient | None = None,
) -> dict[str, Any]:
    from app.services.cecchino.update_results_memory_profile import (
        profile_update_results_memory,
        stage_sample_indices,
    )

    resolved = resolve_scan_date(scan_date, timezone)
    af_client = client or ApiFootballClient()

    engine = None
    try:
        bind = db.get_bind()
        if bind is not None:
            engine = bind
    except Exception:
        engine = None

    with profile_update_results_memory(db=db, engine=engine) as mem:
        rows = list(
            db.scalars(
                select(CecchinoTodayFixture).where(
                    CecchinoTodayFixture.scan_date == resolved,
                ),
            ).all(),
        )
        mem.set_counter("fixtures_total", len(rows))
        mem.mark("after_rows_query", db=db)

        if not rows:
            mem.mark("before_return", db=db)
            return {
                "status": "ok",
                "version": CECCHINO_TODAY_VERSION,
                "date": resolved.isoformat(),
                "fixtures_checked": 0,
                "results_updated": 0,
                "still_upcoming": 0,
                "live": 0,
                "failed": [],
                "warnings": [],
                "api_calls": 0,
            }

        warnings: list[str] = []
        failed: list[dict[str, Any]] = []
        results_updated = 0
        still_upcoming = 0
        live = 0
        api_calls = 0
        signals_evaluated = 0
        signals_pending = 0
        kpi_revaluated = 0
        purchasability_evaluated = 0
        balance_settled = 0
        profile_errors = 0

        try:
            api_items = af_client.get_fixtures_by_date(resolved.isoformat(), timezone=timezone)
            api_calls += 1
        except ApiFootballError as exc:
            mem.set_counter("api_calls", api_calls)
            mem.incr("errors")
            mem.mark("after_initial_api_fetch", db=db)
            mem.mark("before_return", db=db)
            return {
                "status": "error",
                "version": CECCHINO_TODAY_VERSION,
                "date": resolved.isoformat(),
                "message": str(exc),
                "fixtures_checked": len(rows),
                "results_updated": 0,
                "failed": [],
                "warnings": [str(exc)],
                "api_calls": api_calls,
            }

        mem.set_counter("api_calls", api_calls)
        mem.mark("after_initial_api_fetch", db=db)

        by_api_id = {
            int((item.get("fixture") or {}).get("id") or 0): item
            for item in api_items
            if (item.get("fixture") or {}).get("id") is not None
        }

        id_fetched: set[int] = set()
        rescheduled_today_ids: set[int] = set()
        now_utc = utc_now()

        # Campione obbligatorio per-stage: indici su rows (prime 3 + centrale + ultima).
        sample_row_idxs = stage_sample_indices(len(rows))
        mem.set_sample_indices(sample_row_idxs)
        fixtures_processed = 0

        for row_idx, row in enumerate(rows):
            api_item = by_api_id.get(int(row.provider_fixture_id))
            if api_item is None:
                try:
                    api_item = af_client.get_fixture_by_id(int(row.provider_fixture_id))
                    api_calls += 1
                    id_fetched.add(int(row.provider_fixture_id))
                    mem.set_counter("api_calls", api_calls)
                except ApiFootballError as exc:
                    failed.append({"provider_fixture_id": row.provider_fixture_id, "error": str(exc)})
                    warnings.append(str(exc))
                    profile_errors += 1
                    mem.set_counter("errors", profile_errors)
                    continue
            if not api_item:
                failed.append(
                    {"provider_fixture_id": row.provider_fixture_id, "error": "fixture_not_found"},
                )
                profile_errors += 1
                mem.set_counter("errors", profile_errors)
                continue

            provider_ko = parse_provider_kickoff(api_item)
            if provider_ko is not None and provider_kickoff_moved_to_other_day(
                provider_kickoff=provider_ko,
                scan_date=resolved,
                timezone_str=timezone,
            ):
                # Vecchia giornata: non assorbire display/score/raw della nuova data.
                apply_old_today_rescheduled_postponed(row, provider_kickoff=provider_ko)
                rescheduled_today_ids.add(int(row.id))
                results_updated += 1
                mem.touch_peak(db=db)
                continue

            do_stage = row_idx in sample_row_idxs
            if do_stage:
                mem.begin_stage_sample(fixture_index=row_idx, fixture_id=int(row.id))

            apply_display_from_api(row, api_item)
            row.raw_fixture_json = api_item
            if do_stage:
                mem.mark_stage("after_apply_result", db=db)

            st = _resolve_row_match_status(row)
            if st == MATCH_UPCOMING:
                still_upcoming += 1
            elif st == MATCH_LIVE:
                live += 1
            results_updated += 1
            eval_counts = evaluate_activations_for_fixture(db, int(row.id))
            signals_evaluated += eval_counts.get("evaluated", 0)
            signals_pending += eval_counts.get("pending", 0)
            mem.set_counter("signals_evaluated", signals_evaluated)
            if do_stage:
                mem.mark_stage("after_signals_evaluation", db=db)
            try:
                from app.services.cecchino.cecchino_kpi_signals import revaluate_kpi_signals_for_fixture

                revaluate_kpi_signals_for_fixture(db, int(row.id))
                kpi_revaluated += 1
                mem.set_counter("kpi_revaluated", kpi_revaluated)
            except Exception:
                profile_errors += 1
                mem.set_counter("errors", profile_errors)
                logger.exception("KPI signals revaluate skipped fixture_id=%s", row.id)
            if do_stage:
                mem.mark_stage("after_kpi_revaluation", db=db)
            try:
                from app.services.cecchino.cecchino_purchasability_validation import (
                    evaluate_purchasability_validation_for_fixture,
                )

                with db.begin_nested():
                    evaluate_purchasability_validation_for_fixture(db, int(row.id))
                purchasability_evaluated += 1
                mem.set_counter("purchasability_evaluated", purchasability_evaluated)
            except Exception:
                profile_errors += 1
                mem.set_counter("errors", profile_errors)
                logger.exception(
                    "purchasability validation evaluate skipped fixture_id=%s", row.id
                )
            if do_stage:
                mem.mark_stage("after_purchasability_validation", db=db)
            try:
                from app.services.cecchino.cecchino_balance_v5_empirical import (
                    settle_balance_empirical_record,
                )

                with db.begin_nested():
                    settle_balance_empirical_record(db, fixture=row, commit=False)
                balance_settled += 1
                mem.set_counter("balance_settled", balance_settled)
            except Exception:
                profile_errors += 1
                mem.set_counter("errors", profile_errors)
                logger.exception(
                    "balance empirical settle skipped fixture_id=%s", row.id
                )
            if do_stage:
                mem.mark_stage("after_balance_settlement", db=db)
                mem.end_stage_sample()
            else:
                mem.touch_peak(db=db)

            fixtures_processed += 1
            mem.set_counter("fixtures_processed", fixtures_processed)

        mem.mark("before_second_pass", db=db)

        # Passata mirata: unresolved con kickoff trascorso → lookup per provider_fixture_id
        for row in rows:
            if int(row.id) in rescheduled_today_ids:
                continue
            if not today_row_needs_past_kickoff_id_reconciliation(row, now=now_utc):
                continue
            pid = int(row.provider_fixture_id)
            if pid in id_fetched:
                continue
            try:
                api_item = af_client.get_fixture_by_id(pid)
                api_calls += 1
                id_fetched.add(pid)
                mem.set_counter("api_calls", api_calls)
            except ApiFootballError as exc:
                warnings.append(f"past_kickoff_reconcile_failed:{pid}:{exc}")
                profile_errors += 1
                mem.set_counter("errors", profile_errors)
                continue
            if not api_item:
                warnings.append(f"past_kickoff_reconcile_not_found:{pid}")
                continue

            provider_ko = parse_provider_kickoff(api_item)
            short = parse_provider_status_short(api_item)
            if provider_ko is not None and provider_kickoff_moved_to_other_day(
                provider_kickoff=provider_ko,
                scan_date=resolved,
                timezone_str=timezone,
            ):
                apply_old_today_rescheduled_postponed(row, provider_kickoff=provider_ko)
                rescheduled_today_ids.add(int(row.id))
                continue
            if short in {"PST", "SUSP", "INT"}:
                apply_display_from_api(row, api_item)
                row.raw_fixture_json = api_item
            else:
                apply_display_from_api(row, api_item)
                row.raw_fixture_json = api_item

        # Ricalcola tally dopo eventuale reconciliation past-kickoff
        still_upcoming = 0
        live = 0
        for row in rows:
            st = _resolve_row_match_status(row)
            if st == MATCH_UPCOMING:
                still_upcoming += 1
            elif st == MATCH_LIVE:
                live += 1

        mem.mark("after_second_pass", db=db)

        try:
            from app.services.cecchino.cecchino_balance_v5_readiness import (
                BALANCE_READINESS_SNAPSHOT_FAILED_NON_BLOCKING,
                safe_upsert_balance_readiness_daily_snapshot,
            )

            readiness_out = safe_upsert_balance_readiness_daily_snapshot(
                phase="after_update_results",
                scan_date=resolved,
            )
            if readiness_out.get("status") == "skipped":
                code = str(
                    readiness_out.get("warning_code")
                    or BALANCE_READINESS_SNAPSHOT_FAILED_NON_BLOCKING
                )
                if code not in warnings:
                    warnings.append(code)
        except Exception:
            logger.exception("balance readiness snapshot skipped after update-results")

        try:
            from app.services.cecchino.cecchino_goal_intensity_v5 import attach_results_for_rows

            rows_for_goal_result_attach = [
                row for row in rows if int(row.id) not in rescheduled_today_ids
            ]
            attach_results_for_rows(db, rows_for_goal_result_attach, commit=False)
        except Exception:
            logger.exception("goal intensity v5 attach skipped after update-results")

        mem.mark("after_readiness_goal", db=db)
        mem.mark("before_commit", db=db)
        db.commit()
        mem.mark("before_return", db=db)
        return {
            "status": "ok",
            "version": CECCHINO_TODAY_VERSION,
            "date": resolved.isoformat(),
            "fixtures_checked": len(rows),
            "results_updated": results_updated,
            "still_upcoming": still_upcoming,
            "live": live,
            "failed": failed,
            "warnings": warnings,
            "api_calls": api_calls,
            "signals_evaluated": signals_evaluated,
            "signals_pending": signals_pending,
        }


def _kpi_panel_needs_rebuild(kpi_panel: dict[str, Any] | None) -> bool:
    if not kpi_panel or not isinstance(kpi_panel, dict):
        return True
    version = str(kpi_panel.get("version") or "")
    if version not in CECCHINO_KPI_V2_ACCEPTED_VERSIONS and not version.startswith("cecchino_kpi_v2_"):
        return True
    # Force rebuild se policy Book vecchia (Betfair-only contract) su fixture operative
    if version == CECCHINO_KPI_V2_VERSION_LEGACY_BETFAIR:
        return True
    if version != KPI_V2_VERSION:
        return True
    rows = kpi_panel.get("rows") or []
    if not rows:
        return True
    data_rows = [r for r in rows if isinstance(r, dict)]
    if not data_rows:
        return True
    if all(r.get("quota_book") is None for r in data_rows):
        return True
    if any(not (r.get("segno") or r.get("label")) for r in data_rows):
        return True
    return False


def _resolve_kpi_panel_for_detail(
    row: CecchinoTodayFixture,
    db: Session,
    *,
    snapshot_only: bool = False,
) -> dict[str, Any] | None:
    """Normalizza o ricostruisce KPI v2 da snapshot/DB per il dettaglio API.

    Con snapshot_only=True (dettaglio storico): solo kpi_panel_json / odds_snapshot_json,
    mai load_betfair_odds_payload dal DB.
    """
    kpi = row.kpi_panel_json
    if not _kpi_panel_needs_rebuild(kpi):
        return normalize_kpi_panel_rows(kpi)

    output = row.cecchino_output_json or {}
    final_odds = (output.get("final") or {}) if isinstance(output, dict) else {}

    betfair_payload = build_betfair_payload_from_snapshot(
        row.odds_snapshot_json,
        source="cached_betfair_odds",
        home_team_name=row.home_team_name,
        away_team_name=row.away_team_name,
    )
    if (
        not snapshot_only
        and betfair_payload.get("status") == "not_available"
        and row.competition_id
        and row.local_fixture_id
    ):
        betfair_payload = load_betfair_odds_payload(
            db,
            competition_id=int(row.competition_id),
            fixture_id=int(row.local_fixture_id),
        )

    if betfair_payload.get("status") == "not_available" and kpi:
        return normalize_kpi_panel_rows(kpi)

    goal_markets = output.get("goal_markets") if isinstance(output, dict) else None
    panel = build_cecchino_kpi_panel_v2_betfair(
        final_odds=final_odds,
        betfair_payload=betfair_payload,
        goal_markets=goal_markets,
    )
    meta = read_odds_meta(row.odds_snapshot_json)
    if meta:
        panel["odds_meta"] = meta
    return panel


def get_today_fixture_header(db: Session, today_fixture_id: int) -> dict[str, Any] | None:
    """Solo l'intestazione della partita (05/12/2026): la scheda di Cecchino Today mostra la sola V5, quindi non
    servono KPI, segnali, Balance e acquistabilita' calcolati a ogni clic. Il Diario usa ancora il dettaglio completo."""
    row = db.get(CecchinoTodayFixture, int(today_fixture_id))
    if row is None:
        return None
    today_id = int(row.id)
    return {
        "status": "ok",
        "light": True,
        "version": CECCHINO_TODAY_VERSION,
        "id": today_id,
        "today_fixture_id": today_id,
        "scan_date": row.scan_date.isoformat(),
        "provider_fixture_id": int(row.provider_fixture_id),
        "local_fixture_id": int(row.local_fixture_id) if row.local_fixture_id else None,
        "country_name": row.country_name,
        "league_name": row.league_name,
        "home_team_name": row.home_team_name,
        "away_team_name": row.away_team_name,
        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
        "fixture_status": row.fixture_status,
        "match_display_status": row.match_display_status,
        "score": row_score_payload(row),
        "warnings": [],
    }


def get_today_fixture_detail(db: Session, today_fixture_id: int) -> dict[str, Any] | None:
    row = db.get(CecchinoTodayFixture, int(today_fixture_id))
    if row is None:
        return None
    if row.eligibility_status != ELIGIBILITY_ELIGIBLE:
        return {
            "status": "error",
            "code": "not_eligible",
            "message": "Fixture non eleggibile",
            "eligibility_status": row.eligibility_status,
        }

    technical = resolve_cecchino_technical_analysis_context(db, row)
    output = technical["cecchino_output"]
    kpi_panel = technical["kpi_panel"]
    expected_goal_engine_diagnostics = technical["expected_goal_engine_diagnostics"]
    fixture_identity_consistency = technical["fixture_identity_consistency"]
    balance_v5_snapshot_meta = technical["balance_v5_snapshot_meta"]
    balance_v5 = technical["balance_v5"]
    goal_intensity_v5 = technical["goal_intensity_v5"]
    goal_intensity_v5_preview = technical["goal_intensity_v5_preview"]
    signals_matrix = technical["signals_matrix"]
    signal_contract = technical["signal_contract"]

    picchetti_debug_summary = None
    if isinstance(output, dict) and output:
        full_debug = build_cecchino_picchetti_debug(
            cecchino_output=output,
            kpi_panel=kpi_panel,
        )
        picchetti_debug_summary = build_picchetti_debug_summary(full_debug)
    balance_analysis = build_balance_analysis_from_final(
        output.get("final") if isinstance(output, dict) else {},
    )
    goal_intensity_analysis = build_goal_intensity_for_today_row(db, row)
    icm_analysis = build_cecchino_icm_analysis(
        balance_analysis=balance_analysis,
        kpi_panel=kpi_panel,
    )
    if _legacy_modules_enabled():
        sync_cecchino_signal_activations(db, int(row.id))
    today_id = int(row.id)
    provider_fid = int(row.provider_fixture_id)
    local_fid = int(row.local_fixture_id) if row.local_fixture_id else None
    purch_v1 = resolve_purchasability_preview_for_detail(
        row=row,
        kpi_panel=kpi_panel if isinstance(kpi_panel, dict) else None,
    )
    purch_v2 = resolve_purchasability_preview_v2_for_detail(
        row=row,
        kpi_panel=kpi_panel if isinstance(kpi_panel, dict) else None,
        db=db,
    )
    purch_v3 = resolve_purchasability_preview_v3_for_detail(
        row=row,
        kpi_panel=kpi_panel if isinstance(kpi_panel, dict) else None,
    )
    output_for_v31 = output if isinstance(output, dict) else {}
    persisted_v31 = resolve_valid_persisted_purchasability_v31(
        output_for_v31.get("purchasability_preview_v31")
    )
    if persisted_v31 is not None:
        hr_by_market_detail: dict[str, dict[str, Any]] = {}
        purch_v31 = resolve_purchasability_preview_v31_for_detail(
            row=row,
            kpi_panel=kpi_panel if isinstance(kpi_panel, dict) else None,
            historical_by_market=None,
        )
    else:
        try:
            hr_ctx = get_or_build_hr_history_context(db, date_to=row.scan_date)
            hr_by_market_detail = resolve_hr_by_market_for_fixture(
                db,
                row,
                kpi_panel if isinstance(kpi_panel, dict) else None,
                history_context=hr_ctx,
            )
        except Exception:
            hr_by_market_detail = {}
        purch_v31 = resolve_purchasability_preview_v31_for_detail(
            row=row,
            kpi_panel=kpi_panel if isinstance(kpi_panel, dict) else None,
            historical_by_market=hr_by_market_detail,
        )
    v35_detail = resolve_purchasability_preview_v35_for_detail(row=row)
    v35_v2_detail = resolve_purchasability_preview_v35_v2_for_detail(row=row)
    # Statistiche osservazionali Acquistabilita' V1/V2: non mostrate in nessuna pagina e costose
    # (rileggevano tutte le valutazioni storiche a ogni apertura, ~3 s). Campi lasciati vuoti.
    obs_v1: dict[str, Any] = {}
    obs_v2: dict[str, Any] = {}
    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "id": today_id,
        "today_fixture_id": today_id,
        "scan_date": row.scan_date.isoformat(),
        "provider_source": PROVIDER_API_FOOTBALL,
        "provider_fixture_id": provider_fid,
        "local_fixture_id": local_fid,
        "fixture_ids": {
            "today_fixture_id": today_id,
            "local_fixture_id": local_fid,
            "provider_fixture_id": provider_fid,
        },
        "competition_id": int(row.competition_id) if row.competition_id else None,
        "country_name": row.country_name,
        "league_name": row.league_name,
        "home_team_name": row.home_team_name,
        "away_team_name": row.away_team_name,
        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
        "fixture_status": row.fixture_status,
        # risultato primo tempo e finale anche nell'intestazione del dettaglio (richiesta 13/10/2026)
        "match_display_status": row.match_display_status,
        "score": row_score_payload(row),
        "odds_snapshot": row.odds_snapshot_json,
        "stats_snapshot": row.stats_snapshot_json,
        "cecchino_output": output,
        "signals_matrix": signals_matrix,
        "signal_contract": signal_contract,
        "kpi_panel": kpi_panel,
        "kpi_panel_v2": kpi_panel,
        "picchetti_debug_summary": picchetti_debug_summary,
        "icm_analysis": icm_analysis,
        "balance_analysis": balance_analysis,
        "balance_v5": balance_v5,
        "balance_v5_snapshot_meta": balance_v5_snapshot_meta,
        "fixture_identity_consistency": fixture_identity_consistency,
        "goal_intensity_analysis": goal_intensity_analysis,
        "goal_intensity_v5": goal_intensity_v5,
        "goal_intensity_v5_preview": goal_intensity_v5_preview,
        "expected_goal_engine_diagnostics": expected_goal_engine_diagnostics,
        "purchasability_preview": purch_v1,
        "purchasability_preview_v2": purch_v2,
        "purchasability_preview_v3": purch_v3,
        "purchasability_preview_v31": purch_v31,
        "purchasability_preview_v35": v35_detail["purchasability_preview_v35"],
        "purchasability_v35_snapshot_status": v35_detail[
            "purchasability_v35_snapshot_status"
        ],
        "purchasability_v35_snapshot_reason": v35_detail[
            "purchasability_v35_snapshot_reason"
        ],
        "purchasability_preview_v35_v2": v35_v2_detail[
            "purchasability_preview_v35_v2"
        ],
        "purchasability_v35_v2_snapshot_status": v35_v2_detail[
            "purchasability_v35_v2_snapshot_status"
        ],
        "purchasability_v35_v2_snapshot_reason": v35_v2_detail[
            "purchasability_v35_v2_snapshot_reason"
        ],
        "purchasability_observational_v1_1": obs_v1,
        "purchasability_observational_v2": obs_v2,
        "purchasability_comparison": build_purchasability_comparison(
            purch_v1 if isinstance(purch_v1, dict) else None,
            purch_v2 if isinstance(purch_v2, dict) else None,
        ),
        "bookmaker_odds_detail": build_bookmaker_odds_detail(kpi_panel),
        "cecchino_link": (
            f"/cecchino?competition_id={row.competition_id}&fixture_id={row.local_fixture_id}"
            if row.competition_id and row.local_fixture_id
            else None
        ),
        "warnings": list(row.warnings_json or []),
    }


def list_excluded_today(
    db: Session,
    *,
    scan_date: date | None = None,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
) -> dict[str, Any]:
    """Lista escluse con diagnostica arricchita."""
    return list_excluded_today_enriched(db, scan_date=scan_date, timezone=timezone)


def _sample_from_stats_snapshot(stats_snapshot: dict[str, Any] | None, key: str) -> int:
    if not stats_snapshot:
        return 0
    block = (stats_snapshot.get("input_snapshot") or stats_snapshot).get(key) or {}
    if isinstance(block, dict):
        return int(block.get("sample_count") or 0)
    return 0


def build_bookmaker_debug(row: CecchinoTodayFixture) -> dict[str, str]:
    odds = row.odds_snapshot_json or {}
    books = odds.get("bookmakers") or {}
    missing_list = list(odds.get("missing") or [])
    out: dict[str, str] = {}
    for name in _BOOKMAKER_NAMES:
        if name in books:
            vals = books[name]
            if isinstance(vals, dict) and all(vals.get(k) is not None for k in ("HOME", "DRAW", "AWAY")):
                out[name] = "available"
            else:
                out[name] = "missing_1x2"
        elif name in missing_list:
            out[name] = "missing_1x2" if books else "missing"
        else:
            out[name] = "missing"
    if row.eligibility_status == ELIGIBILITY_EXCLUDED_MISSING_BOOKMAKER:
        for name in _BOOKMAKER_NAMES:
            if out.get(name) != "available":
                out[name] = "missing"
    elif row.eligibility_status == ELIGIBILITY_EXCLUDED_MISSING_1X2:
        for name in _BOOKMAKER_NAMES:
            if out.get(name) != "available":
                out[name] = "missing_1x2"
    return out


def build_stats_debug(row: CecchinoTodayFixture) -> dict[str, Any]:
    snap = row.stats_snapshot_json or {}
    status = "available"
    if row.eligibility_status == ELIGIBILITY_EXCLUDED_INSUFFICIENT_STATS:
        status = "insufficient"
    elif row.stats_status == "insufficient":
        status = "insufficient"
    elif not snap and row.eligibility_status not in (ELIGIBILITY_ELIGIBLE,):
        status = "insufficient"
    return {
        "status": status,
        "home_context_sample": _sample_from_stats_snapshot(snap, KEY_HOME_CONTEXT),
        "away_context_sample": _sample_from_stats_snapshot(snap, KEY_AWAY_CONTEXT),
        "home_total_sample": _sample_from_stats_snapshot(snap, KEY_HOME_TOTAL),
        "away_total_sample": _sample_from_stats_snapshot(snap, KEY_AWAY_TOTAL),
    }


def build_competition_filter_debug(row: CecchinoTodayFixture) -> dict[str, Any]:
    if row.eligibility_status in _COMPETITION_EXCLUDED_STATUSES:
        return {"allowed": False, "reason": row.eligibility_status}
    return {"allowed": True, "reason": None}


def build_fixture_status_debug(row: CecchinoTodayFixture) -> dict[str, Any]:
    raw = row.raw_fixture_json or {}
    fx = raw.get("fixture") or {}
    status_block = fx.get("status") or {}
    short = row.fixture_status or status_block.get("short") or "unknown"
    message = None
    if row.eligibility_status == ELIGIBILITY_EXCLUDED_STARTED:
        message = "Esclusa perché partita già iniziata o conclusa al momento dello scan"
    return {
        "fixture_status_at_scan": short,
        "elapsed_at_scan": status_block.get("elapsed"),
        "message": message,
    }


def build_exclusion_reason_message(row: CecchinoTodayFixture) -> str | None:
    if row.eligibility_status == ELIGIBILITY_EXCLUDED_MISSING_BOOKMAKER:
        bm = build_bookmaker_debug(row)
        missing = [n for n in _BOOKMAKER_NAMES if bm.get(n) != "available"]
        if missing:
            return f"Esclusa perché manca {' / '.join(missing)}"
    labels = {
        ELIGIBILITY_EXCLUDED_MISSING_1X2: "Esclusa perché mancano quote reali Bet365 su 1X2 o Over/Under 2.5",
        ELIGIBILITY_EXCLUDED_INSUFFICIENT_STATS: "Esclusa perché statistiche insufficienti",
        ELIGIBILITY_EXCLUDED_MISSING_PICCHETTO: "Esclusa perché un picchetto Cecchino obbligatorio non è calcolabile",
        ELIGIBILITY_EXCLUDED_ZERO_PROBABILITY: "Esclusa per probabilità zero su 1/X/2",
        ELIGIBILITY_EXCLUDED_CECCHINO_NOT_CALCULABLE: "Esclusa perché le quote finali Cecchino non sono calcolabili",
        ELIGIBILITY_EXCLUDED_KPI_NOT_CALCULABLE: "Esclusa perché il KPI 1X2 non è calcolabile",
        ELIGIBILITY_EXCLUDED_LEAKAGE_FAILED: "Esclusa perché il leakage check non è superato",
        ELIGIBILITY_EXCLUDED_DATA_ERROR: row.eligibility_reason
        or "Esclusa perché i dati di una squadra non sono affidabili (due squadre con lo stesso codice)",
    }
    if row.eligibility_status in labels:
        return labels[row.eligibility_status]
    if row.eligibility_status in _COMPETITION_EXCLUDED_STATUSES:
        return f"Esclusa per filtro competizione ({row.eligibility_status})"
    if row.eligibility_status == ELIGIBILITY_EXCLUDED_STARTED:
        return "Esclusa perché partita già iniziata al momento dello scan"
    return row.eligibility_reason


def _excluded_fixture_payload(row: CecchinoTodayFixture, db: Session | None = None) -> dict[str, Any]:
    reason_msg = build_exclusion_reason_message(row)
    stats_snap = row.stats_snapshot_json or {}
    payload = {
        "id": int(row.id),
        "provider_fixture_id": int(row.provider_fixture_id),
        "home_team_name": row.home_team_name,
        "away_team_name": row.away_team_name,
        "league_name": row.league_name,
        "country_name": row.country_name,
        "kickoff": safe_isoformat(row.kickoff, field_name="kickoff"),
        "eligibility_status": row.eligibility_status,
        "eligibility_reason": reason_msg or row.eligibility_reason,
        "blocking_reasons": list(row.blocking_reasons_json or []),
        "bookmaker_debug": build_bookmaker_debug(row),
        "stats_debug": build_stats_debug(row),
        "cecchino_debug": build_cecchino_debug(row.cecchino_output_json),
        "kpi_debug": build_kpi_debug(
            row.kpi_panel_json,
            eligibility_status=row.eligibility_status,
            eligibility_reason=row.eligibility_reason,
            blocking_reasons=list(row.blocking_reasons_json or []),
        ),
        "datetime_debug": build_datetime_debug(row.kickoff, raw_fixture=row.raw_fixture_json),
        "import_info": list(stats_snap.get("import_info") or []),
        "competition_filter_debug": build_competition_filter_debug(row),
        "fixture_status_debug": build_fixture_status_debug(row),
        "warnings": list(row.warnings_json or []),
    }
    if db is not None:
        payload["api_usage_debug"] = build_api_usage_debug_for_fixture(
            db,
            provider_fixture_id=int(row.provider_fixture_id),
            scan_date=row.scan_date,
        )
    return payload


def list_excluded_today_enriched(
    db: Session,
    *,
    scan_date: date | None = None,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
) -> dict[str, Any]:
    resolved = resolve_scan_date(scan_date, timezone)
    rows = list(
        db.scalars(
            select(CecchinoTodayFixture)
            .where(
                CecchinoTodayFixture.scan_date == resolved,
                CecchinoTodayFixture.eligibility_status != ELIGIBILITY_ELIGIBLE,
            )
            .order_by(CecchinoTodayFixture.eligibility_status, CecchinoTodayFixture.kickoff.asc()),
        ).all(),
    )
    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "scan_date": resolved.isoformat(),
        "total": len(rows),
        "fixtures": [_excluded_fixture_payload(r, db) for r in rows],
        "scan_meta": get_day_scan_meta(db, resolved, timezone=timezone),
    }


def _aggregate_scan_dates(db: Session) -> dict[date, dict[str, Any]]:
    rows = db.execute(
        select(
            CecchinoTodayFixture.scan_date,
            func.count().filter(CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE).label(
                "eligible_count",
            ),
            func.count().filter(CecchinoTodayFixture.eligibility_status != ELIGIBILITY_ELIGIBLE).label(
                "excluded_count",
            ),
            func.count().filter(
                CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE,
                or_(
                    CecchinoTodayFixture.match_display_status == MATCH_UPCOMING,
                    CecchinoTodayFixture.match_display_status.is_(None),
                ),
            ).label("upcoming_count"),
            func.count().filter(
                CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE,
                CecchinoTodayFixture.match_display_status == MATCH_LIVE,
            ).label("live_count"),
            func.count().filter(
                CecchinoTodayFixture.eligibility_status == ELIGIBILITY_ELIGIBLE,
                CecchinoTodayFixture.match_display_status == MATCH_FINISHED,
            ).label("finished_count"),
            func.max(CecchinoTodayFixture.updated_at).label("last_scan_at"),
        ).group_by(CecchinoTodayFixture.scan_date),
    ).all()
    out: dict[date, dict[str, Any]] = {}
    for scan_date, eligible, excluded, upcoming, live, finished, last_at in rows:
        out[scan_date] = {
            "eligible_count": int(eligible or 0),
            "excluded_count": int(excluded or 0),
            "upcoming_count": int(upcoming or 0),
            "live_count": int(live or 0),
            "finished_count": int(finished or 0),
            "last_scan_at": last_at.isoformat() if last_at else None,
            "has_scan": True,
        }
    return out


def get_day_scan_meta(
    db: Session,
    scan_date: date,
    *,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
) -> dict[str, Any]:
    agg = _aggregate_scan_dates(db).get(scan_date)
    if agg is None:
        return {
            "has_scan": False,
            "is_scanned": False,
            "eligible_count": 0,
            "excluded_count": 0,
            "upcoming_count": 0,
            "live_count": 0,
            "finished_count": 0,
            "last_scan_at": None,
            "day_status": "pending",
            "scan_state": "not_scanned",
        }
    return {
        **agg,
        "is_scanned": True,
        "day_status": "available",
        "scan_state": "scanned",
    }


_WEEKDAY_IT = ("Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom")


def _timeline_day_label(d: date, today: date, tomorrow: date) -> str:
    if d == today:
        return "Oggi"
    if d == tomorrow:
        return "Domani"
    return _WEEKDAY_IT[d.weekday()]


def list_available_days(
    db: Session,
    *,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    window_days: int = CECCHINO_TODAY_TIMELINE_WINDOW_DAYS,
) -> dict[str, Any]:
    from app.services.cecchino.cecchino_today_scan_job_service import (
        get_active_jobs_by_dates,
        get_latest_jobs_by_dates,
        recover_stale_scan_jobs,
    )

    recover_stale_scan_jobs(db)
    today = rome_today(timezone)
    tomorrow = rome_tomorrow(timezone)
    agg = _aggregate_scan_dates(db)

    day_dates: list[date] = [today + timedelta(days=offset) for offset in range(-window_days, window_days + 1)]
    active_jobs = get_active_jobs_by_dates(db, day_dates)
    latest_jobs = get_latest_jobs_by_dates(db, day_dates)

    day_entries: list[dict[str, Any]] = []
    for d in day_dates:
        meta = agg.get(d)
        has_scan = meta is not None
        active_job = active_jobs.get(d)
        latest_job = latest_jobs.get(d)
        scan_job_status = active_job.status if active_job else None
        scan_job_id = active_job.job_id if active_job else None

        if active_job is not None:
            scan_status = active_job.status
            active_job_id = active_job.job_id
            scan_state = "scanning"
        elif latest_job is not None and latest_job.status in ("failed", "completed", "cancelled"):
            scan_status = latest_job.status
            active_job_id = latest_job.job_id
            scan_state = "error" if latest_job.status == "failed" else "scanned"
        elif has_scan:
            scan_status = "completed"
            active_job_id = latest_job.job_id if latest_job else None
            scan_state = "scanned"
        else:
            scan_status = "not_scanned"
            active_job_id = None
            scan_state = "not_scanned"

        day_entries.append(
            {
                "date": d.isoformat(),
                "label": _timeline_day_label(d, today, tomorrow),
                "is_today": d == today,
                "is_future": d > today,
                "is_scanned": has_scan,
                "eligible_count": int(meta["eligible_count"]) if meta else 0,
                "excluded_count": int(meta["excluded_count"]) if meta else 0,
                "upcoming_count": int(meta["upcoming_count"]) if meta else 0,
                "live_count": int(meta["live_count"]) if meta else 0,
                "finished_count": int(meta["finished_count"]) if meta else 0,
                "last_scan_at": meta.get("last_scan_at") if meta else None,
                "scan_state": scan_state,
                "status": "available" if has_scan else "pending",
                "scan_status": scan_status,
                "active_job_id": active_job_id,
                "scan_job_status": scan_job_status,
                "scan_job_id": scan_job_id or active_job_id,
            },
        )

    return {
        "status": "ok",
        "version": CECCHINO_TODAY_VERSION,
        "timezone": timezone,
        "today": today.isoformat(),
        "tomorrow": tomorrow.isoformat(),
        "selected_default": today.isoformat(),
        "days": day_entries,
    }


def cleanup_cecchino_today_snapshots(
    db: Session,
    *,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
    dry_run: bool = True,
    confirm: str | None = None,
    commit: bool = False,
) -> dict[str, Any]:
    """Cleanup manuale/admin — mai invocare da scan automatici.

    ATTENZIONE: DELETE su cecchino_today_fixtures cascada su cecchino_signal_activations
    (FK ondelete=CASCADE). Richiede dry_run=false, CECCHINO_ALLOW_DESTRUCTIVE_CLEANUP=true
    e confirm=DELETE_CECCHINO_HISTORY.
    """
    from app.core.config import get_settings

    today = rome_today(timezone)
    cutoff = today - timedelta(days=retention_days)
    base = {
        "cutoff_date": cutoff.isoformat(),
        "retention_days": retention_days,
        "protected_from": today.isoformat(),
        "dry_run": dry_run,
    }

    count_stmt = (
        select(func.count())
        .select_from(CecchinoTodayFixture)
        .where(CecchinoTodayFixture.scan_date < cutoff)
    )
    would_delete = int(db.scalar(count_stmt) or 0)

    if dry_run:
        return {
            **base,
            "status": "ok",
            "deleted": 0,
            "would_delete": would_delete,
            "message": "Dry run only — no rows deleted",
        }

    if not get_settings().cecchino_allow_destructive_cleanup:
        logger.warning(
            "Cecchino destructive cleanup blocked: CECCHINO_ALLOW_DESTRUCTIVE_CLEANUP is false",
        )
        return {
            **base,
            "status": "blocked",
            "reason": "env_flag_disabled",
            "deleted": 0,
            "would_delete": would_delete,
        }

    if confirm != CECCHINO_CLEANUP_CONFIRM_TOKEN:
        logger.warning("Cecchino destructive cleanup blocked: confirm token required")
        return {
            **base,
            "status": "blocked",
            "reason": "confirm_required",
            "deleted": 0,
            "would_delete": would_delete,
        }

    result = db.execute(
        delete(CecchinoTodayFixture).where(CecchinoTodayFixture.scan_date < cutoff),
    )
    deleted = int(result.rowcount or 0)
    if commit:
        db.commit()
    else:
        db.flush()
    return {
        **base,
        "status": "ok",
        "deleted": deleted,
        "would_delete": would_delete,
    }


def debug_search(
    db: Session,
    *,
    scan_date: date | None = None,
    q: str,
    timezone: str = DEFAULT_TODAY_TIMEZONE,
) -> dict[str, Any]:
    resolved = resolve_scan_date(scan_date, timezone)
    term = (q or "").strip()
    if not term:
        return {
            "status": "error",
            "message": "Parametro q obbligatorio",
            "scan_date": resolved.isoformat(),
            "results": [],
        }

    pattern = f"%{term}%"
    rows = list(
        db.scalars(
            select(CecchinoTodayFixture)
            .where(
                CecchinoTodayFixture.scan_date == resolved,
                or_(
                    CecchinoTodayFixture.home_team_name.ilike(pattern),
                    CecchinoTodayFixture.away_team_name.ilike(pattern),
                    CecchinoTodayFixture.league_name.ilike(pattern),
                    CecchinoTodayFixture.country_name.ilike(pattern),
                ),
            )
            .order_by(CecchinoTodayFixture.kickoff.asc()),
        ).all(),
    )

    results: list[dict[str, Any]] = []
    for row in rows:
        if row.eligibility_status == ELIGIBILITY_ELIGIBLE:
            results.append(
                {
                    "match_type": "eligible",
                    "fixture": _row_list_item(row),
                    "message": "Partita eleggibile",
                },
            )
        else:
            results.append(
                {
                    "match_type": "excluded",
                    "fixture": _excluded_fixture_payload(row, db),
                    "message": f"Esclusa: {row.eligibility_status}",
                },
            )

    if not results:
        return {
            "status": "ok",
            "scan_date": resolved.isoformat(),
            "query": term,
            "match_type": "not_found",
            "message": (
                "Partita non trovata nello scan persistito per questa data. "
                "Potrebbe non essere stata restituita da API-Football o non ancora scansionata."
            ),
            "results": [],
        }

    return {
        "status": "ok",
        "scan_date": resolved.isoformat(),
        "query": term,
        "results": results,
    }
