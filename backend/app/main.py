import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.routes import api_router

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="Serie A SOT Predictor API",
    version="0.1.0",
    description="API per analisi statistiche e previsioni tiri in porta (MVP).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(api_router)


@app.on_event("startup")
def warm_pattern_cache() -> None:
    """Master Pattern caricati in sottofondo: l'avvio non aspetta e la prima scheda non paga il caricamento."""
    # 05/12/2026: congelato con i moduli legacy (i pattern si caricano comunque al primo uso)
    if not settings.cecchino_warm_pattern_cache or not settings.cecchino_legacy_modules_enabled:
        return
    import threading

    from app.services.cecchino_live.pattern_signals import warm_winners_cache

    threading.Thread(target=warm_winners_cache, name="warm-pattern-cache", daemon=True).start()


@app.on_event("startup")
def warm_bet_builder_results_cache() -> None:
    """Risultati del Bet Builder pre-calcolati in sottofondo, 60 secondi dopo l'avvio: la prima ricerca
    sulla pagina Risultati non attende il calcolo di due mesi di partite."""
    # 05/12/2026: Bet Builder congelato, niente calcolo di due mesi di partite in memoria all'avvio
    if not getattr(settings, "cecchino_warm_bet_builder_results", True) or not settings.cecchino_legacy_modules_enabled:
        return
    import threading
    import time

    def _run() -> None:
        time.sleep(60)
        from app.services.cecchino.cecchino_bet_builder_results import warm_bet_builder_results_cache as warm

        warm()

    threading.Thread(target=_run, name="warm-bet-builder-results", daemon=True).start()


@app.on_event("startup")
def warm_engines_compare_cache() -> None:
    """Confronto motori (pagina /confronto-motori) pre-calcolato 120 secondi dopo l'avvio: a freddo dura un minuto."""
    import threading
    import time

    def _run() -> None:
        time.sleep(120)
        from app.services.cecchino_v5.serving import warm

        warm(30)

    threading.Thread(target=_run, name="warm-engines-compare", daemon=True).start()


@app.on_event("startup")
def start_kpi_signals_catchup() -> None:
    """Segnali KPI (30/12/2026): i giorni rimasti vuoti dal 07/12 si ricreano da soli, 3 minuti dopo l'avvio."""
    if not settings.analyst_closing_enabled:
        return
    import threading

    from app.services.cecchino.cecchino_kpi_signals_catchup import run_in_background

    threading.Thread(target=run_in_background, name="kpi-signals-catchup", daemon=True).start()


@app.on_event("startup")
def start_release_check() -> None:
    """Controlli di rilascio del Diario (30/12/2026): la risposta e' in GET /api/health/release."""
    from app.services.analyst.release_check import disable, start

    start() if settings.analyst_closing_enabled else disable()


@app.on_event("startup")
def start_analyst_closing() -> None:
    """Diario analisi: ogni 5 minuti rilegge le quote delle partite con una giocata, 60 minuti prima del calcio
    d'inizio, e calcola il CLV (documento "Modifiche" di Giovanni, 09/11/2026). Una chiamata per partita."""
    if not settings.analyst_closing_enabled or not settings.api_football_key:
        return
    import threading

    from app.services.analyst.closing import closing_loop

    threading.Thread(target=closing_loop, name="analyst-closing", daemon=True).start()
    # 05/12/2026 (correttivi di Giovanni, prompt 3): seconda lettura in un giro suo, ogni 2 minuti
    from app.services.analyst.odds_reads import second_read_loop

    threading.Thread(target=second_read_loop, name="analyst-second-read", daemon=True).start()


@app.on_event("startup")
def start_analyst_storico() -> None:
    """Ritocchi del Diario del 17/12/2026: archivio della tabella del Diario (storico della scheda e Tabella B),
    ricostruito ogni mattina dalle 7 (subito se e' vuoto). Nessuna chiamata API: usa i dati gia' salvati."""
    if not settings.analyst_closing_enabled:
        return
    import threading

    from app.services.analyst.storico import nightly_loop

    threading.Thread(target=nightly_loop, name="analyst-storico", daemon=True).start()


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_unhandled_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Log degli errori SQLAlchemy non gestiti a livello di route (senza URL/credenziali)."""
    logger.error(
        "SQLAlchemy non gestito su %s: %s",
        request.url.path,
        exc.__class__.__name__,
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "detail": "Errore database interno.",
            "message": "Errore database interno.",
            "failed_step": "database_operation",
        },
    )


@app.exception_handler(Exception)
async def global_unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all: risposta JSON (con header CORS dal middleware) invece di crash senza body."""
    logger.exception("Eccezione non gestita su %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "detail": "Errore interno del server.",
            "message": "Errore interno del server.",
            "failed_step": "unexpected_error",
            "details": f"{exc.__class__.__name__}: {exc!s}"[:800],
        },
    )
