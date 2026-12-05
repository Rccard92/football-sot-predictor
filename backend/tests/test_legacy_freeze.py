"""Congelamento del 05/12/2026: con CECCHINO_LEGACY_MODULES_ENABLED spento restano solo i flussi del Diario e della V5."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings, get_settings
from app.core.legacy_freeze import legacy_modules_enabled


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setenv("CECCHINO_LEGACY_MODULES_ENABLED", "false")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_default_is_frozen():
    assert Settings.model_fields["cecchino_legacy_modules_enabled"].default is False


def test_switch_reads_settings(frozen):
    assert legacy_modules_enabled() is False


def test_goal_intensity_preview_skipped(frozen):
    from app.services.cecchino import cecchino_today_scan_job_service as svc

    db = MagicMock()
    with patch("app.services.cecchino.cecchino_goal_intensity_v5_preview.safe_preview_after_today_scan") as preview:
        svc._run_goal_intensity_preview(db, SimpleNamespace(scan_date=date(2026, 12, 5)), "job")
    preview.assert_not_called()
    db.scalars.assert_not_called()


def test_live_registry_keeps_data_connector_and_v3_but_not_bet365(frozen):
    from app.services.cecchino import cecchino_today_scan_job_service as svc

    db = MagicMock()
    job = SimpleNamespace(scan_date=date(2026, 12, 5))
    with (
        patch("app.services.cecchino_live.data_connector.run_data_connector", return_value={"calls_made": 3}) as conn,
        patch("app.services.cecchino_live.bet365_lines.store_lines_for_scan_date") as lines,
        patch("app.services.cecchino_live.registry.record_predictions", return_value={}) as record,
        patch("app.services.cecchino_live.registry.settle_predictions", return_value=0),
    ):
        out = svc._run_live_registry(db, job, "job")
    conn.assert_called_once()  # il Diario legge fixtures e fixture_team_stats
    record.assert_called_once()  # dentro gira la V3, che il Diario legge
    lines.assert_not_called()
    assert out == {"calls_made": 3}


def test_record_predictions_skips_v2_v25_keeps_v3(frozen):
    from app.services.cecchino_live import registry

    row = SimpleNamespace(id=1, kickoff=None, local_fixture_id=10)
    db = MagicMock()
    db.scalars.return_value.all.return_value = [row]
    with (
        patch.object(registry, "_upsert") as upsert,
        patch.object(registry, "_record_v3") as v3,
        patch("app.services.cecchino_live.v25_live.compute_v25_live") as v25,
    ):
        registry.record_predictions(db, scan_date=date(2026, 12, 5))
    upsert.assert_not_called()
    v25.assert_not_called()
    v3.assert_called_once()


def test_engines_compare_loads_only_v4_v5(frozen):
    from app.services.cecchino_v5 import serving

    with patch.object(serving, "load_plays", return_value=([], {})) as load:
        payload = serving._compute(MagicMock(), 30)
    assert load.call_args.kwargs["only"] == {"v4", "v5"}
    assert payload["totals"] == []


def test_load_plays_only_filter():
    from app.services.audit import models_compare

    called: list[str] = []

    def fake(name):
        def loader(db, a, b):
            called.append(name)
            return []

        return loader

    with patch.dict(models_compare.ENGINES, {k: fake(k) for k in models_compare.ENGINES}, clear=True):
        models_compare.load_plays(MagicMock(), date(2026, 11, 1), date(2026, 12, 5), only={"v5"})
    assert called == ["v5"]
