/** Client di lettura Cecchino V5 (docs/v5/LIVE_REGOLE.md) e confronto dei motori (`/api/cecchino/engines/compare`). */

import { requestJson } from './api'

/** giocabile (fase 2, 05/12/2026): linea che vince spesso, a prescindere dal margine sulla quota */
export type V5Status = 'consigliata' | 'osservazione' | 'giocabile'

export type EngineMeta = {
  engine: string
  label: string
  family: string
  v5_status?: V5Status
}

export type RoiStats = {
  plays: number
  won: number
  win_pct: number | null
  break_even_pct: number | null
  avg_quota: number | null
  profit: number
  roi_pct: number | null
  roi_low_pct: number | null
  roi_high_pct: number | null
}

export type EngineTotal = EngineMeta &
  RoiStats & {
    avg_clv_pct: number | null
    calibration: {
      plays_with_probability: number
      predicted_win_pct: number
      actual_win_pct: number
      gap_pct: number
      brier: number
    } | null
  }

export type EngineDayCell = { plays: number; won: number; profit: number; roi_pct: number | null }

export type EnginesCompare = {
  date_from: string
  date_to: string
  days: number
  engines: EngineMeta[]
  totals: EngineTotal[]
  daily: { day: string; engines: Record<string, EngineDayCell> }[]
  cumulative: Record<string, { day: string; profit: number }[]>
  errors: Record<string, string>
  v5_version: string
  computed_at: string
}

export type V5Combo = {
  scenario: string
  scenario_label: string
  label: string
  legs: { key: string; label: string }[]
  probability: number
  probability_independent: number
  fair_quota: number
  min_quota: number
  leg_quotes?: number[] | null
}

export type V5Play = {
  id: number
  specialist: string
  status: V5Status
  fixture_id: number
  league_code: string
  competition: string
  kickoff_at: string | null
  home_team: string
  away_team: string
  market_key: string
  label: string
  expected: number | null
  probability: number
  prob_prudent: number
  quota: number
  bookmaker: string
  taken_at: string | null
  closing_quota: number | null
  clv: number | null
  /** 18/11/2026: chiusura dell'esito opposto (stesso book, stessa linea) e CLV senza margine */
  closing_opposite?: number | null
  clv_novig?: number | null
  result: string | null
  profit_units: number | null
  score: string | null
  combo?: V5Combo | null
  /** giocabili: probabilita' del modello, bollino valore, lato e linea */
  detail?: V5PlayableDetail | null
}

export type V5PlayableDetail = {
  kind: 'giocabile'
  p_model: number
  valore: boolean
  side: 'total' | 'home' | 'away'
  line: number
  direction: 'over' | 'under'
}

export type V5Day = {
  day: string
  version: string
  specialists: { key: string; label: string; status: V5Status; plays: V5Play[]; summary: RoiStats }[]
}

export function fetchEnginesCompare(days: number): Promise<EnginesCompare> {
  return requestJson<EnginesCompare>(`/api/cecchino/engines/compare?days=${days}`)
}

export function fetchV5Day(day?: string): Promise<V5Day> {
  return requestJson<V5Day>(`/api/cecchino/v5/plays${day ? `?date=${day}` : ''}`)
}

// --- Scheda V5 nel dettaglio partita di Cecchino Today -------------------------------

export type V5Candidate = {
  market_key: string
  label: string
  probability: number
  prob_prudent: number
  quota: number
  bookmaker: string | null
  score: number
}

export type V5StatLine = {
  side: 'total' | 'home' | 'away'
  line: number
  p_over: number
  p_under: number
  quota_over: number | null
  book_over: string | null
  quota_under: number | null
  book_under: string | null
}

export type V5ValoreMarket = {
  market_key: string
  label: string
  p_model: number
  p_calibrated: number | null
  p_prudent: number | null
  quota: number | null
  bookmaker: string | null
  in_band: boolean
}

export type V5SpecialistView = {
  key: string
  label: string
  status: V5Status
  expected: { home: number; away: number; total: number } | null
  reason: string | null
  lines?: V5StatLine[]
  markets?: V5ValoreMarket[]
  playable: V5Candidate[]
}

export type V5FixturePlay = {
  specialist: string
  status: V5Status
  label: string
  quota: number
  bookmaker: string | null
  probability: number
  prob_prudent: number
  expected: number | null
  taken_at: string | null
  closing_quota: number | null
  clv: number | null
  /** 18/11/2026: chiusura dell'esito opposto (stesso book, stessa linea) e CLV senza margine */
  closing_opposite?: number | null
  clv_novig?: number | null
  result: string | null
  profit_units: number | null
  combo?: V5Combo | null
  detail?: V5PlayableDetail | null
}

// --- Fase 2: statistiche dinamiche e linee giocabili ---

export type V5LineSide = { p_model: number; p_cal: number; quota: number | null; bookmaker: string | null }

export type V5DynamicPick = {
  market_key: string
  label: string
  line: number
  direction: 'over' | 'under'
  p_model: number
  p_cal: number
  quota: number
  bookmaker: string | null
  valore: boolean
}

export type V5DynamicMarket = {
  side: 'total' | 'home' | 'away'
  expected: number
  lines: { line: number; over: V5LineSide; under: V5LineSide }[]
  pick: V5DynamicPick | null
}

export type V5TeamStrength = { attack: number; defence: number; matches: number }

export type V5DynamicStat = {
  stat: string
  label: string
  breakdown: {
    stat: string
    league: { home: number; away: number; matches: number }
    home_team: V5TeamStrength
    away_team: V5TeamStrength
    referee_factor: number | null
    expected: { home: number; away: number; total: number }
  } | null
  markets: V5DynamicMarket[]
  /** esame 2025/26: giocabili scelte con le quote del mattino, % vinte */
  exam_hit?: { plays: number; win_pct: number } | null
}

export type V5Dynamic = {
  threshold: number
  min_quota: number
  dynamic: boolean
  reason: string | null
  stats: V5DynamicStat[]
}

// --- Verdetto della scheda partita (05/12/2026) ---

export type V5VerdictLeg = {
  stat: string
  side: 'total' | 'home' | 'away'
  direction: 'over' | 'under'
  line: number
  market_key: string
  label: string
  probability: number
  quota: number
  bookmaker: string | null
  valore: boolean
}

export type V5VerdictCombo = {
  label: string
  legs: V5VerdictLeg[]
  probability: number
  probability_independent: number
  quota: number
  fair_quota: number
  min_quota: number
  valore: boolean
}

export type V5ProbableLine = {
  stat: string
  side: 'total' | 'home' | 'away'
  direction: 'over' | 'under'
  line: number
  market_key: string
  label: string
  probability: number
  expected: number
  min_quota: number
}

/** Giocatore titolare, almeno 1 tiro o tiro in porta (motore M1; prima del 05/12 sera C2): solo con la formazione ufficiale. */
export type V5LadderStep = {
  stat: 'shots' | 'sot'
  k: number
  probability: number
  min_quota: number
  bet365?: number | null
}

export type V5PlayerLine = {
  name: string
  team: string | null
  label: string
  stat?: 'shots' | 'sot' | 'fouls' | 'saves'
  /** blocco della scheda: tiri 1+ e tiri in porta 1+ (M1), scala tiri (M1b), falli (F1), parate (P1) */
  group?: 'shots' | 'sot' | 'ladder' | 'fouls' | 'saves'
  /** linea sigillata, es. "almeno 3 parate" */
  what?: string | null
  probability: number
  min_quota: number
  /** quota Bet365 sigillata, quando c'era */
  bet365?: number | null
  /** scala tiri M1b: i gradini con probabilita' >= 35% */
  ladder?: V5LadderStep[] | null
  /** formazione usata per la linea e, a ufficiale uscita, se il giocatore e' titolare */
  lineup_source?: 'ufficiale' | 'probabile'
  starter_official?: boolean | null
  result: string | null
}

export type V5Verdict = {
  advised: V5VerdictLeg[]
  probable?: V5ProbableLine[]
  players?: V5PlayerLine[]
  reason: string | null
  combo: V5VerdictCombo | null
}

/** Scheda per mercato (07/12/2026): una giocata per mercato o nessun consiglio con il motivo. */
export type V5SchedaState = 'affidabile' | 'in_prova' | 'non_affidabile' | 'esclusa'

export type V5FoundQuote = { quota: number; by: string | null; at: string | null }

/** Linea più sicura (11/12/2026): per un «più di» la linea sotto, per un «meno di» quella sopra. */
export type V5SaferLine = { market_key: string; label: string | null; line: number; direction: string; probability: number; min_quota: number }

/** Segnalazione «non c'è su Bet365»: chi l'ha fatta e quando (null = nessuna). */
export type V5MissingReport = { by: string | null; at: string | null }

/** Giudizio dell'analista AI sulla giocata (in prova, docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md) */
export type V5AnalystVerdict = {
  verdict: 'confermo' | 'dubbio' | 'scarto'
  reason: string
  note: string | null
  at: string | null
}

export type V5SchedaPick = {
  /** id della giocata sigillata (null finché il consiglio non è sigillato) */
  play_id: number | null
  market_key: string
  label: string
  team: string | null
  probability: number
  /** quota del book; null = da cercare sul proprio bookmaker (vale la quota minima) */
  quota: number | null
  bookmaker: string | null
  min_quota: number | null
  lineup_source: string | null
  /** bollino dati scarsi: storico corto, arbitro non noto, formazione probabile */
  quality: string[]
  found: V5FoundQuote | null
  result: string | null
  analyst?: V5AnalystVerdict | null
  bet365_report?: V5MissingReport | null
  /** dove si trova su Bet365, per i mercati verificati presenti in un punto del sito diverso da quello atteso */
  bet365_where?: string | null
  /** linea più sicura della stessa giocata, per la spia «quota molto alta» (null per i giocatori) */
  safer?: V5SaferLine | null
}

/** Prova del mercato (docs/v5/esami/SCHEDA_PROVA_PREREGISTRAZIONE.md) */
export type V5SchedaTrack = {
  state: V5SchedaState
  reason: string | null
  n: number
  won: number
  hit: number | null
  p_avg: number | null
  hit_low: number | null
  hit_high: number | null
  roi: number | null
  roi_low: number | null
  roi_high: number | null
  real_share: number | null
  quota_avg: number | null
  needed: number
  early: number
  flagged: { n: number; won: number }
  clean: { n: number; won: number }
  quality_filter: boolean
}

export type V5SchedaRow = {
  market: string
  label: string
  kind: 'team' | 'player'
  state: V5SchedaState
  track: V5SchedaTrack
  pick: V5SchedaPick | null
  reason: string | null
  sealed: boolean
}

/** Colpi scelti e gambe da combo, in prova (docs/v5/esami/COLPI_SCELTI_PREREGISTRAZIONE.md) */
export type V5Colpo = {
  play_id: number
  kind: 'colpo' | 'gamba'
  label: string
  market_key: string
  /** stima del modello, senza taratura a fasce */
  probability: number
  /** cosa dicono le medie di stagione sulla stessa linea */
  p_season: number | null
  thesis: number | null
  expected: number | null
  expected_season: number | null
  min_quota: number | null
  reasons: string[]
  result: string | null
  found: V5FoundQuote | null
  analyst: V5AnalystVerdict | null
  bet365_report?: V5MissingReport | null
  bet365_where?: string | null
  /** linea più sicura della stessa giocata, per la spia «quota molto alta» (null per i giocatori) */
  safer?: V5SaferLine | null
}

export type V5ColpiTrialSide = {
  state: 'in_prova' | 'reggono' | 'non_reggono'
  n: number
  needed: number
  won: number
  hit: number | null
  p_model: number | null
  p_season: number | null
}

export type V5Colpi = {
  colpi: V5Colpo[]
  gambe: V5Colpo[]
  trial: { colpi: V5ColpiTrialSide; gambe: V5ColpiTrialSide }
}

export type V5Scheda = {
  rows: V5SchedaRow[]
  rules: { min_p: number; min_quota: number; edge: number; gate_n: number; early_n: number; gate_tol: number; gate_from: string }
}

/** «Non c'è su Bet365»: segnala (o annulla) che il mercato della giocata non si può giocare. Non cambia la giocata. */
export function reportV5MissingMarket(playId: number, cancel = false): Promise<{ play_id: number; report: V5MissingReport | null }> {
  return requestJson(`/api/cecchino/v5/scheda/mercato-assente`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ play_id: playId, cancel }),
  })
}

export function saveV5FoundQuote(playId: number, quota: number): Promise<{ play_id: number; found: V5FoundQuote | null }> {
  return requestJson(`/api/cecchino/v5/scheda/quota`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ play_id: playId, quota }),
  })
}

/** Formazione su cui lavorano i motori giocatori (dal 06/12/2026): ufficiale, altrimenti probabile SportAPI. */
export type V5LineupSide = {
  team: string
  formation: string | null
  starters: { name: string | null; pos: string | null }[]
  missing: { name: string | null; type: string | null; reason: string | number | null }[]
  linked: number | null
  /** a ufficiale uscita: titolari indovinati dalla probabile, su 11 */
  guessed: number | null
}

export type V5Lineup = {
  source: 'ufficiale' | 'probabile'
  confirmed: boolean | null
  probable_taken_at: string | null
  probable_checked_at: string | null
  home: V5LineupSide
  away: V5LineupSide
}

export type V5FixtureView = {
  status: 'ok' | 'fuori_perimetro' | 'not_found'
  message?: string
  version?: string
  fixture?: {
    v4_fixture_id: number
    competition: string
    home_team: string
    away_team: string
    kickoff_at: string | null
    referee: string | null
    lambda_home: number | null
    lambda_away: number | null
  }
  odds_taken_at?: string | null
  rules?: { prudence: number; min_edge: number; stat_quota: [number, number]; valore_quota: [number, number] }
  specialists?: V5SpecialistView[]
  specialist_labels?: Record<string, string>
  combos?: V5Combo[]
  verdict?: V5Verdict
  scheda?: V5Scheda | null
  colpi?: V5Colpi | null
  lineup?: V5Lineup | null
  dynamic?: V5Dynamic
  plays?: V5FixturePlay[]
  /** lettura della partita (19/12/2026): fatti del Cecchino e lettura dell'analista AI */
  lettura?: V5Lettura | null
}

/** Peso di un fatto: «pesa» sposta le giocate (tratto misurato che si ripete), «racconto» no. */
export type V5LetturaWeight = 'pesa' | 'racconto'

export type V5LetturaFact = {
  topic: 'arbitro' | 'squadra' | 'giocatore' | 'precedenti' | string
  weight: V5LetturaWeight
  text: string
}

export type V5LetturaPick = {
  play_id: number | null
  market_key: string
  label: string
  probability: number
  model?: string | null
  perche: string | null
}

export type V5Lettura = {
  facts: {
    points: V5LetturaFact[]
    lineup_source?: string | null
    reliability?: Record<string, { value: number; sample: string; weight: V5LetturaWeight }>
  } | null
  analyst: {
    punti: { testo: string; peso: V5LetturaWeight }[]
    giocherei: V5LetturaPick[]
    niente: string | null
    summary?: string | null
    at?: string | null
  } | null
}

export function fetchV5TodayFixture(todayFixtureId: number): Promise<V5FixtureView> {
  return requestJson<V5FixtureView>(`/api/cecchino/v5/today-fixture/${todayFixtureId}`)
}

/** La stessa scheda, aperta dalla pagina «Cecchino V5» con l'id della partita dei 16 campionati. */
export function fetchV5Fixture(v4FixtureId: number): Promise<V5FixtureView> {
  return requestJson<V5FixtureView>(`/api/cecchino/v5/fixture/${v4FixtureId}`)
}

// --- Pagina «Cecchino V5»: le partite dei 16 campionati con le giocate mostrate (08/12/2026) ----------------
export type V5BoardKind = 'singola' | 'multipla' | 'scheda'
/** statistica del mercato, per l'icona */
export type V5BoardStat = 'sot' | 'shots' | 'corners' | 'cards' | 'fouls' | 'saves'
/** quanto il modello ci crede (non quanto ha avuto ragione): prudente dal 70%, media dal 62%, sotto rischiosa */
export type V5BoardLevel = 'prudente' | 'media' | 'rischiosa'

export type V5BoardPlay = {
  play_id: number
  kind: V5BoardKind
  market: string
  label: string
  market_key: string
  stat: V5BoardStat | null
  scope: 'team' | 'player'
  probability: number | null
  level: V5BoardLevel | null
  /** probabilità secondo le medie di stagione (solo singole e multiple) */
  p_season: number | null
  /** quota del book al sigillo, quando c'era */
  quota: number | null
  bookmaker: string | null
  min_quota: number | null
  found: V5FoundQuote | null
  analyst: V5AnalystVerdict | null
  result: string | null
  bet365_report?: V5MissingReport | null
  bet365_where?: string | null
  /** linea più sicura della stessa giocata, per la spia «quota molto alta» (null per i giocatori) */
  safer?: V5SaferLine | null
  /** quota trovata, poi del book, poi la minima: quella con cui si ordina */
  best_quota: number | null
}

export type V5BoardFixture = {
  fixture_id: number
  league_code: string
  competition: string
  home_team: string
  away_team: string
  home_logo: string | null
  away_logo: string | null
  league_logo: string | null
  kickoff_at: string | null
  status: string
  score: [number, number] | null
  plays: V5BoardPlay[]
  top: V5BoardPlay | null
  counts: Record<V5BoardKind, number>
  max_quota: number | null
  max_probability: number | null
}

export type V5Board = {
  day: string
  leagues_total: number
  summary: { fixtures: number; with_play: number } & Record<V5BoardKind, { fixtures: number; plays: number }>
  leagues: { code: string; name: string; fixtures: number }[]
  levels: { prudente: number; media: number }
  days: { day: string; fixtures: number }[]
  fixtures: V5BoardFixture[]
}

export function fetchV5Board(day?: string): Promise<V5Board> {
  return requestJson<V5Board>(`/api/cecchino/v5/giornata${day ? `?date=${day}` : ''}`)
}
