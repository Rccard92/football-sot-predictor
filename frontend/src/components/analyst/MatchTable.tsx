import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AdminHttpError } from '../../lib/api'
import {
  getMatchStandings,
  getMatchTable,
  saveMatchNote,
  type MatchStandings,
  type MatchTableResponse,
  type MatchTableRow,
  type Reliability,
  type Remaining,
  type StandingsKind,
  type TableQuote,
  type TableBlock,
  type TableGame,
  type TableOutcome,
} from '../../lib/analystJournalApi'
import { getCecchinoTodayDetail, type CecchinoTodayDetailResponse } from '../../lib/cecchinoTodayApi'
import { CecchinoTodayKpiPanel } from '../cecchino/CecchinoTodayKpiPanel'
import { todayCard, todayCardPadding } from '../cecchino/cecchinoTodayStyles'
import { JournalDialog } from './AddToJournalButton'
import { ClassPill, ContextSection, DataCheckBox, EntryReminder, FiveBoxes, FormBlock, HeaderAlerts, HeaderTypeLine, PhaseLine, SaveButton, SignsTable, StickySave } from './DiarioScheda'
import { C, OUTCOME_FILL, matchTypeTitle } from './diarioFormat'
import { FormVerdictBadge } from './FormVerdictBadge'
import { AddToComboButton } from '../progression/CreaDoppia'
import { LateSaveButton } from './LateSave'
import { LiveBadgeText, LiveSaveButton } from './LiveSave'

/** Tabella analisi (bozza di Giovanni, 05/11/2026; grafica rifatta il 05/11): lista compatta delle partite con
 *  la forma a quadratini, e scheda della partita scelta con il dettaglio, il pannello KPI, il diario e le note.
 *  Il giro del mattino scansiona anche domani, quindi qui si preparano oggi le partite di domani.
 *  06/11 (richieste di Giovanni): risultato dentro il quadratino, cornice anche sui pareggi, gol PT e FT in ogni
 *  blocco, media dei gialli, classifica completa (totale, casa, trasferta), indicatore di equilibrio tolto.
 *  07/11: solo partite calcolate da Cecchino; quote colorate con le regole di acquisto (verde si compra, rosso fuori
 *  fascia, barrata da evitare); tipo di partita Equilibrio / Squilibrio / Scala dalle quote 1-X-2 (solo qui).
 *  09/11 (documento "Modifiche" di Giovanni, regola: aggiungere, non togliere): numero +/- sotto ogni risultato
 *  (differenza punti alla data della gara), cornice da +3, nome e data dell'avversaria, forza media, gol e segni,
 *  casa/fuori una sotto l'altra (PT poi finale) e forma totale con lo stesso schema, note in fondo; solo gare della
 *  stagione in corso; "forma da gol" in arancione su Under 2,5 e Under 1,5 PT; partita non editabile con meno di 3 gare. */

const btn = 'rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60'
const selectClass = 'rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm'
const LABEL = 'text-[12px] text-slate-500'
const SQUARE: Record<TableOutcome, string> = {
  V: 'bg-emerald-100 text-emerald-800',
  N: 'bg-slate-100 text-slate-500',
  P: 'bg-rose-100 text-rose-800',
}
const OUTCOME_WORD: Record<TableOutcome, string> = { V: 'vinta', N: 'pareggiata', P: 'persa' }
const MAIN_QUOTES = ['HOME', 'DRAW', 'AWAY']
function quoteTitle(q: TableQuote | undefined): string | undefined {
  if (!q) return undefined
  const cecchino = q.quota_cecchino ? `Quota Cecchino ${quoteText(q.quota_cecchino)}` : ''
  const why = q.warnings?.length ? q.warnings.join(' · ') : q.status === 'ok' ? 'Dentro le regole di acquisto' : ''
  return [why, cecchino].filter(Boolean).join(' — ') || undefined
}

const LIST_LEGEND =
  "Pallino = affidabilità dei dati · icona = meteo al via · etichetta = tipo partita dalle quote Bet365, numero = indice di equilibrio Cecchino (0-100) · " +
  "✓ segni giocabili, ✕ bloccati (i fuori fascia sono nella scheda) · forma: finale grande, primo tempo piccolo sotto, bordo scuro = avversaria più forte. " +
  "Solo le partite calcolate da Cecchino."

type Order = 'time' | 'league'
const WIDE_QUERY = '(min-width: 1280px)'

/** Schermo largo: scheda accanto alla lista; altrimenti la scheda si apre in un riquadro. */
function useIsWide(): boolean {
  const query = useMemo(
    () => (typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(WIDE_QUERY) : null),
    [],
  )
  const [wide, setWide] = useState(query ? query.matches : true)
  useEffect(() => {
    if (!query) return
    const onChange = (e: MediaQueryListEvent) => setWide(e.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [query])
  return wide
}

function romeDate(offsetDays = 0): string {
  const d = new Date(Date.now() + offsetDays * 86400000)
  return d.toLocaleDateString('sv-SE', { timeZone: 'Europe/Rome' })
}

function kickoffTime(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' })
}

function dayLabel(day: string): string {
  return new Date(`${day}T12:00:00Z`).toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'long' })
}

function errorText(e: unknown): string {
  return e instanceof AdminHttpError ? e.message : e instanceof Error ? e.message : 'Errore'
}

function quoteText(q: number | null | undefined): string {
  return q == null ? '—' : q.toFixed(2).replace('.', ',')
}

/** +5, 0, −3 (segno meno tipografico) */
function signed(v: number): string {
  return v > 0 ? `+${v}` : v < 0 ? `−${Math.abs(v)}` : '0'
}

/** punti a partita con due decimali e il segno: +0,45, −1,20, 0,00 (18/11/2026) */
function ppgText(v: number): string {
  const text = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return v > 0 ? `+${text}` : v < 0 ? `−${text}` : text
}

function shortDate(iso: string | null): string {
  return iso ? new Date(`${iso}T12:00:00Z`).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit' }) : ''
}

function gameTitle(g: TableGame, half: 'PT' | 'FT'): string {
  const outcome = half === 'PT' ? g.ht_outcome : g.ft_outcome
  const score = half === 'PT' ? g.ht : g.ft
  const rank = g.opponent_rank ? ` (oggi ${g.opponent_rank}ª)` : ''
  const diff = g.diff != null ? ` · ${ppgText(g.diff)} punti a partita alla data${g.diff_points != null ? ` (${signed(g.diff_points)} punti)` : ''}` : ''
  return `${shortDate(g.date)} ${g.home ? 'in casa con' : 'fuori con'} ${g.opponent ?? '?'}${rank}: ${score ?? '—'} ${half}${outcome ? `, ${OUTCOME_WORD[outcome]}` : ''}${diff}`
}

/** Gara rinviata o spostata rispetto alla fotografia del mattino (18/11/2026). */
function movedLabel(moved: NonNullable<MatchTableRow['moved']>): string {
  if (moved.status === 'CANC') return 'annullata'
  if (moved.status === 'ABD') return 'sospesa'
  if (moved.status === 'moved' && moved.kickoff) {
    return `spostata al ${new Date(moved.kickoff).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', timeZone: 'Europe/Rome' })}`
  }
  return 'rinviata'
}

/** Gare di campionato che mancano, compresa questa: esatte dal calendario o stimate (18/11/2026). */
function remainingText(team: string, r: Remaining | null | undefined, short = false): string | null {
  if (!r) return null
  if (r.phase === 'knockout') return null
  if (r.phase === 'end') return `${team}: stagione regolare finita`
  // 05/12/2026 (correttivi, prompt 2 e 10): senza calendario e con la giornata oltre la stima, niente numero
  // 06/12/2026 (punto 2): il calendario ha piu' gare del conteggio: nessun badge, «da verificare»
  if (r.check) return `${team}: giornate da verificare`
  if (r.games == null) return `${team}: giornate n.d.`
  if (r.break_until) return `${team}: pausa invernale fino al ${ddmmIso(r.break_until)}`
  // 05/12/2026 sera (prompt C): fuori dalle ultime 8 solo il numero («Giornate rimaste · Villarreal: 24»)
  if (r.exact) return short ? `${team}: ${r.games}` : `${team}: ${r.games === 1 ? 'manca 1 gara' : `mancano ${r.games} gare`}`
  // 03/12/2026 (prompt 1): stima con le giornate della stagione meno quelle giocate
  const detail = r.season_games && r.round ? ` (${r.season_games} giornate − ${r.round - 1} giocate)` : ''
  return `${team}: circa ${r.games} ${r.games === 1 ? 'gara' : 'gare'}${detail}`
}

/** «giornata X di Y» della squadra di casa (03/12/2026, prompt 1); «giornate n.d.» senza calendario (05/12/2026) */
function roundText(row: MatchTableRow): string | null {
  const r = row.remaining?.home
  // 05/12/2026 sera (prompt I): fase finale mai vuota
  if (r?.phase === 'knockout') return r.text ?? 'fase finale (playoff): andata/ritorno o gara secca'
  if (!r || r.phase || !r.round) return null
  if (!r.season_games) return `giornata ${r.round} · giornate n.d.`
  // prompt B: «giornata 16 di 33 · poi 5 nei gruppi»; 06/12/2026: «· da verificare» se il calendario lo contraddice
  const phase = r.phase_name ? ` della ${r.phase_name}` : ''
  return `giornata ${r.round} di ${r.season_games}${phase}${r.exact ? '' : ' (stima)'}${r.check ? ' · da verificare' : ''}${r.after ? ` · ${r.after}` : ''}`
}

/** «2026-12-13» -> «13/12» */
function ddmmIso(iso: string): string {
  const [, m, d] = iso.split('-')
  return d && m ? `${d}/${m}` : iso
}

/** posizione con la penalità: «17ª* −4 pt» (03/12/2026, prompt 4) */
function RankWithPenalty({ rank, penalty, size }: { rank: number | null; penalty?: number | null; size: 'sm' | 'md' }) {
  if (!rank) return null
  const cls = size === 'md' ? 'ml-1 text-[13px] font-normal text-slate-400' : 'ml-1 text-[12px] font-normal text-slate-400'
  return (
    <span className={cls} title={penalty ? `Penalità in classifica: ${penalty} punti (posizione con i punti ufficiali)` : undefined}>
      {rank}ª
      {penalty ? <span className="font-semibold text-red-700">* {penaltyText(penalty)} pt</span> : null}
    </span>
  )
}

/** +2,1%, −0,8% (CLV della giocata in testata, prompt 12) */
function signedPctValue(v: number): string {
  const t = Math.abs(v * 100).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${t}%`
}

/** −4, +2 con il segno meno tipografico */
function penaltyText(p: number): string {
  return p < 0 ? `−${Math.abs(p)}` : `+${p}`
}

/** ultime giornate in cui si parla di fine campionato (come motivation.LAST_ROUNDS) */
const LAST_ROUNDS = 8

const ESTIMATE_NOTE = 'Stima: il calendario ufficiale non copre tutta la stagione (o manca): giornate della stagione precedente meno quelle giocate'

function RemainingInfo({
  homeTeam,
  awayTeam,
  home,
  away,
  className,
}: {
  homeTeam: string
  awayTeam: string
  home: Remaining | null | undefined
  away: Remaining | null | undefined
  className: string
}) {
  if (home?.phase === 'knockout' || away?.phase === 'knockout') {
    const ko = home?.phase === 'knockout' ? home : away
    return (
      <p className={className}>
        {ko?.text ?? 'Fase finale (playoff): andata/ritorno o gara secca'} · gara a eliminazione: entrambe motivate
        {ko?.format ? ` · ${ko.format}` : ''}
      </p>
    )
  }
  const left = [home, away].map((x) => (x && !x.phase ? x.games : null)).filter((g): g is number => g != null)
  const last = left.length > 0 && Math.min(...left) <= LAST_ROUNDS
  const texts = [remainingText(homeTeam, home, !last), remainingText(awayTeam, away, !last)].filter(Boolean)
  if (!texts.length) return null
  const estimated = [home, away].some((x) => x && !x.exact && !x.phase && x.games != null)
  // 05/12/2026 sera (prompt C): «Fine campionato» solo nelle ultime 8 giornate, prima «Giornate rimaste»;
  // nei campionati a gruppi «Fine prima fase» (prompt B)
  const firstPhase = [home, away].some((x) => x?.first_phase)
  // 06/12/2026 (punto 2): fase con un nome (Malta «fase di apertura»)
  const phaseName = home?.phase_name ?? away?.phase_name
  const title = phaseName
    ? last
      ? `Fine ${phaseName}`
      : `Giornate rimaste nella ${phaseName}`
    : last
      ? firstPhase
        ? 'Fine prima fase'
        : 'Fine campionato'
      : firstPhase
        ? 'Giornate rimaste nella prima fase'
        : 'Giornate rimaste'
  const after = home?.after ?? away?.after
  return (
    <p className={className} title={estimated ? ESTIMATE_NOTE : 'Dal calendario ufficiale del campionato'}>
      {title} · {texts.join(' · ')}
      {estimated ? ' (stima)' : ''}
      {after ? ` · ${after}` : ''}
    </p>
  )
}

function RemainingLine({ row }: { row: MatchTableRow }) {
  return (
    <RemainingInfo
      homeTeam={row.home_team}
      awayTeam={row.away_team}
      home={row.remaining?.home}
      away={row.remaining?.away}
      className="mt-1 text-[12px] text-slate-500"
    />
  )
}

/** Una riga di forma nell'elenco (03/12/2026, prompt 9): 5 caselle con il finale grande e il PT piccolo sotto,
 *  colore dall'esito finale, bordo scuro se l'avversaria era più forte alla data; poi punti, gol del finale e del PT
 *  e la forza delle avversarie (DURO/MEDIO/FACILE dalla forza di oggi: verde da +0,3, rosso da −0,3).
 *  05/12/2026: etichetta, caselle e numeri su tre colonne fisse; i numeri vanno a capo dentro la loro colonna,
 *  mai sotto le caselle, cosi' le quattro righe restano allineate anche sul telefono.
 *  06/12/2026 (correzioni, punto 9): al posto di DURO/MEDIO/FACILE il verdetto della forma con il dettaglio a comparsa. */
function ListFormRow({ label, short, block, team }: { label: string; short: string; block: TableBlock; team: string }) {
  return (
    <span data-forma-riga className="relative grid grid-cols-[34px_auto_minmax(0,1fr)] items-center gap-x-1.5 @lg:grid-cols-[46px_auto_minmax(0,1fr)] @lg:gap-x-2">
      <span className="text-[10px] font-semibold uppercase leading-3 tracking-wide text-slate-400" title={label}>
        <span className="@lg:hidden">{short}</span>
        <span className="hidden @lg:inline">{label}</span>
      </span>
      {!block.enough ? (
        <span className="col-span-2 text-[12px] text-slate-400" title={`Solo ${block.games} gare`}>
          meno di 3 gare
        </span>
      ) : (
        <>
          <span className="inline-flex gap-0.5">
            {/* 06/12/2026 (correzioni, punto 8): cella divisa, sopra il finale col colore del suo esito, sotto il PT col
                colore del suo esito (dal punto di vista della squadra). Stessa misura; il bordo scuro dell'avversaria più
                forte resta, sopra le due metà */}
            {block.results.map((g, i) => (
              <span
                key={i}
                title={`${gameTitle(g, 'FT')} · ${g.ht ?? '—'} PT${g.ht_outcome ? `, ${OUTCOME_WORD[g.ht_outcome]}` : ''}`}
                className="relative inline-flex w-[28px] flex-col items-stretch overflow-hidden rounded-[4px] leading-none text-white @lg:w-[30px]"
                data-testid="forma-cella"
              >
                <span
                  className="pt-px text-center text-[11px] font-semibold tabular-nums"
                  style={{ background: g.ft_outcome ? OUTCOME_FILL[g.ft_outcome] : 'var(--color-slate-200)' }}
                  data-half="ft"
                  data-outcome={g.ft_outcome ?? ''}
                >
                  {g.ft ?? '·'}
                </span>
                <span
                  className="pb-px text-center text-[9px] tabular-nums"
                  style={{ background: g.ht_outcome ? OUTCOME_FILL[g.ht_outcome] : 'var(--color-slate-200)' }}
                  data-half="ht"
                  data-outcome={g.ht_outcome ?? ''}
                >
                  {g.ht ?? '·'}
                </span>
                {g.level === 'strong' ? (
                  <span className="pointer-events-none absolute inset-0 rounded-[4px]" style={{ boxShadow: 'inset 0 0 0 2px var(--color-slate-800)' }} aria-hidden />
                ) : null}
              </span>
            ))}
          </span>
          <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[12px] tabular-nums text-slate-600 @lg:gap-x-2">
            <span className="whitespace-nowrap">
              <b className="text-slate-900">{block.points}</b>/{block.max_points}
            </span>
            <span className="whitespace-nowrap" title="gol fatti-subiti del finale">
              {block.scored}-{block.conceded}
            </span>
            <span className="whitespace-nowrap text-slate-400" title="gol fatti-subiti del primo tempo">
              PT {block.ht_scored}-{block.ht_conceded}
            </span>
            {block.verdict ? (
              <FormVerdictBadge verdict={block.verdict} results={block.results} team={team} where={label} strength={block.strength} />
            ) : null}
          </span>
        </>
      )}
    </span>
  )
}

/** Forma della gara nell'elenco: casa (IN CASA e TOTALE) e ospite (FUORI e TOTALE), due gruppi separati da una riga sottile. */
function ListForm({ row }: { row: MatchTableRow }) {
  return (
    // correttivi del 04/12/2026 (prompt 8): il nome delle squadre e' gia' nella colonna PARTITA, qui non si ripete
    <span className="flex flex-col gap-1" data-testid="forma-elenco">
      <ListFormRow label="in casa" short="casa" block={row.blocks.forma_casa} team={row.home_team} />
      <ListFormRow label="totale" short="tot" block={row.blocks.forma_totale_casa} team={row.home_team} />
      <span className="my-0.5 border-t border-dashed border-slate-200" aria-hidden />
      <ListFormRow label="fuori" short="fuori" block={row.blocks.forma_fuori} team={row.away_team} />
      <ListFormRow label="totale" short="tot" block={row.blocks.forma_totale_fuori} team={row.away_team} />
    </span>
  )
}

/** Una partita dell'elenco (05/12/2026): una scheda a strati invece di cinque colonne strette.
 *  In alto ora, squadre con la posizione e a destra quote 1·X·2 e segni; sotto il campionato con tipo partita
 *  e avvisi; poi la forma su tutta la larghezza. Si adatta alla larghezza dell'elenco (contenitore), non dello
 *  schermo: con la scheda aperta accanto e sul telefono resta leggibile allo stesso modo. */
function ListRow({ row, selected, onSelect, showLeague, canSave }: { row: MatchTableRow; selected: boolean; onSelect: () => void; showLeague: boolean; canSave: boolean }) {
  const main = MAIN_QUOTES.map((k) => row.quotes.find((q) => q.key === k))
  const counts = row.evaluation?.counts
  return (
    <div className={`border-b border-slate-100 transition ${selected ? 'border-l-4 border-l-brand bg-brand-tint/60' : 'hover:bg-slate-50'} ${row.started ? 'opacity-70' : ''}`}>
    <button
      type="button"
      onClick={onSelect}
      className="grid w-full grid-cols-[44px_minmax(0,1fr)_auto] gap-x-3 gap-y-2 px-3 py-3 text-left text-[13px]"
      aria-pressed={selected}
    >
      <span className="text-[15px] font-semibold leading-5 tabular-nums text-slate-900">{kickoffTime(row.kickoff)}</span>
      {/* correttivi del 04/12/2026 (prompt 8): casa e ospite su righe proprie con la posizione accanto */}
      <span className="flex min-w-0 items-start gap-1.5 font-semibold leading-5 text-slate-900">
        <span className="pt-1.5">
          <ReliabilityDot r={row.reliability} />
        </span>
        <span className="min-w-0 break-words">
          <span className="block" data-testid="partita-casa">
            {row.home_team}
            <RankWithPenalty rank={row.home_rank} penalty={row.penalties?.home} size="sm" />
          </span>
          <span className="block" data-testid="partita-ospite">
            {row.away_team}
            <RankWithPenalty rank={row.away_rank} penalty={row.penalties?.away} size="sm" />
          </span>
        </span>
      </span>
      <span className="flex flex-col items-end gap-1 text-right">
        <span className="whitespace-nowrap tabular-nums text-slate-700" title={main.map(quoteTitle).filter(Boolean).join(' · ') || undefined}>
          <span className="mr-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">1X2</span>
          {main.map((q) => quoteText(q?.quota)).join(' · ')}
        </span>
        <span className="whitespace-nowrap text-[13px] font-semibold tabular-nums" title="Segni giocabili ✓ · bloccati ✕ (i fuori fascia si vedono nella scheda)">
          {counts ? (
            <>
              <span style={{ color: C.win.text }}>{counts.playable + counts.check} ✓</span>{' '}
              <span style={{ color: C.loss.text }}>{counts.blocked} ✕</span>
            </>
          ) : (
            <span className="text-slate-400">segni n.d.</span>
          )}
        </span>
      </span>
      {/* correttivi del 04/12/2026 (prompt 8): campionato per intero; «indice 49»; niente punto isolato prima del meteo */}
      <span className="col-span-3 min-w-0 @lg:col-span-2 @lg:col-start-2">
        {showLeague ? (
          <span className="block text-[12px] leading-4 text-slate-500" data-testid="partita-campionato">
            {[row.country, row.league].filter(Boolean).join(' · ')}
          </span>
        ) : null}
        <span className="mt-1 flex flex-wrap items-center gap-1.5">
          {row.match_type ? (
            <ClassPill cls={row.match_type} title={matchTypeTitle(row.match_type, 'Tipo partita dalle quote Bet365 e indice di equilibrio Cecchino (0-100)')}>
              {row.match_type}
            </ClassPill>
          ) : (
            <ClassPill cls="Transizione" title={row.match_type_reason ?? 'nessuna regola del tipo partita la copre'}>
              Non classificata
            </ClassPill>
          )}
          {row.balance?.index != null ? <span className="text-[12px] tabular-nums text-slate-500">indice {Math.round(row.balance.index)}</span> : null}
          {row.weather?.kickoff ? (
            <span className="text-[12px]" title={`Meteo al via: ${row.weather.kickoff.text}`}>
              {row.weather.kickoff.icon}
            </span>
          ) : null}
          {row.my_note.trim() ? <span className="text-[12px] text-indigo-700" title="Hai scritto una nota">● nota</span> : null}
          {row.started ? <span className="text-[12px] text-slate-400">iniziata</span> : null}
          {row.data_check?.level === 'red' ? (
            <span className="rounded bg-rose-100 px-1.5 text-[12px] font-medium text-rose-800" title={row.data_check.problems.join(' · ')}>
              dati da verificare
            </span>
          ) : null}
          {row.moved ? <span className="rounded bg-slate-100 px-1.5 text-[12px] text-slate-600">{movedLabel(row.moved)}</span> : null}
        </span>
        <PhaseLine row={row} round={roundText(row)} />
      </span>
      <span className="col-span-3 min-w-0 @lg:col-span-2 @lg:col-start-2">
        <ListForm row={row} />
      </span>
    </button>
      {row.started ? null : (
        <div className="-mt-1 flex justify-end px-3 pb-2.5">
          <AddToComboButton
            todayFixtureId={row.today_fixture_id}
            canSave={canSave && row.editable !== false}
            className="rounded-lg border border-line bg-surface px-2.5 py-1 text-[13px] font-semibold text-brand hover:bg-brand-tint disabled:opacity-60"
          />
        </div>
      )}
    </div>
  )
}

/** Legenda della scheda (capitolato del 24/11/2026: si chiude nel contesto, il testo resta). */
function FormNotes() {
  return (
    <ul className="list-disc space-y-0.5 pl-4 text-[13px] text-slate-700">
      <li>
        <b>Q</b> = la quota usata dalle regole: la seconda lettura Bet365 (75&apos; prima del via) se c&apos;è, altrimenti quella del mattino. Stati, colori, R1,
        scarto e conteggi si calcolano su Q; le giocate già salvate non cambiano.
      </li>
      <li>
        <b>Tre stati</b>: giocabile (quota nella fascia, nessuna regola di blocco); fuori fascia (quota fuori dalla fascia); bloccato (R1, R2 PT, anomalia
        oltre +30%, segno da evitare o squilibrio, sempre con tutti i motivi). Fuori fascia e bloccati si comprano solo come eccezione, con il motivo.
      </li>
      <li>
        <b>R1</b> = Q sotto la quota Cecchino × 0,90. <b>R2</b> = su Over PT 0,5 almeno 3 volte 0-0 al PT nelle ultime 5 in casa (blocca); su 1 e 1X casa
        sotto 4 punti su 15 in casa (per ora solo avviso: sullo storico i segni tolti rendevano meglio).
      </li>
      <li>
        <b>Forma</b>: colore pieno = esito (verde vinta, grigio pari, rosso persa); nell&apos;elenco a sinistra ogni casella è divisa, sopra il finale e
        sotto il primo tempo, ognuno col colore del suo esito; nella scheda cornice tratteggiata = il risultato cambia dal PT al finale; ▲ ● ▼ =
        avversaria più forte, alla pari o più debole di almeno 0,3 punti a partita alla data (il numero è al passaggio del mouse).
      </li>
      <li>
        <b>Affidabilità</b>: pallino verde (tutto a posto), giallo (solo da leggere), rosso (gara esclusa). Solo i campionati ammessi.
      </li>
      <li>
        <b>Solo stagione in corso.</b> Meno di 3 gare in casa e 3 fuori = gara non editabile.
      </li>
      <li>
        <b>Avviso Under</b>: sopra 2,7 gol a gara (casa della squadra di casa e fuori dell&apos;ospite). <b>Avviso PT</b>: sopra 1,5 gol del primo tempo a
        gara.
      </li>
      <li>
        <b>Avvisi di calendario e motivazione</b> (gialli, nella testata): solo informazione, non cambiano nessuno stato.
      </li>
      <li>Dato non noto = «n.d.», mai 0. Accanto a ogni dato che cambia nel tempo c&apos;è l&apos;ora della lettura.</li>
    </ul>
  )
}

const RELIABILITY_STYLE: Record<Reliability['level'], { label: string; box: string; dot: string; note: string }> = {
  green: {
    label: 'Verde · gara analizzabile',
    box: 'border-emerald-200 bg-emerald-50 text-emerald-900',
    dot: 'bg-emerald-500',
    note: 'Squadre verificate, classifica completa, quote recenti, ammonizioni presenti.',
  },
  yellow: { label: 'Giallo · solo da leggere', box: 'border-amber-200 bg-amber-50 text-amber-900', dot: 'bg-amber-400', note: '' },
  red: { label: 'Rosso · gara esclusa', box: 'border-rose-200 bg-rose-50 text-rose-900', dot: 'bg-rose-500', note: '' },
}

function ReliabilityDot({ r }: { r?: Reliability }) {
  if (!r) return null
  const s = RELIABILITY_STYLE[r.level]
  return <span className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${s.dot}`} title={[s.label, ...r.red, ...r.yellow].join(' · ')} aria-label={s.label} />
}

/** Note dell'analista: si salvano da sole poco dopo aver smesso di scrivere e quando si cambia partita. */
function NoteEditor({ row, canWrite, onSaved }: { row: MatchTableRow; canWrite: boolean; onSaved: (id: number, note: string) => void }) {
  const [text, setText] = useState(row.my_note)
  const [state, setState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const last = useRef(row.my_note)
  const pending = useRef(row.my_note)

  const save = useCallback(
    (value: string) => {
      if (value === last.current) return
      setState('saving')
      saveMatchNote(row.today_fixture_id, value).then(
        () => {
          last.current = value
          onSaved(row.today_fixture_id, value)
          setState('saved')
        },
        () => setState('error'),
      )
    },
    [row.today_fixture_id, onSaved],
  )

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current)
      if (pending.current !== last.current) {
        const id = row.today_fixture_id
        const value = pending.current
        void saveMatchNote(id, value).then(() => onSaved(id, value), () => undefined)
      }
    },
    [row.today_fixture_id, onSaved],
  )

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <p className={LABEL}>Note analista</p>
        <p className="text-[12px] text-slate-400">
          {state === 'saving' ? 'Salvo…' : state === 'saved' ? 'Salvata' : state === 'error' ? <span className="text-rose-600">Non salvata, riprova</span> : ''}
        </p>
      </div>
      <textarea
        className="mt-1 h-32 w-full resize-y rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none disabled:bg-slate-50"
        placeholder={canWrite ? 'Cosa ti dice questa partita?' : 'Serve un account per scrivere'}
        value={text}
        disabled={!canWrite}
        onChange={(e) => {
          const value = e.target.value
          setText(value)
          pending.current = value
          setState('idle')
          if (timer.current) clearTimeout(timer.current)
          timer.current = setTimeout(() => save(value), 800)
        }}
        onBlur={() => {
          if (timer.current) clearTimeout(timer.current)
          save(text)
        }}
      />
      {row.other_notes.map((n, i) => (
        <p key={i} className="mt-1.5 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[13px] text-slate-600">
          <span className="font-medium">{n.user_name ?? 'Analista'}:</span> {n.note}
        </p>
      ))}
    </div>
  )
}

/** Pannello KPI della partita, lo stesso di Cecchino Today, in un riquadro laterale. */
function KpiDrawer({ row, onClose }: { row: MatchTableRow; onClose: () => void }) {
  const [detail, setDetail] = useState<CecchinoTodayDetailResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    getCecchinoTodayDetail(row.today_fixture_id).then(
      (d) => {
        if (alive) setDetail(d)
      },
      (e: unknown) => {
        if (alive) setError(errorText(e))
      },
    )
    return () => {
      alive = false
    }
  }, [row.today_fixture_id])
  const panel = detail ? (detail.kpi_panel_v2 ?? detail.kpi_panel) : null
  return (
    <div className="fixed inset-0 z-[70] flex justify-end bg-slate-900/40" role="dialog" aria-modal="true" onClick={onClose}>
      <aside className="h-full w-full max-w-3xl space-y-4 overflow-y-auto bg-white p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[13px] text-slate-500">
              {kickoffTime(row.kickoff)} · {row.country} · {row.league}
            </p>
            <h2 className="text-base font-semibold text-slate-900">
              {row.home_team} – {row.away_team}
            </h2>
          </div>
          <button type="button" className={btn} onClick={onClose}>
            Chiudi
          </button>
        </div>
        {error ? <p className="text-sm text-rose-700">{error}</p> : null}
        {!detail && !error ? <p className="text-sm text-slate-500">Carico il pannello KPI…</p> : null}
        {detail && detail.status !== 'ok' ? <p className="text-sm text-slate-600">{detail.message ?? 'Pannello KPI non disponibile per questa partita.'}</p> : null}
        {detail && detail.status === 'ok' && panel ? (
          <CecchinoTodayKpiPanel
            panel={panel}
            bookmakerStatus={panel.bookmaker_status}
            todayFixtureId={detail.today_fixture_id ?? detail.id}
            providerFixtureId={detail.provider_fixture_id}
          />
        ) : null}
        {detail && detail.status === 'ok' && !panel ? <p className="text-sm text-slate-600">Pannello KPI non disponibile per questa partita.</p> : null}
      </aside>
    </div>
  )
}

const STANDINGS_TABS: [StandingsKind, string][] = [
  ['total', 'Totale'],
  ['home', 'Casa'],
  ['away', 'Trasferta'],
]

/** Classifica completa del campionato, ricostruita dai risultati: totale, solo casa, solo trasferta.
 *  08/11/2026: un clic su una delle due squadre della partita accende le avversarie delle sue ultime 5 gare
 *  (in casa, fuori o in totale, come la scheda aperta) con il colore del risultato, e sotto compare il box
 *  con quelle partite. La posizione dell'avversaria nel box e' quella della classifica totale. */
const SCOPE_WORDS: Record<StandingsKind, string> = { total: 'partite', home: 'partite in casa', away: 'partite fuori casa' }
const ROW_TINT: Record<TableOutcome, string> = { V: 'bg-emerald-50', N: 'bg-slate-100', P: 'bg-rose-50' }

function StandingsDrawer({ row, onClose }: { row: MatchTableRow; onClose: () => void }) {
  const [data, setData] = useState<MatchStandings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [kind, setKind] = useState<StandingsKind>('total')
  const [selected, setSelected] = useState<number | null>(null)
  useEffect(() => {
    let alive = true
    getMatchStandings(row.today_fixture_id).then(
      (d) => {
        if (alive) setData(d)
      },
      (e: unknown) => {
        if (alive) setError(errorText(e))
      },
    )
    return () => {
      alive = false
    }
  }, [row.today_fixture_id])
  const rows = data?.tables[kind] ?? []
  const playing = data ? [data.home_team_id, data.away_team_id] : []
  const games = useMemo(() => (data && selected !== null ? (data.recent?.[String(selected)]?.[kind] ?? []) : []), [data, selected, kind])
  const byOpponent = useMemo(() => {
    const out = new Map<number, TableGame[]>()
    for (const g of games) if (g.opponent_id != null) out.set(g.opponent_id, [...(out.get(g.opponent_id) ?? []), g])
    return out
  }, [games])
  const teamName = (id: number | null) => (id === null ? '' : (data?.tables.total.find((r) => r.team_id === id)?.team ?? (id === data?.home_team_id ? row.home_team : row.away_team)))

  const rowClass = (id: number) => {
    if (selected !== null) {
      if (id === selected) return 'bg-indigo-100 font-semibold text-slate-900'
      const met = byOpponent.get(id)
      if (met) return `${ROW_TINT[met[met.length - 1].ft_outcome ?? 'N']} font-medium text-slate-900`
      return 'text-slate-400'
    }
    return playing.includes(id) ? 'bg-indigo-50 font-semibold text-slate-900' : 'text-slate-700'
  }

  return (
    <div className="fixed inset-0 z-[70] flex justify-end bg-slate-900/40" role="dialog" aria-modal="true" onClick={onClose}>
      <aside className="h-full w-full max-w-2xl space-y-4 overflow-y-auto bg-white p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[13px] text-slate-500">
              Classifica · {row.country} · {row.league}
            </p>
            <h2 className="text-base font-semibold text-slate-900">
              {row.home_team} – {row.away_team}
            </h2>
          </div>
          <button type="button" className={btn} onClick={onClose}>
            Chiudi
          </button>
        </div>
        <div className="inline-flex overflow-hidden rounded-lg border border-slate-200" role="group" aria-label="Classifica">
          {STANDINGS_TABS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setKind(k)}
              className={`px-3 py-1.5 text-sm font-medium ${kind === k ? 'bg-slate-900 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'}`}
            >
              {label}
            </button>
          ))}
        </div>
        {error ? <p className="text-sm text-rose-700">{error}</p> : null}
        {!data && !error ? <p className="text-sm text-slate-500">Carico la classifica…</p> : null}
        {data ? (
          <>
            {data.penalties?.length ? (
              <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-[13px] text-red-700">
                <b>⚠ Penalizzazione:</b>{' '}
                {data.penalties
                  .map((p) => {
                    const t = data.tables.total.find((r) => r.team_id === p.team_id)
                    return `${p.team ?? 'Squadra'} ${penaltyText(p.penalty)} punti${t ? ` (punti sul campo ${t.points_field ?? t.points}, in classifica ${t.points})` : ''}`
                  })
                  .join(' · ')}
                . Zone e motivazioni usano i punti di classifica; forma e forza avversarie i punti sul campo.
              </div>
            ) : null}
            {data.official_points === 'nd' ? <p className="text-[12px] text-slate-500">Punti ufficiali n.d.: classifica del fornitore non disponibile per questo campionato.</p> : null}
            <p className="text-[13px] text-slate-500">
              {selected === null
                ? `Clicca su ${row.home_team} o ${row.away_team} per vedere contro chi hanno giocato le ultime 5 ${SCOPE_WORDS[kind]}.`
                : `${teamName(selected)}: avversarie delle ultime 5 ${SCOPE_WORDS[kind]}, colorate con il risultato (verde vinta, grigio pari, rosso persa). Clicca di nuovo per togliere.`}
            </p>
            <table className="w-full text-[13px] tabular-nums">
              <thead>
                <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-400">
                  <th className="py-1.5 pl-1 pr-2 text-left font-semibold">#</th>
                  <th className="py-1.5 pr-2 text-left font-semibold">Squadra</th>
                  {['G', 'V', 'N', 'P', 'GF', 'GS', 'DR', ...(kind === 'total' ? ['Pt campo', 'Penalità'] : []), 'Pt'].map((h) => (
                    <th key={h} className="px-1 py-1.5 text-right font-semibold">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const met = selected !== null ? byOpponent.get(r.team_id) : undefined
                  const clickable = playing.includes(r.team_id)
                  return (
                    <tr key={r.team_id} className={`border-b border-slate-100 ${rowClass(r.team_id)}`}>
                      <td className="py-1.5 pl-1 pr-2">{r.rank}</td>
                      <td className="py-1.5 pr-2">
                        {clickable ? (
                          <button
                            type="button"
                            onClick={() => setSelected((s) => (s === r.team_id ? null : r.team_id))}
                            aria-pressed={selected === r.team_id}
                            className="font-semibold text-indigo-800 underline decoration-dotted underline-offset-2 hover:text-indigo-950"
                          >
                            {r.team ?? '—'}
                          </button>
                        ) : (
                          r.team ?? '—'
                        )}
                        {met?.map((g, i) => (
                          <span
                            key={i}
                            title={gameTitle(g, 'FT')}
                            className={`ml-1.5 inline-flex h-5 min-w-[2rem] items-center justify-center rounded px-0.5 text-[11px] font-semibold ${g.ft_outcome ? SQUARE[g.ft_outcome] : 'bg-slate-50 text-slate-300'}`}
                          >
                            {g.ft ?? '·'}
                          </span>
                        ))}
                      </td>
                      <td className="px-1 py-1.5 text-right">{r.played}</td>
                      <td className="px-1 py-1.5 text-right">{r.won}</td>
                      <td className="px-1 py-1.5 text-right">{r.drawn}</td>
                      <td className="px-1 py-1.5 text-right">{r.lost}</td>
                      <td className="px-1 py-1.5 text-right">{r.gf}</td>
                      <td className="px-1 py-1.5 text-right">{r.ga}</td>
                      <td className="px-1 py-1.5 text-right">{r.gd > 0 ? `+${r.gd}` : r.gd}</td>
                      {kind === 'total' ? (
                        <>
                          <td className="px-1 py-1.5 text-right text-slate-500">{r.points_field ?? r.points}</td>
                          <td className="px-1 py-1.5 text-right font-semibold text-red-700">{r.penalty ? penaltyText(r.penalty) : ''}</td>
                        </>
                      ) : null}
                      <td className="px-1 py-1.5 text-right font-semibold text-slate-900">
                        {r.points}
                        {kind === 'total' && r.penalty ? <span className="text-red-700">*</span> : null}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="text-[12px] text-slate-500">
              {data.as_of
                ? `Classifica prima della gara (${new Date(data.as_of).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' })}), ricostruita`
                : 'Ricostruita'}{' '}
              dai {data.games} risultati del campionato nel nostro archivio.
              {!data.complete ? ' Mancano alcuni risultati: le posizioni possono non essere esatte.' : ''}
            </p>
            {data.remaining ? (
              <RemainingInfo
                homeTeam={row.home_team}
                awayTeam={row.away_team}
                home={data.remaining[String(data.home_team_id)]}
                away={data.remaining[String(data.away_team_id)]}
                className="text-[12px] text-slate-500"
              />
            ) : null}
            {selected !== null ? <RecentGamesBox team={teamName(selected)} kind={kind} games={games} /> : null}
          </>
        ) : null}
      </aside>
    </div>
  )
}

/** Le ultime 5 partite della squadra scelta, dalla piu' vecchia all'ultima, con PT e finale. */
function RecentGamesBox({ team, kind, games }: { team: string | null; kind: StandingsKind; games: TableGame[] }) {
  return (
    <div className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-3">
      <p className="text-sm font-semibold text-slate-800">
        {team} · ultime {games.length || 5} {SCOPE_WORDS[kind]}
      </p>
      {games.length === 0 ? (
        <p className="mt-1 text-[13px] text-slate-500">Nessuna partita finora.</p>
      ) : (
        <div className="mt-2 space-y-1.5">
          {games.map((g, i) => (
            <div key={i} className="grid grid-cols-[52px_minmax(0,1fr)_auto] items-center gap-2 text-[13px]">
              <span className="tabular-nums text-slate-500">
                {g.date ? new Date(`${g.date}T12:00:00Z`).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit' }) : '—'}
              </span>
              <span className="min-w-0 truncate text-slate-800">
                <span className="text-slate-500">{g.home ? 'in casa con' : 'fuori con'}</span> <b>{g.opponent ?? '?'}</b>
                {g.opponent_rank ? <span className="ml-1 text-[12px] text-slate-500">{g.opponent_rank}ª</span> : null}
              </span>
              <span className="flex items-center gap-1.5">
                <span className="text-[11px] font-semibold text-slate-400">PT</span>
                <span className={`inline-flex h-6 min-w-[2.25rem] items-center justify-center rounded px-1 text-[12px] font-semibold tabular-nums ${g.ht_outcome ? SQUARE[g.ht_outcome] : 'bg-slate-50 text-slate-300'}`}>
                  {g.ht ?? '·'}
                </span>
                <span className="text-[11px] font-semibold text-slate-400">FT</span>
                <span className={`inline-flex h-6 min-w-[2.25rem] items-center justify-center rounded px-1 text-[12px] font-semibold tabular-nums ${g.ft_outcome ? SQUARE[g.ft_outcome] : 'bg-slate-50 text-slate-300'}`}>
                  {g.ft ?? '·'}
                </span>
              </span>
            </div>
          ))}
        </div>
      )}
      <p className="mt-2 text-[12px] text-slate-500">Posizione dell&apos;avversaria nella classifica totale.</p>
    </div>
  )
}

/** Indice in cima alla scheda (03/12/2026, prompt 6): un clic porta alla sezione. */
function SectionIndex({ fixtureId }: { fixtureId: number }) {
  const items: [string, string][] = [
    ['segni', 'Segni'],
    ['forma', 'Forma'],
    ['medie', 'Medie'],
    ['contesto', 'Contesto'],
    ['note', 'Note'],
  ]
  return (
    <nav className="flex flex-wrap items-center gap-x-1.5 text-[13px]" aria-label="Indice della scheda">
      {items.map(([key, label], i) => (
        <span key={key} className="inline-flex items-center gap-1.5">
          {i ? <span className="text-slate-300">·</span> : null}
          <button
            type="button"
            className="font-medium text-brand hover:underline"
            onClick={() => document.getElementById(`sez-${key}-${fixtureId}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
          >
            {label}
          </button>
        </span>
      ))}
    </nav>
  )
}

/** Scheda della partita (capitolato di Giovanni del 24/11/2026), dall'alto: testata con «Salva giocata», tipo partita,
 *  equilibrio e avvisi; cinque riquadri; «Segni · decidi qui»; forma con la striscia delle medie; contesto chiuso; note. */
function MatchDetail({
  row,
  canWrite,
  onKpi,
  onStandings,
  onClose,
  onNoteSaved,
}: {
  row: MatchTableRow
  canWrite: boolean
  onKpi: () => void
  onStandings: () => void
  onClose?: () => void
  onNoteSaved: (id: number, note: string) => void
}) {
  const [picked, setPicked] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const sign = row.evaluation?.signs.find((s) => s.key === picked) ?? null
  const disabled = row.started
    ? 'La partita è iniziata'
    : row.editable === false
      ? `${row.not_editable_reason ?? 'Meno di 3 gare in stagione'}: non si aggiunge al diario`
      : !canWrite
        ? 'Serve un account per salvare'
        : null
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[13px] text-slate-500">
            {kickoffTime(row.kickoff)} · {row.country} · {row.league}
            {roundText(row) ? ` · ${roundText(row)}` : ''}
          </p>
          <h2 className="text-lg font-semibold text-slate-900">
            {row.home_team}
            <RankWithPenalty rank={row.home_rank} penalty={row.penalties?.home} size="md" />
            <span className="mx-1.5 text-slate-300">–</span>
            {row.away_team}
            <RankWithPenalty rank={row.away_rank} penalty={row.penalties?.away} size="md" />
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={btn} onClick={onStandings}>
            Classifica
          </button>
          <button type="button" className={btn} onClick={onKpi}>
            Pannello KPI
          </button>
          {/* 06/12/2026 (correzioni, punto 10): a gara iniziata, fino all'80', la giocata live */}
          {row.started && canWrite && row.editable !== false ? (
            <>
              <LiveSaveButton row={row} />
              {/* 06/12/2026: solo amministratori, giocata presa davvero ma salvata a gara iniziata */}
              <LateSaveButton row={row} />
            </>
          ) : (
            <SaveButton sign={sign} disabledReason={disabled} onClick={() => setSaving(true)} />
          )}
          {/* 02/01/2027: la gamba di una doppia, da una giocata già salvata o da salvare adesso */}
          {row.started ? null : <AddToComboButton todayFixtureId={row.today_fixture_id} marketKey={picked} canSave={!disabled} />}
          {onClose ? (
            <button type="button" className={btn} onClick={onClose}>
              Chiudi
            </button>
          ) : null}
        </div>
      </div>
      <div className="-mt-2">
        <HeaderTypeLine row={row} />
        {row.penalties ? (
          <p className="mt-1 rounded-md px-2 py-1 text-[12px]" style={{ color: 'var(--color-amber-800)', background: 'var(--color-amber-50)' }}>
            Penalità:{' '}
            {[
              row.penalties.home ? `${row.home_team} ${penaltyText(row.penalties.home)} punti` : null,
              row.penalties.away ? `${row.away_team} ${penaltyText(row.penalties.away)} punti` : null,
            ]
              .filter(Boolean)
              .join(' · ')}
            . Zone e motivazioni con i punti ufficiali; forma e forza avversarie con i punti del campo.
          </p>
        ) : null}
        <HeaderAlerts row={row} />
        {disabled && !row.started ? <p className="mt-1 text-[12px] text-amber-700">{disabled}</p> : null}
        {!row.standings_complete ? (
          <p className="mt-1 text-[12px] text-amber-700" title="Nel campionato mancano alcuni risultati: posizioni e livelli possono non essere esatti">
            classifica parziale
          </p>
        ) : null}
        <RemainingLine row={row} />
        {(row.my_entries ?? []).map((e) => (
          <p key={e.id} className="mt-1 text-[13px] text-slate-700">
            Tua giocata: <b>{e.market_label.replace(/(\d)\.(\d)/g, '$1,$2')}</b> a <b>{quoteText(e.quota)}</b>
            {e.live ? (
              <>
                {' '}
                <LiveBadgeText text={e.live} />
              </>
            ) : null}
            {' · '}
            {e.live ? (
              'CLV n.d. live'
            ) : e.clv != null ? (
              <span className={e.clv > 0 ? 'font-semibold text-emerald-700' : e.clv < 0 ? 'font-semibold text-rose-700' : ''}>CLV {signedPctValue(e.clv)}</span>
            ) : e.closing_status === 'nd' ? (
              'CLV n.d.'
            ) : (
              'CLV dopo la chiusura'
            )}
          </p>
        ))}
      </div>

      {/* ritocchi del 17/12/2026 (ritocco 3): in alto, solo un avviso */}
      <DataCheckBox check={row.data_verify} />
      <SectionIndex fixtureId={row.today_fixture_id} />
      <EntryReminder row={row} />
      <FiveBoxes row={row} />
      <div id={`sez-segni-${row.today_fixture_id}`} className="scroll-mt-2">
        <SignsTable evaluation={row.evaluation} selectedKey={picked} onPick={(k) => setPicked((p) => (p === k ? null : k))} />
      </div>
      <div id={`sez-forma-${row.today_fixture_id}`} className="scroll-mt-2">
        <FormBlock row={row} averagesId={`sez-medie-${row.today_fixture_id}`} />
      </div>
      <div id={`sez-contesto-${row.today_fixture_id}`} className="scroll-mt-2">
        <ContextSection row={row} legend={<FormNotes />} />
      </div>
      <div id={`sez-note-${row.today_fixture_id}`} className="scroll-mt-2">
        <NoteEditor key={row.today_fixture_id} row={row} canWrite={canWrite} onSaved={onNoteSaved} />
      </div>

      {/* 07/12/2026: scelto un segno, la barra per salvare sale dal fondo e segue lo scorrimento */}
      {sign && !disabled && !saving ? <StickySave sign={sign} onSave={() => setSaving(true)} onClear={() => setPicked(null)} combo={
        <AddToComboButton
          todayFixtureId={row.today_fixture_id}
          marketKey={picked}
          canSave
          className="w-full rounded-xl border border-brand/50 px-4 py-2 text-[14px] font-semibold text-brand hover:bg-brand-tint disabled:opacity-60"
        />
      } /> : null}

      {saving && sign ? <JournalDialog todayFixtureId={row.today_fixture_id} source="tabella" marketKey={sign.key} onClose={() => setSaving(false)} /> : null}
    </div>
  )
}

export function MatchTable() {
  const today = romeDate(0)
  const tomorrow = romeDate(1)
  const [day, setDay] = useState(today)
  const [upcoming, setUpcoming] = useState(true)
  const [country, setCountry] = useState('')
  const [league, setLeague] = useState('')
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [order, setOrder] = useState<Order>('time')
  const [playable, setPlayable] = useState(false)
  const [matchType, setMatchType] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<MatchTableResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [kpiRow, setKpiRow] = useState<MatchTableRow | null>(null)
  const [standingsRow, setStandingsRow] = useState<MatchTableRow | null>(null)
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const wide = useIsWide()
  // 03/12/2026 (Giovanni, prompt 5-6): filtri fermi in alto, scheda con la sua barra sotto i filtri
  const filtersRef = useRef<HTMLDivElement | null>(null)
  const [filtersH, setFiltersH] = useState(0)
  useEffect(() => {
    const el = filtersRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(() => setFiltersH(el.offsetHeight))
    ro.observe(el)
    setFiltersH(el.offsetHeight)
    return () => ro.disconnect()
  }, [])

  const load = useCallback(
    () =>
      getMatchTable({
        day,
        upcoming,
        country: country || undefined,
        league: league || undefined,
        q: search || undefined,
        page,
        playable,
        match_type: matchType || undefined,
      }).then(
        (r) => {
          setData(r)
          setError(null)
          setLoading(false)
        },
        (e: unknown) => {
          setError(errorText(e))
          setLoading(false)
        },
      ),
    [day, upcoming, country, league, search, page, playable, matchType],
  )
  useEffect(() => {
    void load()
  }, [load])

  // la ricerca parte poco dopo aver smesso di scrivere
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(query.trim())
      setPage(1)
    }, 400)
    return () => clearTimeout(t)
  }, [query])

  const rows = useMemo(() => data?.rows ?? [], [data])
  const selected = rows.find((r) => r.today_fixture_id === selectedId) ?? rows[0] ?? null
  const groups = useMemo(() => {
    if (order === 'time') return [{ key: '', label: '', rows }]
    const map = new Map<string, MatchTableRow[]>()
    for (const r of rows) {
      const key = `${r.country ?? ''} · ${r.league ?? ''}`
      map.set(key, [...(map.get(key) ?? []), r])
    }
    return [...map.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([key, rs]) => ({ key, label: key, rows: rs }))
  }, [rows, order])

  const onNoteSaved = useCallback((id: number, note: string) => {
    setData((d) => (d ? { ...d, rows: d.rows.map((r) => (r.today_fixture_id === id ? { ...r, my_note: note } : r)) } : d))
  }, [])

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  // 05/12/2026: sul telefono i filtri stanno dietro un bottone, cosi' la lista si vede subito
  const [filtersOpen, setFiltersOpen] = useState(false)
  const activeFilters = [country, league, playable, matchType, order !== "time", !upcoming].filter(Boolean).length
  const resetTo = (next: () => void) => {
    next()
    setPage(1)
    setSelectedId(null)
  }

  return (
    <div className="space-y-4">
      <div ref={filtersRef} className={`${todayCard} z-30 px-3 py-2.5 md:sticky md:top-0`}>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex overflow-hidden rounded-lg border border-slate-200" role="group" aria-label="Giorno">
            {[
              [today, 'Oggi'],
              [tomorrow, 'Domani'],
            ].map(([d, label]) => (
              <button
                key={d}
                type="button"
                onClick={() => resetTo(() => setDay(d))}
                className={`px-3 py-2 text-sm font-medium ${day === d ? 'bg-slate-900 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'}`}
              >
                {label}
              </button>
            ))}
          </div>
          <input
            type="date"
            className={selectClass}
            value={day}
            onChange={(e) => resetTo(() => setDay(e.target.value || today))}
            aria-label="Giorno"
          />
          <input className={`${selectClass} min-w-[160px] flex-1`} placeholder="Cerca squadra" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Cerca squadra" />
          <button
            type="button"
            onClick={() => setFiltersOpen((v) => !v)}
            aria-expanded={filtersOpen}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 md:hidden"
          >
            Filtri{activeFilters ? ` (${activeFilters})` : ""} {filtersOpen ? "▴" : "▾"}
          </button>
          <div className={`${filtersOpen ? "flex" : "hidden"} w-full flex-wrap items-center gap-2 md:contents`} data-testid="filtri-altri">
          <select className={selectClass} value={country} onChange={(e) => resetTo(() => { setCountry(e.target.value); setLeague('') })} aria-label="Nazione">
            <option value="">Tutte le nazioni</option>
            {(data?.countries ?? []).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select className={selectClass} value={league} onChange={(e) => resetTo(() => setLeague(e.target.value))} aria-label="Campionato">
            <option value="">Tutti i campionati</option>
            {(data?.leagues ?? []).map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </select>
          <select className={selectClass} value={order} onChange={(e) => setOrder(e.target.value as Order)} aria-label="Ordine">
            <option value="time">Per orario</option>
            <option value="league">Per campionato</option>
          </select>
          <button
            type='button'
            aria-pressed={playable}
            onClick={() => resetTo(() => setPlayable((v) => !v))}
            className={`rounded-lg border px-3 py-2 text-sm font-medium ${playable ? 'border-brand bg-brand-tint text-brand' : 'border-slate-300 bg-white text-slate-700'}`}
          >
            Solo con segni giocabili
          </button>
          <select className={selectClass} value={matchType} onChange={(e) => resetTo(() => setMatchType(e.target.value))} aria-label='Tipo partita'>
            <option value=''>Tutti i tipi partita</option>
            {(data?.match_types ?? []).map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
          <label className='flex items-center gap-2 text-sm text-slate-700'>
            <input type='checkbox' checked={upcoming} onChange={(e) => resetTo(() => setUpcoming(e.target.checked))} />
            Solo da giocare
          </label>
          </div>
          <span className='text-[13px]' style={{ color: C.cmd.text }}>
            quote delle {data?.odds_at ? kickoffTime(data.odds_at) : 'n.d.'}
          </span>
          {data?.my_day ? (
            <span
              className="text-[13px] font-medium"
              style={{ color: data.my_day.count >= data.my_day.threshold ? 'var(--color-amber-800)' : 'var(--color-slate-600)' }}
              title="Soglia consigliata di giocate al giorno: solo un consiglio, non blocca"
            >
              tue giocate: {data.my_day.count}/{data.my_day.threshold} {day === today ? 'oggi' : 'nel giorno'}
            </span>
          ) : null}
        </div>
      </div>
      {/* 05/12/2026: la legenda resta aperta sul computer; sul telefono si apre a richiesta */}
      <p className="-mt-2 px-1 text-[13px] text-slate-500">
        <span className="capitalize">{dayLabel(day)}</span>
        {data ? ` · ${data.total} partite${upcoming ? " da giocare" : ""} su ${data.total_day}` : ""}
        {pages > 1 ? ` · pagina ${page} di ${pages}` : ""}
        <span className="hidden md:inline">. {LIST_LEGEND}</span>
      </p>
      <details className="-mt-3 px-1 text-[13px] text-slate-500 md:hidden">
        <summary className="cursor-pointer select-none font-medium text-slate-600">Come leggere l&apos;elenco</summary>
        <p className="mt-1">{LIST_LEGEND}</p>
      </details>

      {error ? <p className="text-sm text-rose-700">{error}</p> : null}
      {loading && !data ? <p className="text-sm text-slate-500">Preparo la tabella…</p> : null}

      {data && rows.length === 0 ? (
        <div className={`${todayCard} ${todayCardPadding} text-sm text-slate-600`}>
          {data.total_day === 0 && day > today
            ? 'Le partite di domani arrivano con la scansione delle 6 di ogni mattina.'
            : `Nessuna partita con almeno 3 gare recenti ${upcoming ? 'ancora da giocare ' : ''}per questi filtri.`}
        </div>
      ) : null}

      {data && rows.length > 0 ? (
        <div className="grid gap-4 xl:grid-cols-[46%_minmax(0,1fr)]">
          <div className="space-y-3">
            <div className={`${todayCard} @container overflow-hidden`}>
              {/* 05/12/2026: niente intestazione a colonne, ogni partita e' una scheda a strati */}
              {groups.map((g) => (
                <div key={g.key || 'all'}>
                  {g.label ? (
                    <button
                      type="button"
                      onClick={() => setCollapsed((c) => ({ ...c, [g.key]: !c[g.key] }))}
                      className="flex w-full items-center justify-between border-b border-slate-100 bg-slate-50 px-3 py-1.5 text-left text-[12px] font-semibold text-slate-600"
                    >
                      <span>{g.label}</span>
                      <span className="text-slate-400">
                        {g.rows.length} {collapsed[g.key] ? '▸' : '▾'}
                      </span>
                    </button>
                  ) : null}
                  {collapsed[g.key]
                    ? null
                    : g.rows.map((r) => (
                        <ListRow
                          key={`${r.today_fixture_id}-${data.day}`}
                          row={r}
                          showLeague={order === 'time'}
                          canSave={data.can_write}
                          selected={selected?.today_fixture_id === r.today_fixture_id}
                          onSelect={() => {
                            setSelectedId(r.today_fixture_id)
                            setDrawerOpen(true)
                          }}
                        />
                      ))}
                </div>
              ))}
            </div>
            {pages > 1 ? (
              <div className="flex items-center gap-2">
                <button type="button" className={btn} disabled={page <= 1} onClick={() => { setPage((p) => Math.max(1, p - 1)); setSelectedId(null) }}>
                  ‹ Precedenti
                </button>
                <span className="text-[13px] text-slate-600">
                  {page} / {pages}
                </span>
                <button type="button" className={btn} disabled={page >= pages} onClick={() => { setPage((p) => Math.min(pages, p + 1)); setSelectedId(null) }}>
                  Successive ›
                </button>
              </div>
            ) : null}
          </div>

          {selected && wide ? (
            <aside
              className={`${todayCard} ${todayCardPadding} self-start overflow-y-auto overscroll-contain xl:sticky`}
              style={{ top: filtersH + 12, maxHeight: `calc(100vh - ${filtersH + 32}px)` }}
              data-testid="scheda-gara"
            >
              <MatchDetail
                key={selected.today_fixture_id}
                row={selected}
                canWrite={data.can_write}
                onKpi={() => setKpiRow(selected)}
                onStandings={() => setStandingsRow(selected)}
                onNoteSaved={onNoteSaved}
              />
            </aside>
          ) : null}
        </div>
      ) : null}

      {selected && drawerOpen && !wide && data ? (
        <div className="fixed inset-0 z-[65] flex justify-end bg-slate-900/40" role="dialog" aria-modal="true" onClick={() => setDrawerOpen(false)}>
          <aside className="h-full w-full max-w-xl overflow-y-auto bg-white p-3 shadow-xl sm:p-5" onClick={(e) => e.stopPropagation()}>
            <MatchDetail
              key={`m-${selected.today_fixture_id}`}
              row={selected}
              canWrite={data.can_write}
              onKpi={() => setKpiRow(selected)}
              onStandings={() => setStandingsRow(selected)}
              onClose={() => setDrawerOpen(false)}
              onNoteSaved={onNoteSaved}
            />
          </aside>
        </div>
      ) : null}

      {kpiRow ? <KpiDrawer row={kpiRow} onClose={() => setKpiRow(null)} /> : null}
      {standingsRow ? <StandingsDrawer row={standingsRow} onClose={() => setStandingsRow(null)} /> : null}
    </div>
  )
}
