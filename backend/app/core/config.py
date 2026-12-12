from functools import lru_cache

from dotenv import load_dotenv
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    api_football_key: str = ""
    api_football_base_url: str = "https://v3.football.api-sports.io"
    api_football_daily_budget: int = 7500  # solo informativo (residuo teorico piano)
    api_football_cecchino_scan_max_calls: int = 1000  # deprecato: non interrompe più la scan
    api_football_safe_stop_remaining: int = 500  # deprecato: non interrompe più la scan
    cecchino_odds_bookmaker_fallback: bool = True
    cecchino_odds_negative_cache_hours: int = 6
    # Gate Phase A: senza 1X2 reale del bookmaker primario la partita non è eleggibile,
    # quindi niente chiamata di fallback a quel punto (il fallback resta in Phase B).
    cecchino_gate_requires_primary_1x2: bool = True
    # Quote del giorno lette a pagine (odds?date) prima delle chiamate per singola partita.
    cecchino_day_odds_listing_enabled: bool = True
    cecchino_league_stats_cache_hours: int = 12
    cecchino_league_stats_cache_hours_ok: int = 24
    cors_origins: str = (
        "https://frontend-staging-5729e.up.railway.app,"
        "http://localhost:5173,"
        "http://localhost:3000"
    )
    frontend_origins: str = ""
    app_env: str = "development"
    default_league_id: int = 135
    default_season: int = 2025
    default_competition_key: str = "serie_a_italy_2025"
    # Fallback numerico quando non c'è media lega (<3 partite o nessuna partita precedente in lega)
    sot_feature_fallback_baseline: float | None = 3.0

    # SportAPI RapidAPI (secondaria: mapping/lineups debug only — non usata nel modello se false)
    sportapi_enabled: bool = False
    sportapi_rapidapi_key: str = ""
    sportapi_rapidapi_host: str = "sportapi7.p.rapidapi.com"
    sportapi_base_url: str = "https://sportapi7.p.rapidapi.com"
    use_sportapi_lineups_in_model: bool = False
    use_sportapi_lineup_impact_in_model: bool = False

    # OpenAI (diagnostico laboratorio predittivo — opzionale)
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Job pre-match (cron Railway + pulsante Admin)
    cron_secret: str = Field(
        default="",
        validation_alias=AliasChoices("CRON_SECRET", "ADMIN_CRON_SECRET"),
    )
    # Sessione admin RUN V2: password e segreto di firma restano server-side.
    # Se vuoti, gli endpoint admin protetti rispondono 503 (fail-closed).
    admin_password: str = ""
    admin_session_secret: str = ""
    admin_session_ttl_minutes: int = 720
    # Audit in sola lettura per il server MCP (dal 20/10/2026): vuota = audit spento.
    audit_api_token: str = ""
    # Salute dei dati del Diario per la guardia del mattino del CF (05/12/2026 sera): chiave solo per quell'indirizzo,
    # in sola lettura. Vuota = indirizzo spento (il riquadro nel Report funziona lo stesso col login).
    diario_health_token: str = ""
    # Account utenti (dal 29/10/2026). Con auth_enforced=false il login funziona ma nulla e' bloccato:
    # si accende dopo aver creato gli account, cosi' nessuno resta chiuso fuori.
    auth_enforced: bool = False
    # email dell'accesso di emergenza (con ADMIN_PASSWORD); vuota = si usa la parola "admin"
    emergency_admin_email: str = ""
    user_session_days: int = 30
    # Dispositivi collegati insieme per account; 0 = nessun limite. 06/12/2026: prima 2, poi 3, poi tolto su
    # richiesta dell'utente ("togli il limite per il momento"): ogni browser e l'icona Home di iPhone/iPad
    # contano a parte, quindi il limite scollegava gente che usava solo i suoi dispositivi.
    user_max_devices: int = 0

    prematch_refresh_minutes_before: int = 30
    prematch_refresh_window_minutes: int = 10
    prematch_refresh_skip_recent_minutes: int = 8

    cecchino_allow_destructive_cleanup: bool = False

    # Precarica i Master Pattern all'avvio del server (prima scheda partita piu' veloce)
    cecchino_warm_pattern_cache: bool = False
    # Congelamento del 05/12/2026: i moduli che non servono ne' al Diario analisi ne' alla V5 sono fermi
    # (segnali KPI, segnali SI, acquistabilita', anteprima Goal Intensity V5, linee Bet365, registro live
    # V2/V2.5/V3.2, precaricamenti Bet Builder e Master Pattern, Confronto motori ridotto a V4 e V5).
    # I dati restano tutti; CECCHINO_LEGACY_MODULES_ENABLED=true riaccende tutto senza toccare il codice.
    cecchino_legacy_modules_enabled: bool = False
    # Diario analisi (09/11/2026): quota di chiusura delle giocate 60 minuti prima del calcio d'inizio
    analyst_closing_enabled: bool = True
    # Diario analisi (18/11/2026): seconda lettura a 75', calendario con le coppe, formazioni e indisponibili
    analyst_extras_enabled: bool = True
    # Progressioni (06/12/2026): chiusura in diretta delle giocate in progressione (cron ogni 10 minuti)
    analyst_live_settle_enabled: bool = True
    # 12/12/2026: da 100 a 400 chiamate al giorno (5% delle 7.500), perche' con la pagina Progressione aperta le partite
    # in corso si controllano ogni 2 minuti. Le ultime 100 restano al cron (progression_refresh.CRON_RESERVE)
    analyst_live_settle_daily_cap: int = 400
    # Notifiche push delle progressioni (09/12/2026): PUSH_ENABLED=false le spegne. Le chiavi VAPID, se non sono
    # nelle variabili, il backend le crea da solo la prima volta e le tiene nel database (analyst_settings).
    push_enabled: bool = True
    push_vapid_subject: str = "https://cecchino.app"
    push_vapid_public_key: str = ""
    push_vapid_private_key: str = ""
    # Cecchino 1-X-2 v2 (09/11/2026): fattore campo; 1.0 e 1.0 lo spengono senza rilascio (verifica a 30 giorni)
    cecchino_home_factor_1: float = 1.25
    cecchino_home_factor_x: float = 1.05

    # Cron formazioni pre-match: false = in pausa (esce subito, nessuna chiamata API-Football)
    cecchino_prematch_lineups_enabled: bool = True

    # Cecchino Today — scansione automatica sincrono (cron-ready; default disabilitato)
    cecchino_auto_scan_enabled: bool = False
    cecchino_auto_scan_timezone: str = "Europe/Rome"
    cecchino_auto_scan_primary_hour: int = 23
    cecchino_auto_scan_primary_minute: int = 0
    cecchino_auto_scan_recovery_hour: int = 23
    cecchino_auto_scan_recovery_minute: int = 50
    cecchino_auto_scan_window_minutes: int = 10
    cecchino_auto_scan_max_runtime_minutes: int = 120
    cecchino_auto_scan_transient_attempts: int = 2
    cecchino_auto_scan_transient_retry_delay_seconds: int = 60
    # Scansione serale sulla giornata successiva (23:00 / 23:50).
    cecchino_auto_scan_evening_enabled: bool = True
    # Scansione del mattino sulla giornata in corso, con recupero se fallisce.
    cecchino_auto_scan_morning_enabled: bool = False
    cecchino_auto_scan_morning_hour: int = 6
    cecchino_auto_scan_morning_minute: int = 0
    cecchino_auto_scan_morning_recovery_hour: int = 6
    cecchino_auto_scan_morning_recovery_minute: int = 45
    # Dal 05/11/2026 (richiesta dell'utente): il giro del mattino scansiona anche il giorno dopo, cosi' gli
    # analisti preparano oggi le partite di domani; il mattino seguente la stessa giornata si riscansiona
    # (righe aggiornate, non duplicate) con le quote del mattino. Spegnibile senza toccare il codice.
    cecchino_auto_scan_morning_include_tomorrow: bool = True
    # Al giro del mattino, prima della scansione: risultati dei giorni precedenti (stessa funzione del
    # pulsante "Aggiorna risultati giornata"). Spegnibile senza toccare il codice.
    cecchino_auto_results_enabled: bool = True
    cecchino_auto_results_days_back: int = 3
    cecchino_auto_results_stale_lookback_days: int = 30
    cecchino_auto_results_max_days: int = 10
    # Pagina Risultati del Bet Builder: memoria per partita riempita in sottofondo all'avvio.
    cecchino_warm_bet_builder_results: bool = True

    # Acquistabilità operativa (default V3; V3.1 solo post GO_FINAL via JSON runtime)
    operational_purchasability_version: str = "v3"
    purchasability_fallback_version: str = "v3"
    purchasability_validation_replay_id: int | None = None
    purchasability_validation_source_run_id: int | None = None
    purchasability_validation_decision: str | None = None
    purchasability_validation_decision_version: str | None = None
    purchasability_validation_formula_version: str | None = None
    purchasability_validated_at: str | None = None
    purchasability_validation_commit: str | None = None
    purchasability_strong_buy_message_allowed: bool = False

    @property
    def admin_cron_secret(self) -> str:
        """Retrocompatibilità: stesso valore di cron_secret."""
        return self.cron_secret

    @property
    def cors_origins_list(self) -> list[str]:
        raw = self.cors_origins
        if self.frontend_origins.strip():
            raw = f"{raw},{self.frontend_origins}" if raw else self.frontend_origins
        seen: set[str] = set()
        out: list[str] = []
        for part in raw.split(","):
            o = part.strip()
            if o and o not in seen:
                seen.add(o)
                out.append(o)
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()


def sportapi_configured() -> bool:
    """True se SportAPI è abilitata e la chiave RapidAPI è presente."""
    s = get_settings()
    return bool(s.sportapi_enabled) and bool((s.sportapi_rapidapi_key or "").strip())
