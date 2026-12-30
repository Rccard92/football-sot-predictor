from app.models.base import Base
from app.models.api_usage_event import ApiUsageEvent
from app.models.cecchino_goal_intensity_v5_preview import (
    CecchinoGoalIntensityV5PreviewBundle,
    CecchinoGoalIntensityV5PreviewSnapshot,
)
from app.models.cecchino_league_stats_cache import CecchinoLeagueStatsCache
from app.models.cecchino_prediction import CecchinoPrediction
from app.models.cecchino_kpi_signal_activation import CecchinoKpiSignalActivation
from app.models.cecchino_purchasability_evaluation import CecchinoPurchasabilityEvaluation
from app.models.cecchino_balance_v5_evaluation import CecchinoBalanceV5Evaluation
from app.models.cecchino_balance_v5_readiness_snapshot import (
    CecchinoBalanceV5ReadinessSnapshot,
)
from app.models.cecchino_balance_v5_governance_decision import (
    CecchinoBalanceV5GovernanceDecision,
)
from app.models.cecchino_signal_activation import CecchinoSignalActivation
from app.models.cecchino_signal_min_book_odd_setting import CecchinoSignalMinBookOddSetting
from app.models.cecchino_today_fixture import CecchinoTodayFixture
from app.models.cecchino_today_scan_job import CecchinoTodayScanJob
from app.models.cecchino_lab_dataset import CecchinoLabDataset
from app.models.cecchino_lab_import import CecchinoLabImport
from app.models.cecchino_lab_match import CecchinoLabMatch
from app.models.cecchino_lab_data_issue import CecchinoLabDataIssue
from app.models.cecchino_lab_historical_scan_run import CecchinoLabHistoricalScanRun
from app.models.cecchino_lab_historical_match_snapshot import (
    CecchinoLabHistoricalMatchSnapshot,
)
from app.models.cecchino_lab_historical_market_result import (
    CecchinoLabHistoricalMarketResult,
)
from app.models.cecchino_lab_purchasability_v3_replay_run import (
    CecchinoLabPurchasabilityV3ReplayRun,
)
from app.models.cecchino_lab_purchasability_v3_replay_result import (
    CecchinoLabPurchasabilityV3ReplayResult,
)
from app.models.cecchino_lab_goal_intensity_benchmark_job import (
    CecchinoLabGoalIntensityBenchmarkJob,
)
from app.models.cecchino_lab_goal_intensity_benchmark_row import (
    CecchinoLabGoalIntensityBenchmarkRow,
)
from app.models.cecchino_lab_league_pattern_analysis_snapshot import (
    CecchinoLabLeaguePatternAnalysisSnapshot,
)
from app.models.cecchino_run_v2 import (
    CecchinoRunV2MarketResult,
    CecchinoRunV2MatchSnapshot,
    CecchinoRunV2Run,
)
from app.models.cecchino_pattern_discovery_run import CecchinoPatternDiscoveryRun
from app.models.cecchino_discovered_pattern import CecchinoDiscoveredPattern
from app.models.cecchino_pattern_grid_run import CecchinoPatternGridRun
from app.models.cecchino_pattern_grid_candidate import CecchinoPatternGridCandidate
from app.models.cecchino_run_v2_pattern_insight import (
    CecchinoRunV2PatternInsightCandidate,
    CecchinoRunV2PatternInsightRun,
    CecchinoRunV2PatternValidation,
    CecchinoRunV2PatternValidationRun,
)
from app.models.cecchino_master_pattern import CecchinoMasterPattern, CecchinoMasterPatternBuild
from app.models.cecchino_live_prediction import CecchinoLivePrediction
from app.models.api_football_data import ApiFootballFixtureFetch, ApiFootballLeagueCoverage, CecchinoBet365MarketLine
from app.models.cecchino_xg_league_tag import CecchinoXgLeagueTag
from app.models.app_user import AppLoginEvent, AppUser, AppUserSession
from app.models.analyst_journal import AnalystCycle, AnalystEntry, AnalystEntryReview, AnalystMatchNote, AnalystSetting
from app.models.analyst_extra import AnalystCalendarDay, AnalystInjury, AnalystLineup, AnalystOddsRead, AnalystTeamGame
from app.models.analyst_capitolato import (
    AnalystEntryChange,
    AnalystEntryPhoto,
    AnalystLeagueZones,
    AnalystSeasonCalendar,
    AnalystPaperPlay,
    AnalystVenueGeo,
    AnalystWeather,
)
from app.models.analyst_progression import (
    AnalystCapitalMove,
    AnalystProgression,
    AnalystProgressionEntry,
    AnalystProgressionLog,
    AnalystProgressionMonth,
)
from app.models.analyst_segni import AnalystPaperBank, AnalystSegniEntry, AnalystSegniLog, AnalystSegniProgression
from app.models.analyst_news import AnalystNewsSearch
from app.models.analyst_sign_daily import AnalystSignDaily
from app.models.push_notification import PushEvent, PushPrefs, PushSubscription
from app.models.cecchino_v3 import (
    CecchinoV3EvaluatorPlay,
    CecchinoV3EvaluatorRun,
    CecchinoV3FinalRun,
    CecchinoV3IndexRun,
    CecchinoV3MarketPrediction,
    CecchinoV3MatchIndex,
    CecchinoV3MatchPrediction,
    CecchinoV3Pattern,
    CecchinoV3PatternRun,
    CecchinoV3Run,
)
from app.models.competition import Competition
from app.models.fixture import Fixture
from app.models.fixture_lineup import FixtureLineup
from app.models.fixture_lineup_player import FixtureLineupPlayer
from app.models.fixture_missing_player import FixtureMissingPlayer
from app.models.fixture_provider_lineup import FixtureProviderLineup
from app.models.fixture_provider_lineup_player import FixtureProviderLineupPlayer
from app.models.fixture_lineup_refresh_impact import FixtureLineupRefreshImpact
from app.models.fixture_provider_mapping import FixtureProviderMapping
from app.models.fixture_player_stat import FixturePlayerStat
from app.models.fixture_team_stat import FixtureTeamStat
from app.models.ingestion_run import IngestionRun
from app.models.league import League
from app.models.player import Player
from app.models.player_availability import PlayerAvailability
from app.models.player_availability_event import PlayerAvailabilityEvent
from app.models.player_registry import PlayerRegistry
from app.models.player_match_stat import PlayerMatchStat
from app.models.player_season_profile import PlayerSeasonProfile
from app.models.player_team_season import PlayerTeamSeason
from app.models.player_provider_mapping import PlayerProviderMapping
from app.models.player_sot_profile import PlayerSotProfile
from app.models.referee import Referee
from app.models.fixture_referee import FixtureReferee
from app.models.referee_season_profile import RefereeSeasonProfile
from app.models.referee_fixture_card_summary import RefereeFixtureCardSummary
from app.models.season import Season
from app.models.standing import StandingEntry, StandingsSnapshot
from app.models.team import Team
from app.models.team_sot_feature import TeamSotFeature
from app.models.team_sot_prediction_adjustment import TeamSotPredictionAdjustment
from app.models.team_sot_prediction import TeamSotPrediction
from app.models.tracked_betting_pick import TrackedBettingPick
from app.models.bookmaker_market import BookmakerMarket
from app.models.fixture_bookmaker_odds import FixtureBookmakerOdds
from app.models.odds_bookmaker import OddsBookmaker
from app.models.odds_discovery_snapshot import OddsDiscoverySnapshot
from app.models.sportapi_fixture_odds_snapshot import SportApiFixtureOddsSnapshot
from app.models.sportapi_odds_market_mapping import SportApiOddsMarketMapping
from app.models.sportapi_odds_provider import SportApiOddsProvider
from app.models.cecchino_v4 import (  # Cecchino V4: tabelle proprie, additive
    CecchinoV4Challenger,
    CecchinoV4Exam,
    CecchinoV4Explanation,
    CecchinoV4Fixture,
    CecchinoV4FixtureFull,
    CecchinoV4PlayerOdds,
    CecchinoV4ProbableLineup,
    CecchinoV4SportApiEvent,
    CecchinoV4Job,
    CecchinoV4LeagueDay,
    CecchinoV4OddsSnapshot,
    CecchinoV4Injury,
    CecchinoV4PlayerMinutes,
    CecchinoV4Prediction,
    CecchinoV4Run,
    CecchinoV4Shortlist,
    CecchinoV4ShortlistItem,
    CecchinoV4TeamMap,
)
from app.models.cecchino_v5 import (  # Cecchino V5: giocate degli specialisti, quote trovate (scheda), analista AI
    CecchinoV5AnalystProposal,
    CecchinoV5AnalystReport,
    CecchinoV5AnalystVerdict,
    CecchinoV5FoundQuote,
    CecchinoV5MarketReport,
    CecchinoV5Play,
)

__all__ = [
    "AnalystCapitalMove",
    "AnalystProgression",
    "AnalystProgressionEntry",
    "AnalystProgressionLog",
    "AnalystPaperBank",
    "AnalystSegniEntry",
    "AnalystSegniLog",
    "AnalystNewsSearch",
    "AnalystSignDaily",
    "AnalystSegniProgression",
    "AnalystProgressionMonth",
    "CecchinoXgLeagueTag",
    "AppUser",
    "AppUserSession",
    "AppLoginEvent",
    "AnalystCycle",
    "AnalystEntry",
    "AnalystEntryReview",
    "AnalystMatchNote",
    "AnalystSetting",
    "AnalystCalendarDay",
    "AnalystInjury",
    "AnalystLineup",
    "AnalystOddsRead",
    "AnalystTeamGame",
    "AnalystEntryChange",
    "AnalystEntryPhoto",
    "AnalystLeagueZones",
    "AnalystSeasonCalendar",
    "AnalystPaperPlay",
    "AnalystVenueGeo",
    "AnalystWeather",
    "ApiUsageEvent",
    "Base",
    "CecchinoGoalIntensityV5PreviewBundle",
    "CecchinoGoalIntensityV5PreviewSnapshot",
    "CecchinoLeagueStatsCache",
    "CecchinoPrediction",
    "CecchinoKpiSignalActivation",
    "CecchinoPurchasabilityEvaluation",
    "CecchinoBalanceV5Evaluation",
    "CecchinoBalanceV5ReadinessSnapshot",
    "CecchinoBalanceV5GovernanceDecision",
    "CecchinoSignalActivation",
    "CecchinoSignalMinBookOddSetting",
    "CecchinoTodayFixture",
    "CecchinoTodayScanJob",
    "CecchinoLabDataset",
    "CecchinoLabImport",
    "CecchinoLabMatch",
    "CecchinoLabDataIssue",
    "CecchinoLabHistoricalScanRun",
    "CecchinoLabHistoricalMatchSnapshot",
    "CecchinoLabHistoricalMarketResult",
    "CecchinoLabPurchasabilityV3ReplayRun",
    "CecchinoLabPurchasabilityV3ReplayResult",
    "CecchinoLabGoalIntensityBenchmarkJob",
    "CecchinoLabGoalIntensityBenchmarkRow",
    "CecchinoLabLeaguePatternAnalysisSnapshot",
    "CecchinoRunV2Run",
    "CecchinoRunV2MatchSnapshot",
    "CecchinoRunV2MarketResult",
    "CecchinoPatternDiscoveryRun",
    "CecchinoDiscoveredPattern",
    "CecchinoPatternGridRun",
    "CecchinoPatternGridCandidate",
    "CecchinoRunV2PatternInsightRun",
    "CecchinoRunV2PatternInsightCandidate",
    "CecchinoRunV2PatternValidationRun",
    "CecchinoRunV2PatternValidation",
    "CecchinoV3Run",
    "CecchinoV3MatchPrediction",
    "CecchinoV3MarketPrediction",
    "CecchinoV3IndexRun",
    "CecchinoV3MatchIndex",
    "CecchinoV3EvaluatorRun",
    "CecchinoV3EvaluatorPlay",
    "CecchinoV3PatternRun",
    "CecchinoV3Pattern",
    "CecchinoV3FinalRun",
    "CecchinoMasterPatternBuild",
    "CecchinoMasterPattern",
    "CecchinoLivePrediction",
    "ApiFootballLeagueCoverage",
    "ApiFootballFixtureFetch",
    "CecchinoBet365MarketLine",
    "Competition",
    "Fixture",
    "FixtureLineup",
    "FixtureLineupPlayer",
    "FixtureMissingPlayer",
    "FixtureProviderLineup",
    "FixtureProviderLineupPlayer",
    "FixtureLineupRefreshImpact",
    "FixtureProviderMapping",
    "FixturePlayerStat",
    "FixtureTeamStat",
    "IngestionRun",
    "League",
    "Player",
    "PlayerAvailability",
    "PlayerAvailabilityEvent",
    "PlayerMatchStat",
    "PlayerRegistry",
    "PlayerSeasonProfile",
    "PlayerTeamSeason",
    "PlayerProviderMapping",
    "PlayerSotProfile",
    "Referee",
    "FixtureReferee",
    "RefereeSeasonProfile",
    "RefereeFixtureCardSummary",
    "Season",
    "StandingEntry",
    "StandingsSnapshot",
    "Team",
    "TeamSotFeature",
    "TeamSotPredictionAdjustment",
    "TeamSotPrediction",
    "TrackedBettingPick",
    "BookmakerMarket",
    "FixtureBookmakerOdds",
    "OddsBookmaker",
    "OddsDiscoverySnapshot",
    "SportApiOddsProvider",
    "SportApiFixtureOddsSnapshot",
    "SportApiOddsMarketMapping",
    "CecchinoV4Challenger",
    "CecchinoV4Exam",
    "CecchinoV4Explanation",
    "CecchinoV4Fixture",
    "CecchinoV4Job",
    "CecchinoV4LeagueDay",
    "CecchinoV4OddsSnapshot",
    "CecchinoV4Injury",
    "CecchinoV4PlayerMinutes",
    "CecchinoV4FixtureFull",
    "CecchinoV4PlayerOdds",
    "CecchinoV4ProbableLineup",
    "CecchinoV4SportApiEvent",
    "CecchinoV4Prediction",
    "CecchinoV4Run",
    "CecchinoV4Shortlist",
    "CecchinoV4ShortlistItem",
    "CecchinoV4TeamMap",
    "CecchinoV5AnalystProposal",
    "CecchinoV5AnalystReport",
    "CecchinoV5AnalystVerdict",
    "CecchinoV5FoundQuote",
    "CecchinoV5MarketReport",
    "CecchinoV5Play",
    "PushEvent",
    "PushPrefs",
    "PushSubscription",
]
