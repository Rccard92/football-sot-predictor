import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import { AdviceBox } from '../components/analyst/AdviceBox'
import { ChecklistEditor } from '../components/analyst/ChecklistEditor'
import { MatchTable } from '../components/analyst/MatchTable'
import { LiveAnnulledText, LiveBadge, LiveReview } from '../components/analyst/LiveSave'
import {
  ComboBar,
  ConfirmAddSheet,
  ConfirmComboSheet,
  EntryComboCell,
  EntryProgressionCell,
  GiocateProgressionHeader,
  RemoveSheet,
  type ComboPick,
  type ProgressionTarget,
} from '../components/progression/GiocateProgression'
import { EntrySegniCell, LowQuotaTag, SegniRemoveSheet, type SegniTarget } from '../components/progression/SegniPanel'
import { ProgressioniHome } from './ProgressioniPage'
import { listProgressions, type ProgSummary } from '../lib/progressionApi'
import { todayCard, todayCardPadding, todaySectionSubtitle, todaySectionTitle } from '../components/cecchino/cecchinoTodayStyles'
import { AdminHttpError } from '../lib/api'
import {
  CHECKLIST_LABELS,
  OUTCOME_LABELS,
  createCycle,
  deleteEntry,
  formatEuro,
  getCycle,
  getBuyRules,
  getJournalMeta,
  getJournalReport,
  getDataHealth,
  type DataHealth,
  getOddsMoves,
  getEntry,
  photoBlobUrl,
  removeEntryPhoto,
  uploadEntryPhoto,
  type EntryChange,
  type EntryPhoto,
  type OddsMovesSummary,
  type RuleGroup,
  type RuleValue,
  journalExportUrl,
  listAnalysts,
  listCycles,
  listEntries,
  saveBuyRules,
  saveEntryReview,
  type ExceptionHeld,
  updateCycle,
  updateEntry,
  type BuyRules,
  type Checklist,
  type Cycle,
  type Filters,
  type JournalEntry,
  type JournalMeta,
  type BookCompareRow,
  type ComboReportRow,
  type PaperSegniRow,
  type SharedRow,
  type EntryNews,
  type NewsReportRow,
  type SegniOutOfRuleRow,
  NEWS_ANSWERS,
  type JournalReport,
  type MarketBandRow,
  type MarketBands,
  type ReportKind,
  type MarketInfo,
  type MarketRule,
  type MethodKey,
  type ReportRow,
} from '../lib/analystJournalApi'

type Tab = 'tabella' | 'giocate' | 'progressioni' | 'report' | 'regole'
type Period = 'week' | 'month' | '30d' | '90d' | 'all'

const PERIODS: { key: Period; label: string }[] = [
  { key: 'week', label: 'Questa settimana' },
  { key: 'month', label: 'Questo mese' },
  { key: '30d', label: 'Ultimi 30 giorni' },
  { key: '90d', label: 'Ultimi 90 giorni' },
  { key: 'all', label: 'Tutto' },
]

const btn = 'rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60'
const btnPrimary = 'rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60'
const inputClass = 'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none'

const OUTCOME_BADGE: Record<string, string> = {
  pending: 'bg-slate-100 text-slate-600',
  won: 'bg-emerald-50 text-emerald-800',
  lost: 'bg-rose-50 text-rose-800',
  void: 'bg-amber-50 text-amber-800',
}

function isoDate(d: Date): string {
  return d.toLocaleDateString('sv-SE', { timeZone: 'Europe/Rome' })
}

function periodFilters(p: Period): Filters {
  const today = new Date()
  if (p === 'all') return {}
  if (p === 'week') {
    const d = new Date(today)
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
    return { date_from: isoDate(d) }
  }
  if (p === 'month') return { date_from: `${isoDate(today).slice(0, 7)}-01` }
  const d = new Date(today)
  d.setDate(d.getDate() - (p === '30d' ? 30 : 90))
  return { date_from: isoDate(d) }
}

function errorText(e: unknown): string {
  return e instanceof AdminHttpError ? e.message : e instanceof Error ? e.message : 'Operazione non riuscita'
}

function pct(v: number | null | undefined): string {
  return v === null || v === undefined ? '—' : `${v.toLocaleString('it-IT', { maximumFractionDigits: 1 })}%`
}

function kickoffText(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('it-IT', { timeZone: 'Europe/Rome', weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function money(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v > 0 ? '+' : ''}${formatEuro(v)}`
}

/** Diario analisi (dal 30/10/2026): sostituisce il file "IL CECCHINO (Report)". */
export function DiarioAnalisiPage() {
  // 06/12/2026: ?scheda=giocate apre direttamente una scheda (pulsante «Aggiungi dalle Giocate» delle Progressioni)
  const [params] = useSearchParams()
  const [tab, setTab] = useState<Tab>(() => {
    const s = params.get('scheda')
    return s === 'giocate' || s === 'progressioni' || s === 'report' || s === 'regole' ? s : 'tabella'
  })
  const [period, setPeriod] = useState<Period>('month')
  const [meta, setMeta] = useState<JournalMeta | null>(null)
  const [analysts, setAnalysts] = useState<{ id: number; name: string }[]>([])
  const [userId, setUserId] = useState<number | null>(null)

  // ricaricata dopo un salvataggio: con l'accesso di emergenza l'account nasce alla prima scrittura
  const reloadMeta = useCallback(() => {
    getJournalMeta().then(setMeta, () => undefined)
  }, [])
  useEffect(() => {
    reloadMeta()
    listAnalysts().then((r) => setAnalysts(r.analysts), () => undefined)
  }, [reloadMeta])

  const filters = useMemo<Filters>(() => ({ ...periodFilters(period), user_id: userId }), [period, userId])

  return (
    <div className="space-y-5 pb-8">
      <header className="flex flex-wrap items-end justify-between gap-3 pt-2">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Diario analisi</h1>
          <p className="mt-1 text-sm text-slate-600">
            La tabella delle partite del giorno e le giocate scelte da Tabella, Cecchino Today, Bet Builder e Bet Builder V3:
            scheda pronostico, esiti automatici, progressioni di cassa e report.
          </p>
          <VersionNote meta={meta} />
        </div>
        <div className={`flex flex-wrap items-center gap-2 ${tab === 'tabella' ? 'hidden' : ''}`}>
          {meta?.is_admin && analysts.length ? (
            <select
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              value={userId ?? ''}
              onChange={(e) => setUserId(e.target.value ? Number(e.target.value) : null)}
              aria-label="Analista"
            >
              <option value="">Tutti gli analisti</option>
              {analysts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          ) : null}
          <select className="rounded-lg border border-slate-300 px-3 py-2 text-sm" value={period} onChange={(e) => setPeriod(e.target.value as Period)} aria-label="Periodo">
            {PERIODS.map((p) => (
              <option key={p.key} value={p.key}>
                {p.label}
              </option>
            ))}
          </select>
          <a className={btn} href={journalExportUrl(filters)}>
            Esporta Excel
          </a>
        </div>
      </header>

      <div className="flex w-fit max-w-full overflow-x-auto rounded-xl border border-slate-200 bg-slate-100/80 p-1" role="tablist">
        {(
          [
            ['tabella', 'Tabella'],
            ['giocate', 'Giocate'],
            ['progressioni', 'Progressioni'],
            ['report', 'Report'],
            ['regole', 'Regole'],
          ] as [Tab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`shrink-0 rounded-lg px-3 py-1.5 text-sm font-semibold sm:px-4 ${tab === key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'tabella' ? <MatchTable /> : null}
      {tab === 'giocate' && meta ? <EntriesTab meta={meta} filters={filters} /> : null}
      {/* 06/12/2026 (Prompt 0 punto 3, D3): la scheda apre la nuova pagina Progressioni; le vecchie (cycles) restano nei dati */}
      {tab === 'progressioni' ? <ProgressioniHome embedded onGoGiocate={() => setTab('giocate')} /> : null}
      {tab === 'report' ? <ReportTab filters={filters} /> : null}
      {tab === 'regole' ? <RulesTab /> : null}
    </div>
  )
}

// --- giocate --------------------------------------------------------------------------------------

/** Note dell'analista sotto la giocata, direttamente nell'elenco (06/11/2026): Tabella, analisi e note. */
function EntryNotesLine({ entry }: { entry: JournalEntry }) {
  const parts = (
    [
      ['Tabella', entry.table_note],
      ['Analisi', entry.analysis_note],
      ['Note', entry.notes],
    ] as [string, string | null | undefined][]
  ).filter(([, text]) => text && text.trim())
  const reviews = (entry.reviews ?? []).filter((r) => r.text.trim())
  if (!parts.length && !reviews.length) return null
  return (
    <span className="col-span-full block space-y-0.5 rounded-lg bg-slate-50 px-2.5 py-1.5 text-[13px] text-slate-700 lg:ml-[122px]">
      {parts.map(([label, text]) => (
        <span key={label} className="block whitespace-pre-line">
          <span className="font-medium text-slate-500">{label}:</span> {text}
        </span>
      ))}
      {reviews.map((r) => (
        <span key={r.user_id} className="block whitespace-pre-line">
          <span className="font-medium text-amber-700">
            Revisione · {r.user_name ?? 'Analista'}
            {r.updated_at ? `, ${reviewDate(r.updated_at)}` : ''}:
          </span>{' '}
          {r.text}
        </span>
      ))}
    </span>
  )
}

/** 1,30 · «Over 2.5» -> «Over 2,5» · +0,36 u (03/12/2026, prompt 12) */
function quota2(v: number | null | undefined): string {
  return v == null ? '—' : v.toFixed(2).replace('.', ',')
}

/** decimali con la virgola nei testi (06/12/2026, punto 7): «Under PT 1.5» -> «Under PT 1,5». La regola di prima
 *  aveva perso le barre (/(d).(d)/) e non cambiava nulla. Date e ore non hanno il punto tra due cifre. */
function commaLabel(label: string | null | undefined): string {
  return String(label ?? '').replace(/(\d)\.(\d)/g, '$1,$2')
}

function unitsText(u: number): string {
  const t = Math.abs(u).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${u > 0 ? '+' : u < 0 ? '−' : ''}${t} u`
}

function reviewDate(iso: string): string {
  return new Date(iso).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', timeZone: 'Europe/Rome' })
}

const HELD_LABELS: Record<ExceptionHeld, string> = { si: 'sì', no: 'no', in_parte: 'in parte' }

/** Revisione dopo la partita (07/11/2026): la scrivono l'analista e gli amministratori, anche a partita chiusa,
 *  per rianalizzare soprattutto le gare sbagliate. Ognuno ha la sua, con nome e data. */
function ReviewBox({ entry, meta, canWrite, onChanged }: { entry: JournalEntry; meta: JournalMeta; canWrite: boolean; onChanged: () => void }) {
  const mineReview = (entry.reviews ?? []).find((r) => r.mine)
  const others = (entry.reviews ?? []).filter((r) => !r.mine && (r.text.trim() || r.held))
  const [text, setText] = useState(mineReview?.text ?? '')
  const [tags, setTags] = useState<string[]>(mineReview?.tags ?? [])
  // correttivi del 04/12/2026 (prompt 11): sulle eccezioni "Il motivo ha retto?" (si / no / in parte) e una nota
  const [held, setHeld] = useState<ExceptionHeld | null>(mineReview?.held ?? null)
  const [heldNote, setHeldNote] = useState(mineReview?.held_note ?? '')
  const [busy, setBusy] = useState(false)
  const isException = Boolean(entry.is_exception)
  const autoCodes = (entry.error_codes ?? []).filter((c) => meta.error_codes?.[c])
  const changed =
    text !== (mineReview?.text ?? '') ||
    [...tags].sort().join() !== [...(mineReview?.tags ?? [])].sort().join() ||
    (isException && (held !== (mineReview?.held ?? null) || heldNote !== (mineReview?.held_note ?? '')))
  const save = async () => {
    setBusy(true)
    try {
      await saveEntryReview(entry.id, text, tags, isException ? { held, held_note: heldNote } : undefined)
      toast.success('Revisione salvata')
      onChanged()
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50/40 p-3">
      <p className="text-sm font-semibold text-slate-800">Revisione dopo la partita</p>
      {autoCodes.length ? (
        <p className="text-[13px] text-slate-600">
          Il tool ha visto: <span className="font-medium text-rose-700">{autoCodes.map((c) => meta.error_codes?.[c] ?? c).join(' · ')}</span>
        </p>
      ) : null}
      {others.map((r) => (
        <p key={r.user_id} className="whitespace-pre-line rounded-lg bg-white px-2.5 py-1.5 text-[13px] text-slate-700">
          <span className="font-medium text-slate-500">
            {r.user_name ?? 'Analista'}
            {r.updated_at ? `, ${reviewDate(r.updated_at)}` : ''}:
          </span>{' '}
          {r.text}
          {r.tags?.length ? <span className="block text-[12px] text-slate-500">Motivi: {r.tags.map((t) => meta.review_tags?.[t] ?? t).join(' · ')}</span> : null}
          {r.held ? (
            <span className="block text-[12px] text-slate-500">
              Il motivo ha retto? <b>{HELD_LABELS[r.held]}</b>
              {r.held_note ? ` · ${r.held_note}` : ''}
            </span>
          ) : null}
        </p>
      ))}
      {canWrite ? (
        <>
          {isException ? (
            <div className="space-y-1 rounded-lg bg-white px-2.5 py-2" data-testid="motivo-ha-retto">
              <p className="text-[13px] text-slate-700">
                <b>Il motivo ha retto?</b> <span className="text-slate-500">(eccezione: {entry.exception_reason ?? 'motivo n.d.'})</span>
              </p>
              <div className="flex flex-wrap gap-x-4 gap-y-1">
                {(Object.keys(HELD_LABELS) as ExceptionHeld[]).map((k) => (
                  <label key={k} className="flex items-center gap-1.5 text-[13px] text-slate-700">
                    <input type="radio" name={`retto-${entry.id}`} checked={held === k} onChange={() => setHeld(k)} />
                    {HELD_LABELS[k]}
                  </label>
                ))}
              </div>
              <input
                className={`${inputClass} bg-white`}
                placeholder="Nota: cosa ha retto e cosa no"
                value={heldNote}
                onChange={(e) => setHeldNote(e.target.value)}
              />
            </div>
          ) : null}
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {Object.entries(meta.review_tags ?? {}).map(([key, label]) => (
              <label key={key} className="flex items-center gap-1.5 text-[13px] text-slate-700">
                <input
                  type="checkbox"
                  checked={tags.includes(key)}
                  onChange={(e) => setTags((t) => (e.target.checked ? [...t, key] : t.filter((x) => x !== key)))}
                />
                {label}
              </label>
            ))}
          </div>
          <textarea
            className={`${inputClass} min-h-[72px] bg-white`}
            placeholder="Cosa è andato storto (o bene) e cosa rifare diversamente?"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <div className="flex justify-end">
            <button type="button" className={btn} onClick={() => void save()} disabled={busy || !changed}>
              {busy ? 'Salvo…' : 'Salva revisione'}
            </button>
          </div>
        </>
      ) : null}
    </div>
  )
}

function EntriesTab({ meta, filters }: { meta: JournalMeta; filters: Filters }) {
  const [entries, setEntries] = useState<JournalEntry[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [openId, setOpenId] = useState<number | null>(null)
  // 06/12/2026 (Prompt P): la progressione di chi guarda e il riquadro aperto (conferma o tolta)
  const [mine, setMine] = useState<ProgSummary | null>(null)
  const [sheet, setSheet] = useState<{ kind: 'add' | 'remove'; target: ProgressionTarget } | null>(null)
  // 17/12/2026: progressioni Segni X e X PT
  const [segniSheet, setSegniSheet] = useState<{ kind: 'remove'; target: SegniTarget } | null>(null)
  // 12/12/2026: le due gare scelte per la doppia
  const [picks, setPicks] = useState<ComboPick[]>([])
  const [comboOpen, setComboOpen] = useState(false)
  const togglePick = (e: JournalEntry) =>
    setPicks((prev) =>
      prev.some((p) => p.entryId === e.id)
        ? prev.filter((p) => p.entryId !== e.id)
        : mine && prev.length < 2
          ? [...prev, { progressionId: mine.id, entryId: e.id, game: `${e.home_team} – ${e.away_team}`, sign: commaLabel(e.market_label) }]
          : prev,
    )
  const fetchMine = useCallback(() => listProgressions().then((r) => setMine(r.mine && r.mine.status !== 'chiusa' ? r.mine : null), () => setMine(null)), [])
  useEffect(() => {
    void fetchMine()
  }, [fetchMine])

  const fetchEntries = useCallback(
    () =>
      listEntries(filters).then(
        (r) => {
          setEntries(r.entries)
          setError(null)
        },
        (e: unknown) => setError(errorText(e)),
      ),
    [filters],
  )
  useEffect(() => {
    void fetchEntries()
  }, [fetchEntries])

  const weeks = useMemo(() => {
    const out = new Map<string, JournalEntry[]>()
    for (const e of entries ?? []) out.set(e.week, [...(out.get(e.week) ?? []), e])
    return [...out.entries()]
  }, [entries])

  if (error) return <p className="text-sm text-rose-700">{error}</p>
  if (entries === null) return <p className="text-sm text-slate-500">Carico le giocate…</p>
  if (!entries.length) {
    return (
      <div className={`${todayCard} ${todayCardPadding} text-sm text-slate-600`}>
        Nessuna giocata nel periodo. Le aggiungi con «+ Aggiungi al diario» da Cecchino Today, Bet Builder o Bet Builder V3.
      </div>
    )
  }
  const open = entries.find((e) => e.id === openId) ?? null
  return (
    <div className="space-y-4">
      {mine ? <GiocateProgressionHeader prog={mine} /> : null}
      {weeks.map(([week, rows]) => {
        const settled = rows.filter((r) => r.outcome === 'won' || r.outcome === 'lost')
        const won = settled.filter((r) => r.outcome === 'won').length
        const pending = rows.filter((r) => r.outcome === 'pending').length
        const units = settled.reduce((t, r) => t + (r.profit_units ?? 0), 0)
        // 03/12/2026 (prompt 12): CLV medio per analista nella settimana (valore contro la chiusura)
        const byAnalyst = new Map<string, number[]>()
        for (const r of rows) if (r.clv != null) byAnalyst.set(r.user_name ?? 'tu', [...(byAnalyst.get(r.user_name ?? 'tu') ?? []), r.clv])
        return (
          <section key={week} className={`${todayCard} overflow-hidden`}>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50/70 px-4 py-2">
              <p className="text-sm font-semibold text-slate-800">Settimana {week.split('-W')[1]} · {week.split('-W')[0]}</p>
              <p className="text-[13px] text-slate-600">
                {rows.length} giocate · {settled.length} chiuse · {won} vinte · {pending} in corso ·{' '}
                <b className={units > 0 ? 'text-emerald-700' : units < 0 ? 'text-rose-700' : ''}>{unitsText(units)}</b>
                {[...byAnalyst.entries()].map(([name, clvs]) => (
                  <span key={name} className="ml-2 text-slate-500">
                    · CLV {meta.is_admin ? `${name} ` : ''}
                    {clvText(clvs.reduce((a, b) => a + b, 0) / clvs.length)}
                  </span>
                ))}
              </p>
            </div>
            <div className="divide-y divide-slate-100">
              {rows.map((e) => (
                <div key={e.id} className={`${sheet?.target.entryId === e.id ? 'bg-brand-tint' : ''}`}>
                <button type="button" onClick={() => setOpenId(e.id)} className="grid w-full min-w-0 gap-1 px-4 py-2.5 text-left hover:bg-slate-50 lg:grid-cols-[110px_minmax(0,1fr)_110px_96px_90px_110px_90px] lg:items-center lg:gap-3">
                  <span className="text-[13px] text-slate-500">{kickoffText(e.kickoff)}</span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-900">
                      {e.home_team} – {e.away_team}
                    </span>
                    <span className="block truncate text-[13px] text-slate-500">
                      {e.league_name} · {e.source_label}
                      {meta.is_admin && e.user_name ? ` · ${e.user_name}` : ''}
                    </span>
                  </span>
                  <span className="text-sm font-semibold text-slate-800">{commaLabel(e.market_label)}</span>
                  <span className="text-sm tabular-nums text-slate-700">
                    {quota2(e.quota)}
                    {e.low_quota ? (
                      <span className="mt-0.5 block">
                        <LowQuotaTag />
                      </span>
                    ) : null}
                    {e.bookmaker ? <span className="block text-[11px] text-slate-400">{e.bookmaker}</span> : null}
                    <ClvBadge entry={e} />
                  </span>
                  <span className="text-sm tabular-nums text-slate-700">{e.stake ? formatEuro(e.stake) : '—'}</span>
                  <span>
                    <span className={`rounded-full px-2 py-0.5 text-[12px] font-medium ${OUTCOME_BADGE[e.outcome]}`}>{OUTCOME_LABELS[e.outcome]}</span>
                    {e.result_ft ? <span className="ml-1.5 text-[13px] tabular-nums text-slate-500">{e.result_ft}{e.result_ht ? ` (${e.result_ht})` : ''}</span> : null}
                    {e.live_note ? <span className="mt-1 block text-[12px] text-slate-500">{e.live_note}</span> : null}
                    {e.out_of_rules ? (
                      <span
                        className="mt-1 block w-fit rounded-full bg-rose-50 px-2 py-0.5 text-[12px] font-medium text-rose-700 ring-1 ring-inset ring-rose-200"
                        title={(e.rule_warnings ?? []).map((w) => w.text).join(' · ')}
                      >
                        {e.coverage ? 'copertura' : e.is_exception ? 'eccezione' : 'fuori regola'}
                      </span>
                    ) : null}
                    {e.out_of_perimeter ? (
                      <span className="mt-1 block w-fit rounded-full bg-slate-100 px-2 py-0.5 text-[12px] font-medium text-slate-600" title="Campionato non ammesso (semiprofessionisti o oltre la 3ª serie europea / 2ª extraeuropea)">
                        fuori perimetro
                      </span>
                    ) : null}
                    {e.to_review ? (
                      <span className="mt-1 block w-fit rounded-full bg-amber-50 px-2 py-0.5 text-[12px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
                        da rivedere
                      </span>
                    ) : null}
                  </span>
                  <span className={`text-sm font-semibold tabular-nums ${(e.profit ?? 0) > 0 ? 'text-emerald-700' : (e.profit ?? 0) < 0 ? 'text-rose-700' : 'text-slate-500'}`}>
                    {e.profit !== null && e.stake ? money(e.profit) : e.profit_units !== null ? unitsText(e.profit_units) : ''}
                  </span>
                  <EntryNotesLine entry={e} />
                </button>
                {(e.progression && (e.progression.state !== 'none' || e.progression.combos?.length || e.progression.can_combo)) || e.live || e.segni ? (
                  <div className="flex flex-wrap items-center gap-2 px-4 pb-2.5 lg:pl-[138px]">
                    {e.progression && e.progression.state !== 'none' ? (
                      <EntryProgressionCell
                        value={e.progression}
                        mine={meta.user_id === e.user_id}
                        onAdd={() => setSheet({ kind: 'add', target: { progressionId: e.progression!.progression_id!, entryId: e.id, game: `${e.home_team} – ${e.away_team}`, sign: commaLabel(e.market_label) } })}
                        onRemove={() => setSheet({ kind: 'remove', target: { progressionId: e.progression!.progression_id!, entryId: e.id, game: `${e.home_team} – ${e.away_team}`, sign: commaLabel(e.market_label) } })}
                      />
                    ) : null}
                    <EntryComboCell
                      value={e.progression}
                      mine={mine !== null && meta.user_id === e.user_id}
                      picked={picks.some((p) => p.entryId === e.id)}
                      full={picks.length >= 2}
                      onPick={() => togglePick(e)}
                      onRemove={(c) => setSheet({ kind: 'remove', target: { progressionId: c.progression_id, entryId: e.id, rowId: c.row_id, game: `${e.home_team} – ${e.away_team} + ${c.with}`, sign: `doppia a quota ${quota2(Number(c.quota))}` } })}
                    />
                    <EntrySegniCell
                      value={e.segni}
                      mine={meta.user_id === e.user_id}
                      onRemove={() => e.segni && setSegniSheet({ kind: 'remove', target: { kind: e.segni.kind, entryId: e.id, game: `${e.home_team} – ${e.away_team}` } })}
                    />
                    {/* 06/12/2026 (correzioni, punto 10): giocata LIVE, con conferma o annullamento dell'amministratore */}
                    <LiveBadge live={e.live} />
                    {e.late ? <LiveAnnulledText text={`registrata a posteriori: ${e.late.reason ?? ''}`} /> : null}
                    {meta.is_admin ? <LiveReview entry={e} onChanged={() => void fetchEntries()} /> : null}
                  </div>
                ) : null}
                </div>
              ))}
            </div>
          </section>
        )
      })}
      <ComboBar picks={picks} onClear={() => setPicks([])} onCreate={() => setComboOpen(true)} />
      {comboOpen && picks.length === 2 ? (
        <ConfirmComboSheet
          picks={picks}
          onClose={() => setComboOpen(false)}
          onDone={() => {
            setComboOpen(false)
            setPicks([])
            void fetchEntries()
            void fetchMine()
          }}
        />
      ) : null}
      {sheet?.kind === 'add' ? (
        <ConfirmAddSheet target={sheet.target} onClose={() => setSheet(null)} onDone={() => { setSheet(null); void fetchEntries(); void fetchMine() }} />
      ) : null}
      {sheet?.kind === 'remove' ? (
        <RemoveSheet target={sheet.target} onClose={() => setSheet(null)} onDone={() => { setSheet(null); void fetchEntries(); void fetchMine() }} />
      ) : null}
      {segniSheet?.kind === 'remove' ? (
        <SegniRemoveSheet target={segniSheet.target} onClose={() => setSegniSheet(null)} onDone={() => { setSegniSheet(null); void fetchEntries(); void fetchMine() }} />
      ) : null}
      {open ? (
        <EntryDrawer
          entry={open}
          meta={meta}
          onClose={() => setOpenId(null)}
          onChanged={() => void fetchEntries()}
        />
      ) : null}
    </div>
  )
}

function clvText(v: number): string {
  const pctValue = Math.round(v * 1000) / 10
  return `${pctValue > 0 ? '+' : pctValue < 0 ? '−' : ''}${Math.abs(pctValue).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`
}

function closingTitle(e: JournalEntry): string {
  if (e.closing_status === 'nd') return `Chiusura non disponibile${e.closing_note ? `: ${e.closing_note}` : ''}`
  if (e.closing_status !== 'ok') return 'La quota di chiusura si legge 60 minuti prima del calcio d’inizio'
  const prob = e.closing_prob != null ? ` · probabilità di chiusura senza margine ${(e.closing_prob * 100).toLocaleString('it-IT', { maximumFractionDigits: 1 })}%` : ''
  const ratio = e.clv_ratio != null ? ` · con la vecchia formula (quota ÷ chiusura − 1) ${clvText(e.clv_ratio)}` : ''
  return `Chiusura ${e.closing_quota} ${e.closing_bookmaker ?? ''}${e.closing_note ? ` (${e.closing_note})` : ''}${prob} · CLV = quota presa × probabilità senza margine − 1${ratio}`
}

/** CLV della giocata (09/11/2026): verde se abbiamo comprato meglio della chiusura, rosso se peggio. */
function ClvBadge({ entry }: { entry: JournalEntry }) {
  if (entry.closing_status === 'nd') {
    return (
      <span className="mt-0.5 block w-fit rounded px-1 text-[11px] text-slate-400 ring-1 ring-inset ring-slate-200" title={closingTitle(entry)}>
        {entry.live ? 'CLV n.d. live' : 'CLV n.d.'}
      </span>
    )
  }
  if (entry.clv == null) {
    // chiusura letta ma senza probabilita' senza margine (giocate vecchie): resta la vecchia formula, scritta come tale
    if (entry.clv_ratio == null) return null
    return (
      <span className="mt-0.5 block w-fit rounded px-1 text-[11px] text-slate-500 ring-1 ring-inset ring-slate-200" title={closingTitle(entry)}>
        CLV n.d. · q/c {clvText(entry.clv_ratio)}
      </span>
    )
  }
  const tone = entry.clv > 0 ? 'bg-emerald-50 text-emerald-700 ring-emerald-200' : entry.clv < 0 ? 'bg-rose-50 text-rose-700 ring-rose-200' : 'bg-slate-50 text-slate-600 ring-slate-200'
  return (
    <span className={`mt-0.5 block w-fit rounded px-1 text-[11px] font-semibold ring-1 ring-inset ${tone}`} title={closingTitle(entry)}>
      CLV {clvText(entry.clv)}
    </span>
  )
}

function ClosingLine({ entry }: { entry: JournalEntry }) {
  const bits = [
    entry.quota_tool ? `quota del tool ${entry.quota_tool}` : null,
    entry.closing_status === 'ok' && entry.closing_quota
      ? `chiusura ${entry.closing_quota} ${entry.closing_bookmaker ?? ''}${entry.closing_note ? ` (${entry.closing_note})` : ''}`.trim()
      : entry.closing_status === 'nd'
        ? `chiusura n.d.${entry.closing_note ? ` (${entry.closing_note})` : ''}`
        : 'chiusura: si legge 60 minuti prima del calcio d’inizio',
    entry.closing_prob != null ? `senza margine ${(entry.closing_prob * 100).toLocaleString('it-IT', { maximumFractionDigits: 1 })}%` : null,
    entry.clv != null ? `CLV ${clvText(entry.clv)}` : entry.closing_status === 'ok' ? 'CLV senza margine n.d.' : null,
    entry.clv_ratio != null ? `quota ÷ chiusura ${clvText(entry.clv_ratio)}` : null,
  ].filter(Boolean)
  return <p className="mt-1 text-[13px] text-slate-500">{bits.join(' · ')}</p>
}

const ANSWER_LABELS: Record<string, string> = { assenze: 'Assenze pesanti confermate', allenatore: 'Cambio allenatore o crisi', motivazione: 'Motivazione particolare' }
const ANSWER_TEXT: Record<string, string> = { si: 'sì', no: 'no', nv: 'non verificato' }
const FIELD_LABELS: Record<string, string> = {
  market_key: 'segno',
  quota: 'quota presa',
  bookmaker: 'bookmaker',
  stake: 'puntata',
  stake_suggested: 'puntata suggerita',
  cycle_id: 'progressione',
  checklist_json: 'scheda pronostico',
  analysis_note: 'modalità di intervento',
  notes: 'note',
  minutes_spent: 'minuti di analisi',
  answers_json: 'tre domande',
  risk_note: 'cosa potrebbe smentirla',
}

function dateTime(iso: string | null | undefined): string {
  if (!iso) return 'n.d.'
  return new Date(iso).toLocaleString('it-IT', { timeZone: 'Europe/Rome', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function hourOf(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }) : 'n.d.'
}

/** Scheda tecnica della giocata (modifica 12): salvata da sola, non modificabile; sotto, le modifiche successive. */
function TechSheetBox({ entry, changes }: { entry: JournalEntry; changes: EntryChange[] | null }) {
  const t = entry.tech
  if (!t) return null
  const before = entry.kickoff && t.saved_at ? new Date(t.saved_at) < new Date(entry.kickoff) : true
  const rowsData: [string, string][] = [
    ['Salvata il', `${dateTime(t.saved_at)}${before ? ' (prima del via)' : ''}`],
    ['Quota presa · quota del tool', `${String(t.quota ?? entry.quota).replace('.', ',')} · ${t.q != null ? t.q.toFixed(2).replace('.', ',') : 'n.d.'}`],
    ['Ora della quota usata dalle regole', `${hourOf(t.q_at)}${t.q_source === 't75' ? ' (seconda lettura)' : t.q_source === 'morning' ? ' (mattino)' : t.q_source === 't30' ? ' (secondo tentativo a 30 minuti)' : t.q_source === 'mancante' ? ' (quota 2ª lettura mancante)' : t.q_source === 'live' ? ' (quota live Bet365, ora del salvataggio)' : ''}`],
    ['Versione Cecchino', t.cecchino_version ?? 'n.d.'],
    ['Versione regole', t.rules_version ?? 'n.d.'],
    ['Regole rispettate · violate', `${(t.violated ?? []).length ? 'tutte le altre' : 'tutte'} · ${(t.violated_text ?? []).join(', ') || 'nessuna'}`],
    ['Eccezione', t.exception ? `sì · ${t.exception_reason ?? ''}` : 'no'],
    ['Avvisi attivi al salvataggio', (t.alerts ?? []).map((a) => a.text).join(' · ') || 'nessuno'],
  ]
  return (
    <div className="rounded-xl border border-slate-200 p-3">
      <p className="text-sm font-semibold text-slate-800">Giocata salvata · scheda tecnica</p>
      <table className="mt-1 w-full text-[13px]">
        <tbody>
          {rowsData.map(([k, v]) => (
            <tr key={k} className="border-b border-slate-100">
              <td className="w-56 py-1 pr-2 text-slate-500">{k}</td>
              <td className="py-1 text-slate-800">{v}</td>
            </tr>
          ))}
          <tr>
            <td className="py-1 pr-2 align-top text-slate-500">Modifiche dopo il salvataggio</td>
            <td className="py-1 text-slate-800">
              {changes === null
                ? '…'
                : changes.length
                  ? changes.map((c, i) => (
                      <span key={i} className="block">
                        {dateTime(c.at)} · {FIELD_LABELS[c.field] ?? c.field}
                        {c.after_kickoff ? ' (dopo il via)' : ''}
                      </span>
                    ))
                  : 'nessuna'}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

/** Foto della giocata (modifica 18): miniature con didascalia e ora; dopo il via si aggiungono ma non si tolgono. */
function PhotosBox({ entry, photos, mine, onChanged }: { entry: JournalEntry; photos: EntryPhoto[] | null; mine: boolean; onChanged: () => void }) {
  const [urls, setUrls] = useState<Record<number, string>>({})
  const [open, setOpen] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [caption, setCaption] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let alive = true
    const made: string[] = []
    for (const p of photos ?? []) {
      photoBlobUrl(p).then(
        (u) => {
          made.push(u)
          if (alive) setUrls((x) => ({ ...x, [p.id]: u }))
        },
        () => undefined,
      )
    }
    return () => {
      alive = false
      made.forEach((u) => URL.revokeObjectURL(u))
    }
  }, [photos])
  const add = async () => {
    if (!file) return
    if (file.size > 5 * 1024 * 1024) return toast.error('Foto troppo grande: massimo 5 MB')
    if (caption.trim().length < 5) return toast.error('Scrivi la didascalia (almeno 5 caratteri)')
    setBusy(true)
    try {
      await uploadEntryPhoto(entry.id, file, caption.trim())
      setFile(null)
      setCaption('')
      onChanged()
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  const remove = async (p: EntryPhoto) => {
    if (!window.confirm('Togliere questa foto? Si può solo prima del via.')) return
    try {
      await removeEntryPhoto(entry.id, p.id)
      onChanged()
    } catch (e) {
      toast.error(errorText(e))
    }
  }
  if (!photos) return null
  if (!photos.length && !mine) return null
  return (
    <div className="space-y-2 rounded-xl border border-slate-200 p-3">
      <p className="text-sm font-semibold text-slate-800">Foto</p>
      {photos.length ? (
        <div className="flex flex-wrap gap-3">
          {photos.map((p) => (
            <figure key={p.id} className="w-28 text-[12px] text-slate-600">
              <button type="button" onClick={() => urls[p.id] && setOpen(urls[p.id])} className="block h-20 w-28 overflow-hidden rounded-lg bg-slate-100">
                {urls[p.id] ? <img src={urls[p.id]} alt={p.caption} className="h-full w-full object-cover" /> : null}
              </button>
              <figcaption className="mt-0.5">
                {p.caption}
                <span className="block text-slate-400">{dateTime(p.uploaded_at)}</span>
                {p.after_kickoff ? <span className="mt-0.5 inline-block rounded bg-slate-100 px-1 text-slate-500">aggiunta dopo il via</span> : null}
                {mine && !entry.locked && !p.after_kickoff ? (
                  <button type="button" className="block text-rose-700 underline" onClick={() => void remove(p)}>
                    togli
                  </button>
                ) : null}
              </figcaption>
            </figure>
          ))}
        </div>
      ) : (
        <p className="text-[13px] text-slate-500">Nessuna foto.</p>
      )}
      {mine && photos.length < 5 ? (
        <div className="flex flex-wrap items-center gap-2">
          <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-[13px]" />
          <input className="min-w-[180px] flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" placeholder="didascalia" value={caption} onChange={(e) => setCaption(e.target.value)} />
          <button type="button" className={btn} disabled={!file || busy} onClick={() => void add()}>
            {busy ? 'Carico…' : 'Allega foto'}
          </button>
          <p className="w-full text-[12px] text-slate-400">
            Niente foto con nomi, saldo o dati del conto: ritaglia prima di caricare.{entry.locked ? ' Dopo il via la foto resta con l’etichetta «aggiunta dopo il via».' : ''}
          </p>
        </div>
      ) : null}
      {open ? (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-900/70 p-4" onClick={() => setOpen(null)} role="dialog" aria-modal="true">
          <img src={open} alt="" className="max-h-full max-w-full rounded-lg" />
        </div>
      ) : null}
    </div>
  )
}

/** Versione del Diario e modifiche (30/12/2026, punto 7). */
function VersionNote({ meta }: { meta: JournalMeta | null }) {
  if (!meta?.version) return null
  return (
    <details className="mt-1 text-[13px] text-slate-500">
      <summary className="cursor-pointer">Versione {meta.version} · cosa è cambiato</summary>
      {(meta.changelog ?? []).map((c) => (
        <div key={c.version} className="mt-1.5 max-w-2xl">
          <p className="font-semibold text-slate-700">
            {c.date.split('-').reverse().join('/')} · {c.title}
          </p>
          <ul className="list-disc pl-5">
            {c.changes.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </div>
      ))}
    </details>
  )
}

function EntryDrawer({ entry, meta, onClose, onChanged }: { entry: JournalEntry; meta: JournalMeta; onClose: () => void; onChanged: () => void }) {
  // solo il proprietario modifica; l'amministratore legge i diari degli altri
  const mine = meta.can_write && meta.user_id === entry.user_id
  const newStyle = Boolean(entry.answers)
  const [checklist, setChecklist] = useState<Checklist>(entry.checklist)
  const [analysisNote, setAnalysisNote] = useState(entry.analysis_note ?? '')
  const [risk, setRisk] = useState(entry.risk_note ?? '')
  const [notes, setNotes] = useState(entry.notes ?? '')
  const [minutes, setMinutes] = useState(entry.minutes_spent ? String(entry.minutes_spent) : '')
  const [quota, setQuota] = useState(String(entry.quota))
  const [bookmaker, setBookmaker] = useState(entry.bookmaker ?? '')
  const [stake, setStake] = useState(entry.stake ? String(entry.stake) : '')
  // 30/12/2026 (punto 3): in progressione la puntata è una sola, quella del registro, e da qui non si cambia
  const inRegister = Boolean(entry.progression?.state === 'in' || entry.segni?.state === 'in' || entry.segni?.state === 'carta')
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState<{ changes: EntryChange[]; photos: EntryPhoto[] } | null>(null)
  const loadDetail = useCallback(() => {
    getEntry(entry.id).then(
      (d) => setDetail({ changes: d.changes, photos: d.photos }),
      () => setDetail({ changes: [], photos: [] }),
    )
  }, [entry.id])
  useEffect(() => {
    loadDetail()
  }, [loadDetail])

  const save = async () => {
    setBusy(true)
    try {
      const patch: Record<string, unknown> = { notes, minutes_spent: minutes ? Number(minutes) : null }
      if (!entry.locked) {
        if (newStyle) {
          if (risk.trim() !== (entry.risk_note ?? '')) patch.risk_note = risk.trim()
        } else {
          patch.checklist = checklist
          patch.analysis_note = analysisNote
        }
        const q = Number(quota.replace(',', '.'))
        if (q !== entry.quota) patch.quota = q
        if (bookmaker.trim() && bookmaker.trim() !== (entry.bookmaker ?? '')) patch.bookmaker = bookmaker.trim()
        const st = stake ? Number(stake.replace(',', '.')) : null
        if (!inRegister && st !== entry.stake) patch.stake = st
      }
      await updateEntry(entry.id, patch)
      toast.success('Salvato')
      onChanged()
      onClose()
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    if (!window.confirm('Togliere questa giocata dal diario?')) return
    setBusy(true)
    try {
      await deleteEntry(entry.id)
      toast.success('Giocata tolta')
      onChanged()
      onClose()
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const t = entry.tool
  const toolBits = [
    t.engine ? `motore ${t.engine}` : null,
    t.probability !== undefined && t.probability !== null ? `probabilità ${Math.round(t.probability > 1 ? t.probability : t.probability * 100)}%` : null,
    t.prob_cecchino ? `prob. Cecchino ${(t.prob_cecchino * 100).toFixed(0)}%` : null,
    t.index_score ? `indice ${Math.round(t.index_score)}` : null,
    t.quota_book ? `quota book ${t.quota_book}` : null,
  ].filter(Boolean)

  return (
    <div className="fixed inset-0 z-[65] flex justify-end bg-slate-900/40" role="dialog" aria-modal="true" onClick={onClose}>
      <aside className="h-full w-full max-w-xl space-y-4 overflow-y-auto bg-white p-5 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-[13px] text-slate-500">{kickoffText(entry.kickoff)} · {entry.league_name}</p>
            <h2 className="text-base font-semibold text-slate-900">
              {entry.home_team} – {entry.away_team}
            </h2>
            <p className="text-sm text-slate-700">
              <strong>{commaLabel(entry.market_label)}</strong> a {quota2(entry.quota)}
              {entry.bookmaker ? ` (${entry.bookmaker})` : ''} · {entry.source_label}
              {entry.user_name ? ` · ${entry.user_name}` : ''}
            </p>
          </div>
          <button type="button" className={btn} onClick={onClose}>
            Chiudi
          </button>
        </div>

        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-sm text-slate-700">
          <p>
            Esito: <span className={`rounded-full px-2 py-0.5 text-[12px] font-medium ${OUTCOME_BADGE[entry.outcome]}`}>{OUTCOME_LABELS[entry.outcome]}</span>
            {entry.result_ft ? ` · finale ${entry.result_ft}` : ''}
            {entry.result_ht ? ` · primo tempo ${entry.result_ht}` : ''}
            {entry.live_note ? ` · ${entry.live_note}` : ''}
            {entry.profit !== null ? ` · ${money(entry.profit)}` : ''}
          </p>
          {entry.live ? (
            <div className="mt-1.5 space-y-1 text-[13px]">
              <LiveBadge live={entry.live} />
              {entry.live.check_reason ? <p className="text-amber-800">{entry.live.check_reason}</p> : null}
              {entry.live.annulled ? <p className="text-slate-600">Annullata da un amministratore: {entry.live.annul_reason}</p> : null}
              {entry.live.confirmed_at ? <p className="text-emerald-700">Confermata da un amministratore</p> : null}
            </div>
          ) : null}
          {toolBits.length ? <p className="mt-1 text-[13px] text-slate-500">Il tool, quando l&apos;hai scelta: {toolBits.join(' · ')}</p> : null}
          <ClosingLine entry={entry} />
          {entry.locked ? <p className="mt-1 text-[13px] text-slate-500">Partita iniziata: si possono cambiare solo note e minuti.</p> : null}
          {entry.match_type || entry.quota_cecchino ? (
            <p className="mt-1 text-[13px] text-slate-500">
              {[entry.match_type ? `Partita: ${entry.match_type}` : null, entry.quota_cecchino ? `quota Cecchino ${entry.quota_cecchino}` : null]
                .filter(Boolean)
                .join(' · ')}
            </p>
          ) : null}
          {(entry.rule_warnings ?? []).length ? (
            <div className="mt-2 rounded-lg bg-rose-50 px-2.5 py-1.5 text-[13px] text-rose-800">
              {(entry.rule_warnings ?? []).map((w) => (
                <p key={w.code}>{w.text}</p>
              ))}
            </div>
          ) : null}
        </div>

        {!entry.locked && mine ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Quota presa</span>
              <input className={inputClass} value={quota} onChange={(e) => setQuota(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Bookmaker</span>
              <input className={inputClass} value={bookmaker} maxLength={40} onChange={(e) => setBookmaker(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Puntata (€)</span>
              <input className={`${inputClass} disabled:bg-slate-100 disabled:text-slate-500`} value={stake} disabled={inRegister} onChange={(e) => setStake(e.target.value)} />
              {inRegister ? <span className="text-[12px] text-slate-500">È quella del registro della progressione: la cambia solo l’amministratore da lì.</span> : null}
            </label>
          </div>
        ) : null}

        <AdviceBox advice={entry.advice ?? null} title="Consigli del tool al salvataggio" />
        {entry.tool_version ? <p className="text-[12px] text-slate-500">Salvata con la versione {entry.tool_version} del Diario</p> : null}
        {entry.is_exception ? (
          <div className="rounded-xl border-2 border-red-700 p-3 text-[13px] text-slate-700">
            <p className="font-semibold text-red-700">{entry.coverage ? 'Copertura · giocata fuori regola su un segno più largo' : 'Eccezione · giocata fuori regola'}</p>
            <p className="mt-0.5">{entry.exception_reason}</p>
            <p className="mt-0.5 text-[12px] text-slate-500">Contata a parte, nelle «eccezioni», e non nel rendimento delle regole.</p>
          </div>
        ) : null}
        {newStyle ? (
          <div className="space-y-2 rounded-xl border border-slate-200 p-3">
            <p className="text-sm font-semibold text-slate-800">Prima di salvare</p>
            {entry.news ? (
              <EntryNewsBox news={entry.news} />
            ) : (
              <p className="text-[13px] text-slate-700">
                {Object.entries(ANSWER_LABELS)
                  .map(([k, label]) => `${label}: ${ANSWER_TEXT[(entry.answers as Record<string, string> | null | undefined)?.[k] ?? ''] ?? 'n.d.'}`)
                  .join(' · ')}
              </p>
            )}
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Cosa potrebbe smentire questa giocata?</span>
              <textarea className={`${inputClass} min-h-[56px]`} value={risk} disabled={entry.locked || !mine} onChange={(e) => setRisk(e.target.value)} />
            </label>
          </div>
        ) : (
          <>
            <div>
              <p className="text-sm font-semibold text-slate-800">Scheda pronostico (fino al 26/11/2026)</p>
              <div className="mt-2">
                <ChecklistEditor items={meta.checklist} value={checklist} disabled={entry.locked || !mine} onChange={setChecklist} />
              </div>
            </div>
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Descrizione modalità di intervento</span>
              <textarea className={`${inputClass} min-h-[64px]`} value={analysisNote} disabled={entry.locked || !mine} onChange={(e) => setAnalysisNote(e.target.value)} />
            </label>
          </>
        )}
        <TechSheetBox entry={entry} changes={detail ? detail.changes : null} />
        <PhotosBox entry={entry} photos={detail ? detail.photos : null} mine={mine} onChanged={loadDetail} />
        <div className="grid gap-3 sm:grid-cols-[1fr_140px]">
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Note</span>
            <textarea className={`${inputClass} min-h-[64px]`} value={notes} disabled={!mine} onChange={(e) => setNotes(e.target.value)} />
          </label>
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Minuti di analisi</span>
            <input className={inputClass} value={minutes} disabled={!mine} onChange={(e) => setMinutes(e.target.value.replace(/\D/g, ''))} />
          </label>
        </div>
        <ReviewBox entry={entry} meta={meta} canWrite={meta.can_write} onChanged={onChanged} />
        {mine ? (
          <div className="flex flex-wrap justify-between gap-2">
            {!entry.locked ? (
              <button type="button" className={`${btn} text-rose-700`} onClick={() => void remove()} disabled={busy}>
                Togli dal diario
              </button>
            ) : (
              <span />
            )}
            <button type="button" className={btnPrimary} onClick={() => void save()} disabled={busy}>
              {busy ? 'Salvo…' : 'Salva'}
            </button>
          </div>
        ) : null}
      </aside>
    </div>
  )
}

// --- progressioni ---------------------------------------------------------------------------------

const SETTING_FIELDS: Record<MethodKey, { key: string; label: string; kind: 'euro' | 'pct' | 'int' | 'num' | 'bool' }[]> = {
  cecchino: [
    { key: 'bankroll', label: 'Cassa', kind: 'euro' },
    { key: 'target_pct', label: 'Target profitto (desiderato)', kind: 'pct' },
    { key: 'strike', label: 'Strike (resa) sul range quote', kind: 'pct' },
    { key: 'bets', label: 'Numero di scommesse previste', kind: 'int' },
    { key: 'quota_min', label: 'Quota minima', kind: 'num' },
    { key: 'quota_max', label: 'Quota massima', kind: 'num' },
  ],
  ceccxino: [
    { key: 'bankroll', label: 'Cassa iniziale', kind: 'euro' },
    { key: 'base_pct', label: 'Puntata base (% cassa)', kind: 'pct' },
    { key: 'step_down', label: 'Dopo una vinta scendi di (€)', kind: 'num' },
    { key: 'stop_loss_pct', label: 'Stop loss', kind: 'pct' },
    { key: 'stop_win_pct', label: 'Stop win', kind: 'pct' },
    { key: 'decimals', label: 'Puntate con decimali', kind: 'bool' },
  ],
  meraviglia: [
    { key: 'bankroll', label: 'Cassa iniziale del mese', kind: 'euro' },
    { key: 'stake_pct', label: '% puntata', kind: 'pct' },
    { key: 'monthly_withdrawal', label: 'Prelievo mensile (€)', kind: 'euro' },
  ],
}

/** Vecchie progressioni (Cecchino, CeccXino, 8ª Meraviglia): fuori dal menu dal 06/12/2026, dati in sola lettura. */
export function CyclesTab({ meta, userId, onSaved }: { meta: JournalMeta; userId: number | null; onSaved: () => void }) {
  const [cycles, setCycles] = useState<Cycle[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  const fetchCycles = useCallback(
    () =>
      listCycles({ user_id: userId }).then(
        (r) => {
          setCycles(r.cycles)
          setError(null)
        },
        (e: unknown) => setError(errorText(e)),
      ),
    [userId],
  )
  useEffect(() => {
    void fetchCycles()
  }, [fetchCycles])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          Ogni progressione segue un metodo (Cecchino, CeccXino, 8ª Meraviglia): il tool calcola la puntata della prossima giocata
          come nel file Excel, tu puoi sempre puntare un importo diverso.
        </p>
        {meta.can_write ? (
          <button type="button" className={btnPrimary} onClick={() => setCreating(true)} disabled={creating}>
            Nuova progressione
          </button>
        ) : null}
      </div>
      {creating ? (
        <NewCycleForm
          meta={meta}
          onCancel={() => setCreating(false)}
          onCreated={() => {
            setCreating(false)
            if (meta.user_id === null) onSaved()
            void fetchCycles()
          }}
        />
      ) : null}
      {error ? <p className="text-sm text-rose-700">{error}</p> : null}
      {cycles === null ? (
        <p className="text-sm text-slate-500">Carico le progressioni…</p>
      ) : cycles.length === 0 ? (
        <div className={`${todayCard} ${todayCardPadding} text-sm text-slate-600`}>Nessuna progressione: creane una per avere la puntata calcolata dal metodo.</div>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {cycles.map((c) => (
            <CycleCard key={c.id} cycle={c} canWrite={meta.can_write && c.user_id === meta.user_id} onChanged={() => void fetchCycles()} />
          ))}
        </div>
      )}
    </div>
  )
}

function NewCycleForm({ meta, onCancel, onCreated }: { meta: JournalMeta; onCancel: () => void; onCreated: () => void }) {
  const [method, setMethod] = useState<MethodKey>('cecchino')
  const defaults = meta.methods.find((m) => m.key === method)?.defaults ?? {}
  const [values, setValues] = useState<Record<string, string | boolean>>({})
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  const shown = (key: string, kind: string): string | boolean => {
    if (key in values) return values[key]
    const d = defaults[key]
    if (kind === 'bool') return Boolean(d)
    if (kind === 'pct') return String(Math.round(Number(d) * 1000) / 10)
    return String(d ?? '')
  }

  const submit = async () => {
    const settings: Record<string, number | boolean> = {}
    for (const f of SETTING_FIELDS[method]) {
      const v = shown(f.key, f.kind)
      settings[f.key] = f.kind === 'bool' ? Boolean(v) : f.kind === 'pct' ? Number(String(v).replace(',', '.')) / 100 : Number(String(v).replace(',', '.'))
    }
    setBusy(true)
    try {
      await createCycle({ name, method, settings })
      toast.success('Progressione creata')
      onCreated()
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`${todayCard} ${todayCardPadding} space-y-3`}>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-[13px] font-medium text-slate-600">Metodo</span>
          <select
            className={inputClass}
            value={method}
            onChange={(e) => {
              setMethod(e.target.value as MethodKey)
              setValues({})
            }}
          >
            {meta.methods.map((m) => (
              <option key={m.key} value={m.key}>
                {m.label} (max {m.max_bets} giocate)
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-[13px] font-medium text-slate-600">Nome</span>
          <input className={inputClass} placeholder="es. Novembre" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        {SETTING_FIELDS[method].map((f) =>
          f.kind === 'bool' ? (
            <label key={f.key} className="flex items-center gap-2 pt-6 text-sm text-slate-700">
              <input type="checkbox" checked={Boolean(shown(f.key, f.kind))} onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.checked }))} />
              {f.label}
            </label>
          ) : (
            <label key={f.key} className="block">
              <span className="text-[13px] font-medium text-slate-600">
                {f.label}
                {f.kind === 'pct' ? ' (%)' : f.kind === 'euro' ? ' (€)' : ''}
              </span>
              <input className={inputClass} inputMode="decimal" value={String(shown(f.key, f.kind))} onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))} />
            </label>
          ),
        )}
      </div>
      <div className="flex justify-end gap-2">
        <button type="button" className={btn} onClick={onCancel} disabled={busy}>
          Annulla
        </button>
        <button type="button" className={btnPrimary} onClick={() => void submit()} disabled={busy}>
          {busy ? 'Creo…' : 'Crea progressione'}
        </button>
      </div>
    </div>
  )
}

function CycleCard({ cycle, canWrite, onChanged }: { cycle: Cycle; canWrite: boolean; onChanged: () => void }) {
  const s = cycle.state
  const info = s.info as Record<string, number | number[] | undefined>
  const [quota, setQuota] = useState('')
  const [suggestion, setSuggestion] = useState<Cycle['suggestion'] | null>(null)
  const [entries, setEntries] = useState<JournalEntry[] | null>(null)
  const q = Number(quota.replace(',', '.'))

  useEffect(() => {
    if (!(q > 1)) return
    let alive = true
    const t = window.setTimeout(() => {
      getCycle(cycle.id, q).then((r) => alive && setSuggestion(r.cycle.suggestion ?? null), () => undefined)
    }, 300)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [cycle.id, q])

  const toggle = async () => {
    try {
      await updateCycle(cycle.id, { status: cycle.status === 'aperta' ? 'chiusa' : 'aperta' })
      onChanged()
    } catch (e) {
      toast.error(errorText(e))
    }
  }

  const details: string[] = []
  if (cycle.method === 'cecchino') {
    details.push(`obiettivo ${formatEuro(Number(info.target_profit))}`, `devi vincere ancora ${info.wins_needed}`, `puoi perdere ${info.losses_allowed}`, `quota di riferimento ${info.ref_quota}`)
  } else if (cycle.method === 'ceccxino') {
    details.push(`puntata base ${formatEuro(Number(info.base_stake))}`, `stop loss a ${formatEuro(Number(info.stop_loss_at))}`, `stop win a ${formatEuro(Number(info.stop_win_at))}`)
  } else {
    details.push(`puntata ${(Number(info.stake_pct) * 100).toFixed(1).replace('.', ',')}% della cassa + recupero delle perse`)
  }

  return (
    <section className={`${todayCard} ${todayCardPadding} space-y-3`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className={todaySectionTitle}>{cycle.name}</h3>
          <p className={todaySectionSubtitle}>
            {cycle.method_label} · {s.status_label}
            {cycle.status === 'chiusa' ? ' · chiusa' : ''}
            {cycle.user_name ? ` · ${cycle.user_name}` : ''}
          </p>
        </div>
        {canWrite ? (
          <button type="button" className={btn} onClick={() => void toggle()}>
            {cycle.status === 'aperta' ? 'Chiudi' : 'Riapri'}
          </button>
        ) : null}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Tile label="Cassa" value={formatEuro(s.bankroll)} sub={`partenza ${formatEuro(s.bankroll_start)}`} />
        <Tile label="Profitto" value={money(s.profit)} tone={s.profit > 0 ? 'pos' : s.profit < 0 ? 'neg' : undefined} />
        <Tile label="Vinte / perse" value={`${s.won} / ${s.lost}`} sub={`${s.bets_played} di ${s.max_bets} giocate`} />
        <Tile label="In corso" value={String(cycle.pending)} sub={cycle.pending ? `${formatEuro(cycle.pending_stake)} in gioco` : undefined} />
      </div>
      <p className="text-[13px] text-slate-600">{details.join(' · ')}</p>
      {cycle.status === 'aperta' ? (
        <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Prossima giocata a quota</span>
            <input className="mt-1 w-28 rounded-lg border border-slate-300 px-3 py-2 text-sm" inputMode="decimal" value={quota} onChange={(e) => setQuota(e.target.value)} placeholder="es. 1.80" />
          </label>
          <p className="pb-2 text-sm text-slate-800">
            {q > 1 && suggestion ? (
              suggestion.stake ? (
                <>
                  Punta <strong>{formatEuro(suggestion.stake)}</strong>
                  {suggestion.warning ? <span className="block text-[13px] text-amber-700">{suggestion.warning}</span> : null}
                  {suggestion.note ? <span className="block text-[13px] text-slate-500">{suggestion.note}</span> : null}
                </>
              ) : (
                suggestion.reason
              )
            ) : (
              <span className="text-slate-500">Scrivi la quota per vedere la puntata del metodo</span>
            )}
          </p>
        </div>
      ) : null}
      <button
        type="button"
        className="text-[13px] font-semibold text-slate-700"
        onClick={() => (entries ? setEntries(null) : getCycle(cycle.id).then((r) => setEntries(r.entries), () => setEntries([])))}
      >
        {entries ? '▾ Nascondi giocate' : `▸ Giocate (${cycle.entries_total})`}
      </button>
      {entries ? (
        <ul className="divide-y divide-slate-100 text-[13px] text-slate-700">
          {entries.map((e, i) => (
            <li key={e.id} className="flex flex-wrap justify-between gap-2 py-1.5">
              <span>
                {i + 1}. {e.home_team} – {e.away_team} · {commaLabel(e.market_label)} @ {quota2(e.quota)}
              </span>
              <span className="tabular-nums">
                {e.stake ? formatEuro(e.stake) : '—'} · {OUTCOME_LABELS[e.outcome]} {e.profit !== null ? `· ${money(e.profit)}` : ''}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

function Tile({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'pos' | 'neg' }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3 py-2">
      <p className="text-[12px] font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`text-base font-semibold tabular-nums ${tone === 'pos' ? 'text-emerald-700' : tone === 'neg' ? 'text-rose-700' : 'text-slate-900'}`}>{value}</p>
      {sub ? <p className="text-[12px] text-slate-500">{sub}</p> : null}
    </div>
  )
}

// --- report ---------------------------------------------------------------------------------------

const MOVE_NAMES: Record<string, string> = {
  HOME: '1',
  DRAW: 'X',
  AWAY: '2',
  OVER_2_5: 'Over 2,5',
  UNDER_2_5: 'Under 2,5',
  OVER_1_5: 'Over 1,5',
  UNDER_3_5: 'Under 3,5',
  DRAW_PT: 'X PT',
  UNDER_PT_1_5: 'Under 1,5 PT',
}

/** Seconda lettura a 75' su tutte le gare del Diario (18/11/2026, 8 settimane): il mercato va verso il Cecchino? */
const HEALTH_STYLE: Record<string, { color: string; background: string }> = {
  ok: { color: 'var(--color-emerald-700)', background: 'var(--color-emerald-50)' },
  errore: { color: 'var(--color-red-700)', background: 'var(--color-red-50)' },
  'da verificare': { color: 'var(--color-amber-800)', background: 'var(--color-amber-50)' },
}

/** «Salute dei dati» (risposta 5 di Giovanni, 05/12/2026 sera): i controlli permanenti della REGOLA «errori risolti
 *  per sempre» sulle gare di oggi. Lo stesso elenco lo legge la guardia del mattino del CF da un indirizzo a parte. */
function DataHealthBox() {
  const [data, setData] = useState<DataHealth | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let alive = true
    getDataHealth().then(
      (d) => alive && setData(d),
      (e: unknown) => alive && setError(errorText(e)),
    )
    return () => {
      alive = false
    }
  }, [])
  if (error) return <p className="text-sm text-rose-700">Salute dei dati: {error}</p>
  if (!data) return <p className="text-sm text-slate-500">Controllo la salute dei dati…</p>
  const summary = !data.errors && !data.to_check ? 'tutto a posto' : [data.errors ? `${data.errors} ${data.errors === 1 ? 'errore' : 'errori'}` : null, data.to_check ? `${data.to_check} da verificare` : null].filter(Boolean).join(' · ')
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="salute-dati">
      <h3 className={todaySectionTitle}>Salute dei dati · oggi</h3>
      <p className={todaySectionSubtitle}>
        {data.games} gare del Diario del {new Date(`${data.day}T12:00:00Z`).toLocaleDateString('it-IT')} · {summary} · calcolata alle{' '}
        {new Date(data.computed_at).toLocaleTimeString('it-IT', { timeZone: 'Europe/Rome', hour: '2-digit', minute: '2-digit' })}
      </p>
      <ul className="mt-2 divide-y divide-slate-100">
        {data.checks.map((c) => (
          <li key={c.key} className="py-1.5">
            <details>
              <summary className={`flex cursor-pointer list-none items-start gap-2 text-[14px] ${c.items.length ? '' : 'cursor-default'}`}>
                <span className="mt-0.5 shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-semibold leading-4" style={HEALTH_STYLE[c.status]}>
                  {c.status}
                </span>
                <span className="min-w-0 flex-1 text-slate-800">
                  {c.label}
                  {c.rule ? <span className="text-[13px] text-slate-400"> · {c.rule}</span> : null}
                </span>
                <b className="shrink-0 tabular-nums text-slate-900">{c.count}</b>
              </summary>
              {c.items.length ? (
                <ul className="mt-1 space-y-0.5 pl-2 text-[13px] text-slate-600">
                  {c.items.map((it) => (
                    <li key={it} className="break-words">
                      {it}
                    </li>
                  ))}
                  {c.count > c.items.length ? <li className="text-slate-400">… e altre {c.count - c.items.length}</li> : null}
                </ul>
              ) : null}
            </details>
          </li>
        ))}
      </ul>
    </section>
  )
}

function OddsMovesReport() {
  const [data, setData] = useState<OddsMovesSummary | null>(null)
  useEffect(() => {
    let alive = true
    getOddsMoves().then(
      (d) => {
        if (alive) setData(d)
      },
      () => undefined,
    )
    return () => {
      alive = false
    }
  }, [])
  if (!data) return null
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <h3 className={todaySectionTitle}>Movimento delle quote · mattino → 75&apos; dal via</h3>
      <p className={todaySectionSubtitle}>
        Tutte le gare del Diario (fino al 05/12/2026 solo quelle con almeno un segno in fascia), seconda lettura Bet365{' '}
        {data.until ? `fino al ${new Date(`${data.until}T12:00:00Z`).toLocaleDateString('it-IT')}` : 'fissa dal 26/11/2026'} · {data.reads} letture.
        &quot;Verso il Cecchino&quot; = il mercato si è mosso dalla parte del nostro numero; il CLV è quello di chi comprava al mattino.
      </p>
      {data.markets.length ? (
        <table className="mt-2 w-full text-[13px] tabular-nums">
          <thead>
            <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-400">
              <th className="py-1 text-left font-semibold">Mercato</th>
              <th className="px-1 py-1 text-right font-semibold">Quote</th>
              <th className="px-1 py-1 text-right font-semibold">Verso il Cecchino</th>
              <th className="px-1 py-1 text-right font-semibold">Movimento medio</th>
              <th className="px-1 py-1 text-right font-semibold">CLV del mattino</th>
            </tr>
          </thead>
          <tbody>
            {data.markets.map((m) => (
              <tr key={m.key} className="border-b border-slate-100">
                <td className="py-1 text-slate-700">{MOVE_NAMES[m.key] ?? m.key}</td>
                <td className="px-1 py-1 text-right">{m.n}</td>
                <td className="px-1 py-1 text-right">
                  {m.toward_cecchino_pct != null ? `${m.toward_cecchino_pct.toLocaleString('it-IT')}%` : '—'}
                  <span className="text-[11px] text-slate-400"> su {m.judged}</span>
                </td>
                <td className="px-1 py-1 text-right">{m.avg_abs_move_points != null ? `${m.avg_abs_move_points.toLocaleString('it-IT')} punti` : '—'}</td>
                <td className="px-1 py-1 text-right">
                  {m.clv_morning_avg_pct != null ? `${m.clv_morning_avg_pct > 0 ? '+' : ''}${m.clv_morning_avg_pct.toLocaleString('it-IT')}%` : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="mt-2 text-[13px] text-slate-500">Ancora nessuna seconda lettura: arrivano 75 minuti prima di ogni gara del Diario.</p>
      )}
    </section>
  )
}

function signedNum(v: number | null | undefined, suffix: string): string {
  if (v == null) return 'n.d.'
  const t = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: suffix === ' u' ? 2 : 1, maximumFractionDigits: suffix === ' u' ? 2 : 1 })
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${t}${suffix}`
}

/** CLV in due colonne nel resoconto (modifica 10). Chiusura mancante = n.d., fuori dalla media. */
function ClvTwoColumns({ t }: { t: ReportRow }) {
  const tone = (v: number | null | undefined) => (v == null ? 'text-slate-500' : v > 0 ? 'text-emerald-700' : v < 0 ? 'text-rose-700' : 'text-slate-700')
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <h3 className={todaySectionTitle}>Resoconto · CLV in due colonne</h3>
      <table className="mt-2 w-full max-w-2xl text-[13px] tabular-nums">
        <thead>
          <tr className="border-b border-slate-200 text-left text-[12px] text-slate-500">
            <th className="py-1 font-medium" />
            <th className="py-1 font-medium">
              Movimento quota
              <span className="block text-[11px] font-normal text-slate-400">quota presa ÷ quota di chiusura − 1</span>
            </th>
            <th className="py-1 font-medium">
              Valore contro la chiusura
              <span className="block text-[11px] font-normal text-slate-400">quota presa × prob. chiusura senza margine − 1</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr className="border-b border-slate-100">
            <td className="py-1.5 text-slate-600">Media ({t.clv_ratio_n ?? 0} e {t.clv_n ?? 0} giocate)</td>
            <td className={`py-1.5 font-semibold ${tone(t.clv_ratio_avg_pct)}`}>{signedNum(t.clv_ratio_avg_pct, '%')}</td>
            <td className={`py-1.5 font-semibold ${tone(t.clv_avg_pct)}`}>{signedNum(t.clv_avg_pct, '%')}</td>
          </tr>
          <tr>
            <td className="py-1.5 text-slate-600">Giocate positive</td>
            <td className="py-1.5 font-semibold">{pct(t.clv_ratio_pos_pct ?? null)}</td>
            <td className="py-1.5 font-semibold">{pct(t.clv_pos_pct ?? null)}</td>
          </tr>
        </tbody>
      </table>
      <p className="mt-1.5 text-[12px] text-slate-500">
        La prima dice se abbiamo preso un prezzo migliore della chiusura. La seconda dice se il prezzo era buono anche togliendo il margine del book: con la
        quota ferma vale circa −5%, cioè il margine stesso. Chiusura mancante = n.d., fuori dalla media.
      </p>
    </section>
  )
}

function roiOf(g: RuleGroup): number | null {
  return g.settled ? (100 * g.units) / g.settled : null
}

/** Giudizio di R1 del 7/12/2026 (Giovanni): se i segni tolti non rendono almeno 1,5 punti meno dei rimasti, R1 passa ad avviso. */
function R1Verdict({ value }: { value: RuleValue }) {
  const inside = value.groups.find((g) => g.key === 'dentro')
  const removed = value.groups.find((g) => g.key === 'tolte')
  const a = inside ? roiOf(inside) : null
  const b = removed ? roiOf(removed) : null
  const gap = a != null && b != null ? a - b : null
  return (
    <p className='mt-1.5 rounded-md bg-slate-50 px-2 py-1 text-[12px] text-slate-600'>
      Giudizio di R1 il 7 dicembre (filtro «R1»): resta un blocco se le tolte rendono almeno 1,5 punti meno delle giocate dentro le regole.{' '}
      {value.rule === 'R1' && gap != null ? (
        <b className={gap >= 1.5 ? 'text-emerald-700' : 'text-rose-700'}>
          Oggi: {gap >= 0 ? '' : '−'}
          {Math.abs(gap).toLocaleString('it-IT', { maximumFractionDigits: 1 })} punti ({gap >= 1.5 ? 'R1 regge' : 'R1 passerebbe ad avviso'}).
        </b>
      ) : (
        <span>Scegli «R1» nel filtro per vedere il confronto.</span>
      )}
    </p>
  )
}

/** Quanto vale ogni regola (modifica 11): dentro le regole, eccezioni, tolte dalle regole sulla carta. */
function RuleValuePanel({ value, rule, alert, onRule, onAlert }: { value: RuleValue; rule: string; alert: string; onRule: (v: string) => void; onAlert: (v: string) => void }) {
  const tone: Record<string, string> = {
    dentro: 'bg-emerald-50 text-emerald-800',
    eccezioni: 'bg-rose-50 text-rose-800',
    tolte: 'bg-slate-100 text-slate-700',
    copertura: 'bg-sky-50 text-sky-800',
    perimetro: 'bg-slate-100 text-slate-500',
    oltre_soglia: 'bg-amber-50 text-amber-800',
    ipotesi_2: 'bg-amber-50 text-amber-800',
    dati_da_verificare: 'bg-amber-50 text-amber-800',
  }
  // ritocchi del 17/12/2026 (ritocco 3): riga «con dati da verificare» (giocate salvate dal 18/12)
  const rows = [...value.groups, value.hypothesis, ...(value.advice_row ? [value.advice_row] : []), ...(value.data_row ? [value.data_row] : [])]
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className={todaySectionTitle}>Quanto vale ogni regola</h3>
        <div className="flex flex-wrap gap-2">
          <select className="rounded-lg border border-slate-300 px-2 py-1 text-[13px]" value={rule} onChange={(e) => onRule(e.target.value)} aria-label="Filtro per regola">
            <option value="">Tutte le regole</option>
            {value.rule_filters.map((r) => (
              <option key={r} value={r}>
                {r === 'sito' ? 'regole del sito' : r}
              </option>
            ))}
          </select>
          <select className="rounded-lg border border-slate-300 px-2 py-1 text-[13px]" value={alert} onChange={(e) => onAlert(e.target.value)} aria-label="Filtro per avviso">
            <option value="">Tutti gli avvisi</option>
            {Object.entries(value.alert_filters).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <table className="mt-2 w-full max-w-2xl text-[13px] tabular-nums">
        <thead>
          <tr className="border-b border-slate-200 text-[12px] text-slate-500">
            <th className="py-1 text-left font-medium">Gruppo · nel periodo scelto</th>
            <th className="py-1 text-right font-medium">Giocate</th>
            <th className="py-1 text-right font-medium">Vinte</th>
            <th className="py-1 text-right font-medium">Perse</th>
            <th className="py-1 text-right font-medium">In corso</th>
            <th className="py-1 text-right font-medium">Unità</th>
            <th className="py-1 text-right font-medium">ROI</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => (
            <tr key={g.key} className="border-b border-slate-100">
              <td className="py-1.5">
                <span className={`rounded-md px-1.5 py-0.5 text-[12px] font-medium ${tone[g.key] ?? ''}`}>{g.label}</span>
              </td>
              <td className="py-1.5 text-right">{g.entries}</td>
              <td className="py-1.5 text-right">{g.won}</td>
              <td className="py-1.5 text-right">{g.lost}</td>
              <td className="py-1.5 text-right text-slate-500">{g.open ?? g.entries - g.settled}</td>
              <td className={`py-1.5 text-right font-semibold ${g.units > 0 ? 'text-emerald-700' : g.units < 0 ? 'text-rose-700' : ''}`}>{signedNum(g.settled ? g.units : null, ' u')}</td>
              <td className="py-1.5 text-right">{signedNum(roiOf(g), '%')}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <R1Verdict value={value} />
      {value.exception_rows?.length ? (
        // correttivi del 04/12/2026 (prompt 11): una riga per ogni codice di blocco, con il CLV
        <table className="mt-3 w-full max-w-2xl text-[13px] tabular-nums" data-testid="eccezioni-per-codice">
          <thead>
            <tr className="border-b border-slate-200 text-[12px] text-slate-500">
              <th className="py-1 text-left font-medium">Eccezioni per motivo di blocco</th>
              <th className="py-1 text-right font-medium">Giocate</th>
              <th className="py-1 text-right font-medium">Vinte</th>
              <th className="py-1 text-right font-medium">Perse</th>
              <th className="py-1 text-right font-medium">Unità</th>
              <th className="py-1 text-right font-medium">CLV</th>
            </tr>
          </thead>
          <tbody>
            {value.exception_rows.map((g) => (
              <tr key={g.key} className={`border-b border-slate-100 ${g.entries ? '' : 'text-slate-400'}`}>
                <td className="py-1.5">
                  <span className="rounded-md bg-rose-50 px-1.5 py-0.5 text-[12px] font-medium text-rose-800">{g.label}</span>
                </td>
                <td className="py-1.5 text-right">{g.entries}</td>
                <td className="py-1.5 text-right">{g.won}</td>
                <td className="py-1.5 text-right">{g.lost}</td>
                <td className={`py-1.5 text-right font-semibold ${g.units > 0 ? 'text-emerald-700' : g.units < 0 ? 'text-rose-700' : ''}`}>{signedNum(g.settled ? g.units : null, ' u')}</td>
                <td className="py-1.5 text-right">{signedNum(g.clv_avg_pct ?? null, '%')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {value.alert_rows?.length ? (
        <table className="mt-3 w-full max-w-2xl text-[13px] tabular-nums">
          <thead>
            <tr className="border-b border-slate-200 text-[12px] text-slate-500">
              <th className="py-1 text-left font-medium">Giocate con l&apos;avviso P27</th>
              <th className="py-1 text-right font-medium">Giocate</th>
              <th className="py-1 text-right font-medium">Vinte</th>
              <th className="py-1 text-right font-medium">Perse</th>
              <th className="py-1 text-right font-medium">Unità</th>
              <th className="py-1 text-right font-medium">ROI</th>
            </tr>
          </thead>
          <tbody>
            {value.alert_rows.map((g) => (
              <tr key={g.key} className="border-b border-slate-100">
                <td className="py-1.5">
                  <span className="rounded-md bg-amber-50 px-1.5 py-0.5 text-[12px] font-medium text-amber-800">{g.label}</span>
                </td>
                <td className="py-1.5 text-right">{g.entries}</td>
                <td className="py-1.5 text-right">{g.won}</td>
                <td className="py-1.5 text-right">{g.lost}</td>
                <td className={`py-1.5 text-right font-semibold ${g.units > 0 ? 'text-emerald-700' : g.units < 0 ? 'text-rose-700' : ''}`}>{signedNum(g.settled ? g.units : null, ' u')}</td>
                <td className="py-1.5 text-right">{signedNum(roiOf(g), '%')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {value.hypothesis_verdict ? (
        <p className="mt-1.5 rounded-md bg-amber-50 px-2 py-1 text-[12px] text-amber-900">
          {/* 06/12/2026 (correzioni, punto 3): la nota dice il suo periodo (dal 26/11 a oggi, tutte le date), la tabella sopra
              quello scelto; chiuse = solo giocate con esito, le in corso a parte */}
          Ipotesi 2 · verdetto <b>dal 26/11/2026 a oggi, tutte le date</b> (la tabella sopra segue il periodo scelto):{' '}
          <b>
            {value.hypothesis_verdict.settled} su {value.hypothesis_verdict.target}
          </b>{' '}
          chiuse
          {value.hypothesis_verdict.settled
            ? ` (${value.hypothesis_verdict.won} vinte, ${value.hypothesis_verdict.lost} perse, ${signedNum(value.hypothesis_verdict.units, ' u')})`
            : ''}
          {value.hypothesis_verdict.open ? `, ${value.hypothesis_verdict.open} in corso` : ''}. Lo storico non conta.
        </p>
      ) : null}
      <p className="mt-1.5 text-[12px] text-slate-500">
        «Tolte dalle regole»: i segni bloccati che l&apos;analista ha scelto e non ha registrato come eccezione, salvati senza puntata con il loro esito. Se
        restano in perdita, la regola sta lavorando. Giudizio dopo 50 giocate, e anche dopo si continua a contare. Il filtro per regola vale per eccezioni e
        tolte; il filtro per avviso per tutti i gruppi (avvisi salvati dal 26/11/2026). «Copertura»: giocata fuori regola su un segno più largo nella stessa
        direzione (Under 2,5 → 3,5, Under 1,5 → 2,5, Under 0,5 PT → 1,5 PT, 1 → 1X, 2 → X2, X → 1X o X2), solo quando l&apos;unico motivo fuori regola è
        la quota del segno più largo e il segno stretto era dentro tutte le regole (fascia, book ≥ quota Cecchino, niente Under in squilibrio): non entra
        nelle eccezioni. «Fuori perimetro»: campionati non ammessi, a parte e mai «dentro». Le eccezioni non sono mai «dentro»: sotto, una riga per ogni
        motivo di blocco (una giocata con due motivi conta in tutte e due). «Oltre la soglia consigliata»: solo informazione, quelle giocate restano anche
        nel loro gruppo.
      </p>
    </section>
  )
}

const REPORT_KINDS: { key: ReportKind; label: string }[] = [
  { key: 'pre', label: 'Solo pre-gara' },
  { key: 'live', label: 'Solo live' },
  { key: 'tutte', label: 'Tutte' },
]

function ReportKindBar({ kind, onKind, live }: { kind: ReportKind; onKind: (k: ReportKind) => void; live?: JournalReport['live'] }) {
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="report-filtro-live">
      <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5" role="group" aria-label="Giocate pre-gara o live">
        {REPORT_KINDS.map((k) => (
          <button
            key={k.key}
            type="button"
            aria-pressed={kind === k.key}
            onClick={() => onKind(k.key)}
            className={`min-h-9 rounded-md px-3 text-[13px] font-medium ${kind === k.key ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-50'}`}
          >
            {k.label}
          </button>
        ))}
      </div>
      {live && (live.to_verify || live.annulled) ? (
        <span className="text-[13px] text-slate-500">
          Fuori dal Report: {live.to_verify ? `${live.to_verify} live da verificare` : ''}
          {live.to_verify && live.annulled ? ' · ' : ''}
          {live.annulled ? `${live.annulled} live annullate` : ''}
        </span>
      ) : null}
    </div>
  )
}

function ReportTab({ filters }: { filters: Filters }) {
  const [report, setReport] = useState<JournalReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rule, setRule] = useState('')
  const [alert, setAlert] = useState('')
  // 06/12/2026 (correzioni, punto 10): solo pre-gara / solo live / tutte
  const [kind, setKind] = useState<ReportKind>('tutte')
  useEffect(() => {
    let alive = true
    getJournalReport({ ...filters, rule: rule || null, alert: alert || null, kind }).then(
      (r) => alive && setReport(r),
      (e: unknown) => alive && setError(errorText(e)),
    )
    return () => {
      alive = false
    }
  }, [filters, rule, alert, kind])

  if (error) return <p className="text-sm text-rose-700">{error}</p>
  if (!report) return <p className="text-sm text-slate-500">Calcolo i report…</p>
  const t = report.total
  const kindBar = <ReportKindBar kind={kind} onKind={setKind} live={report.live} />
  if (!t.entries)
    return (
      <div className="space-y-5">
        <DataHealthBox />
        {kindBar}
        <div className={`${todayCard} ${todayCardPadding} text-sm text-slate-600`}>Nessuna giocata nel periodo.</div>
      </div>
    )

  // 03/12/2026 (prompt 17): senza puntate in euro le colonne in euro si nascondono
  const euro = t.staked > 0
  const months = [...new Set(report.month_groups.map((r) => r.month))].sort().reverse()
  return (
    <div className="space-y-5">
      <DataHealthBox />
      {kindBar}
      <AnalystThermometer t={t} />
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        <Tile label="Giocate" value={String(t.entries)} sub={`${t.settled} chiuse`} />
        <Tile label="Resa" value={pct(t.win_pct)} sub={`pareggio ${pct(t.breakeven_pct)}`} />
        <Tile label="Quota media" value={dec2(t.avg_quota)} />
        {/* ritocchi del 17/12/2026 (ritocco 4): nomi più chiari, sotto il valore in unità */}
        <Tile label="Resa a puntata fissa" value={pct(t.roi_units_pct)} tone={t.profit_units > 0 ? 'pos' : t.profit_units < 0 ? 'neg' : undefined} sub={unitsText(t.profit_units)} />
        {euro ? (
          <>
            <Tile label="Profitto" value={money(t.profit)} tone={t.profit > 0 ? 'pos' : t.profit < 0 ? 'neg' : undefined} />
            <Tile label="Resa sulle puntate vere" value={pct(t.roi_pct)} />
            <Tile label="Puntato" value={formatEuro(t.staked)} />
            <Tile label="Guadagno orario" value={t.profit_per_hour !== null ? money(t.profit_per_hour) : '—'} />
          </>
        ) : (
          <Tile label="Euro" value="imposta la puntata" sub="profitto, puntato e €/ora compaiono quando le giocate hanno la puntata in euro" />
        )}
        <Tile label="Ore di analisi" value={dec1(t.hours)} />
      </div>

      {/* modifica 10 (24/11/2026): le due formule del CLV una accanto all'altra, con media e giocate positive */}
      <ClvTwoColumns t={t} />
      {report.market_bands ? <MarketBandsSection bands={report.market_bands} /> : null}
      {report.rule_value ? <RuleValuePanel value={report.rule_value} rule={rule} alert={alert} onRule={setRule} onAlert={setAlert} /> : null}

      <OddsMovesReport />

      <ReportTable
        title="Report segni"
        subtitle="Come il foglio REPORT SEGNI: analisi prese e sbagliate per tipo di giocata, mese per mese."
        rows={months.flatMap((m) => report.month_groups.filter((r) => r.month === m).map((r) => ({ key: `${m}-${r.group}`, first: monthLabel(m), second: r.group, row: r })))}
        firstLabel="Mese"
        secondLabel="Tipo"
      />
      <ReportTable
        title="Gestione cassa per mese"
        subtitle="Come il foglio GESTIONE CASSA: vinte, perse, tempo, guadagno orario e rendimento."
        rows={report.months.map((r) => ({ key: r.month, first: monthLabel(r.month), row: r }))}
        firstLabel="Mese"
        showMoney={euro}
      />
      <ReportTable
        title="Analista contro tool"
        subtitle="Resa reale delle giocate scelte contro la probabilità che il tool dava a quelle stesse giocate, per pagina di origine. Differenza = resa − probabilità del tool."
        rows={report.sources.map((r) => ({ key: r.source, first: r.label, row: r }))}
        firstLabel="Origine"
        showTool
      />
      <ProbBandsTable bands={report.prob_bands ?? []} />
      <ReportTable
        title="Per pronostico"
        rows={report.markets.map((r) => ({ key: r.market_key, first: commaLabel(r.label), second: r.group ?? '', row: r }))}
        firstLabel="Pronostico"
        secondLabel="Tipo"
        showMoney={euro}
      />
      <ReportTable
        title="Scheda pronostico (giocate fino al 26/11/2026)"
        subtitle="Per ogni voce della vecchia checklist: come sono andate le giocate quando l'hai segnata favorevole, neutra o contraria."
        rows={report.checklist.map((r) => ({ key: `${r.key}-${r.value}`, first: r.label, second: CHECKLIST_LABELS[r.value], row: r }))}
        firstLabel="Voce"
        secondLabel="Valutazione"
      />
      <ReportTable
        title="Dentro e fuori dalle regole"
        subtitle="Stesso conto del riquadro «Quanto vale ogni regola»: «dentro» senza eccezioni né campionati fuori perimetro (le eccezioni qui comprendono la copertura e le giocate «fuori regola» di prima del 26/11). Le giocate LIVE stanno in righe a parte, mai mescolate al pre-gara (CLV n.d. live)."
        rows={(report.rules ?? []).map((r) => ({ key: r.key, first: r.key === 'fuori' ? 'Eccezioni (fuori regola)' : r.label, row: r }))}
        firstLabel="Giocate"
        showMoney={euro}
      />
      <ReportTable
        title="Errori ricorrenti"
        subtitle="Motivi visti dal tool (quota, squilibrio, checklist) e scelti nelle revisioni: quante giocate, quante perse e quanto sono costate."
        rows={(report.errors ?? []).map((r) => ({ key: r.code, first: commaLabel(r.label), row: r }))}
        firstLabel="Motivo"
        showMoney={euro}
      />
      <ReportTable
        title="Giocate sotto 1,45"
        subtitle="Per mese e analista: le giocate a quota sotto 1,45 (etichetta rossa «SOTTO 1,45») contro quelle da 1,45 in su. Profitto in euro con la puntata della progressione, se la giocata è in progressione."
        rows={(report.quota_145 ?? []).map((r) => ({ key: `${r.month}-${r.user_id}-${r.band}`, first: `${monthLabel(r.month)} · ${r.user_name ?? 'analista'}`, second: r.label, row: r }))}
        firstLabel="Mese · analista"
        secondLabel="Quota"
        showMoney={euro}
      />
      <DoppieReport rows={report.doppie ?? []} />
      <PaperSegniReport rows={report.segni_prova ?? []} />
      <SharedReport rows={report.shared ?? []} />
      <BookCompareTable rows={report.book_compare ?? []} />
      <NewsReportTable rows={report.news ?? []} euro={euro} />
      <SegniOutOfRuleTable rows={report.segni_out_of_rule ?? []} />
    </div>
  )
}

function dec1(v: number | null | undefined): string {
  return v == null ? '—' : v.toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
}

function dec2(v: number | null | undefined): string {
  return v == null ? '—' : v.toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function points(v: number): string {
  const t = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${t} punti`
}

/** Termometro dell'analista (03/12/2026, prompt 14): resa contro pareggio, vinte contro attese, prezzo preso. */
function AnalystThermometer({ t }: { t: ReportRow }) {
  const margin = t.win_pct != null && t.breakeven_pct != null ? t.win_pct - t.breakeven_pct : null
  const expDiff = t.expected_wins != null && t.won_with_closing != null ? t.won_with_closing - t.expected_wins : null
  const tone = (v: number | null) => (v == null ? 'text-slate-500' : v > 0 ? 'text-emerald-700' : v < 0 ? 'text-rose-700' : 'text-slate-700')
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <h3 className={todaySectionTitle}>Termometro dell&apos;analista · {t.settled} giocate chiuse</h3>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 px-3 py-2">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Resa contro quota di pareggio</p>
          <p className={`text-[20px] font-semibold tabular-nums ${tone(margin)}`}>
            {pct(t.win_pct)} <span className="text-[13px] text-slate-500">vs {pct(t.breakeven_pct)}</span>
          </p>
          <p className="text-[12px] text-slate-500">
            quota media {dec2(t.avg_quota)}: per pareggiare serve vincere il {pct(t.breakeven_pct)}. Margine {margin == null ? 'n.d.' : points(margin)}.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 px-3 py-2">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Vinte contro attese dal mercato</p>
          <p className={`text-[20px] font-semibold tabular-nums ${tone(expDiff)}`}>
            {t.expected_n ? `${t.won_with_closing}` : 'n.d.'} <span className="text-[13px] text-slate-500">vs {t.expected_wins == null ? 'n.d.' : dec1(t.expected_wins)} attese</span>
          </p>
          <p className="text-[12px] text-slate-500">
            Somma delle probabilità di chiusura senza margine delle {t.expected_n ?? 0} giocate chiuse con la chiusura letta. Sopra = vedi più del mercato; sotto =
            fortuna o niente vantaggio.
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 px-3 py-2">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Prezzo preso</p>
          <p className={`text-[20px] font-semibold tabular-nums ${tone(t.clv_avg_pct ?? null)}`}>{t.clv_avg_pct == null ? 'n.d.' : `${t.clv_avg_pct > 0 ? '+' : ''}${pct(t.clv_avg_pct)}`}</p>
          <p className="text-[12px] text-slate-500">
            Valore contro la chiusura senza margine (media); positive {pct(t.clv_pos_pct ?? null)}. Con la quota ferma vale circa −5%, cioè il margine del book.
          </p>
        </div>
      </div>
      {/* ritocchi del 17/12/2026 (ritocco 4): riga fissa */}
      <p className="mt-2 text-[13px] font-medium text-slate-700">
        Il vantaggio si giudica con le vinte contro le attese e con il CLV, non con la percentuale di vinte.
      </p>
    </section>
  )
}

/** Per mercato e fascia di quota (ritocchi del 17/12/2026, ritocco 2): A = giocate degli analisti, B = tutta la tabella
 *  del Diario (il mercato). Due metri diversi, mai mescolati. */
function MarketBandsSection({ bands }: { bands: MarketBands }) {
  const b = bands.b
  return (
    <section className={`${todayCard} ${todayCardPadding}`} data-testid="mercato-fascia">
      <h3 className={todaySectionTitle}>Per mercato e fascia di quota</h3>
      <p className="mt-0.5 text-[13px] text-slate-500">Cumulative: tutto il periodo scelto nei filtri («Tutto» se non ne scegli uno).</p>
      <h4 className="mt-3 text-[14px] font-semibold text-slate-800">Tabella A · Giocate degli analisti</h4>
      <p className="text-[12px] text-slate-500">
        Stesse giocate del termometro: {bands.a.total} chiuse (nulle e aperte escluse). Resa a puntata fissa alla quota presa; attese = somma delle
        probabilità di chiusura senza margine.
      </p>
      <MarketBandTable rows={bands.a.rows} countLabel="Giocate" />
      <h4 className="mt-4 text-[14px] font-semibold text-slate-800">Tabella B · Tutta la tabella del Diario (il mercato, quota del mattino)</h4>
      <p className="text-[12px] text-slate-500">
        Tutti i segni di tutte le gare finite{b.from && b.to ? ` dal ${ddmmyy(b.from)} al ${ddmmyy(b.to)}` : ''}, giocati o no: {b.total.toLocaleString('it-IT')} segni.{' '}
        {b.clv_from ? `CLV e vinte attese dal ${ddmmyy(b.clv_from)} (da quel giorno si legge la chiusura di tutte le gare).` : 'CLV e vinte attese: n.d. finché non c\'è la chiusura di tutte le gare (letta dal 18/12/2026).'}
      </p>
      <MarketBandTable rows={b.rows} countLabel="Segni" />
      <p className="mt-2 text-[13px] italic text-slate-600">Se una riga perde anche nella Tabella B, il problema è il segno, non l&apos;analista.</p>
    </section>
  )
}

function ddmmyy(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  return `${d}/${m}/${y}`
}

function signedPct1(v: number | null): string {
  if (v == null) return 'n.d.'
  const n = v * 100
  const t = Math.abs(n).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return n > 0.04 ? `+${t}%` : n < -0.04 ? `−${t}%` : `${t}%`
}

function signedInt(v: number): string {
  const n = Math.round(v * 100)
  return n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0'
}

function MarketBandTable({ rows, countLabel }: { rows: MarketBandRow[]; countLabel: string }) {
  if (!rows.length) return <p className="mt-1 text-[13px] text-slate-500">Nessun dato nel periodo.</p>
  const tone = (v: number | null) => (v != null && v < 0 ? 'text-rose-700' : 'text-slate-800')
  return (
    <div className="mt-1.5 overflow-x-auto overscroll-x-contain">
      <table className="w-full min-w-[640px] text-[13px] tabular-nums">
        <thead>
          <tr className="border-b border-slate-200 text-[12px] text-slate-500">
            <th className="py-1 pr-2 text-left font-medium">Gruppo</th>
            <th className="py-1 pr-2 text-left font-medium">Fascia quota</th>
            <th className="py-1 pr-2 text-right font-medium">{countLabel}</th>
            <th className="py-1 pr-2 text-right font-medium">Vinte</th>
            <th className="py-1 pr-2 text-right font-medium" title="Vinte attese dalla chiusura senza margine (solo le giocate con la chiusura letta)">Attese</th>
            <th className="py-1 pr-2 text-right font-medium" title="Resa a puntata fissa">Resa</th>
            <th className="py-1 pr-2 text-right font-medium" title="Quota × probabilità di chiusura senza margine − 1 (media)">CLV</th>
            <th className="py-1 pr-2 text-left font-medium" title="Intervallo al 95% della resa">IC 95%</th>
            <th className="py-1 text-left font-medium" />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={`${r.group}-${r.band}`} className="border-b border-slate-100">
              <td className="py-1.5 pr-2 text-slate-800">{r.group_label}</td>
              <td className="py-1.5 pr-2 text-slate-700">{r.band_label}</td>
              <td className="py-1.5 pr-2 text-right">{r.n.toLocaleString('it-IT')}</td>
              <td className="py-1.5 pr-2 text-right">{r.won.toLocaleString('it-IT')}</td>
              <td className="py-1.5 pr-2 text-right" title={r.clv_n ? `su ${r.clv_n} con la chiusura: vinte ${r.exp_won}` : undefined}>
                {r.expected == null ? 'n.d.' : r.expected.toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
              </td>
              <td className={`py-1.5 pr-2 text-right font-semibold ${tone(r.roi)}`}>{signedPct1(r.roi)}</td>
              <td className={`py-1.5 pr-2 text-right ${tone(r.clv)}`}>{signedPct1(r.clv)}</td>
              <td className="whitespace-nowrap py-1.5 pr-2 text-slate-600">{r.ci_low != null && r.ci_high != null ? `da ${signedInt(r.ci_low)} a ${signedInt(r.ci_high)}` : 'n.d.'}</td>
              <td className="whitespace-nowrap py-1.5 text-[12px] text-orange-700">{r.small ? 'campione piccolo' : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Resa reale per fascia della probabilità del tool (03/12/2026, prompt 18). */
function ProbBandsTable({ bands }: { bands: NonNullable<JournalReport['prob_bands']> }) {
  if (!bands.some((b) => b.settled)) return null
  return (
    <section className={`${todayCard} ${todayCardPadding}`}>
      <h3 className={todaySectionTitle}>Analista contro tool · per fascia di probabilità del tool</h3>
      <table className="mt-2 w-full max-w-xl text-[13px] tabular-nums">
        <thead>
          <tr className="border-b border-slate-200 text-[12px] text-slate-500">
            <th className="py-1 text-left font-medium">Probabilità del tool</th>
            <th className="py-1 text-right font-medium">Giocate</th>
            <th className="py-1 text-right font-medium">Resa reale</th>
            <th className="py-1 text-right font-medium">Probabilità corretta</th>
            <th className="py-1 text-right font-medium">Unità</th>
          </tr>
        </thead>
        <tbody>
          {bands.map((b) => (
            <tr key={b.band} className="border-b border-slate-100">
              <td className="py-1.5">{b.band === 'n.d.' ? 'n.d. (senza probabilità)' : `${b.band}%`}</td>
              <td className="py-1.5 text-right">
                {b.settled}
                {b.settled && b.settled < 30 ? <span className="ml-1 text-[11px] text-amber-700">campione piccolo</span> : null}
              </td>
              <td className="py-1.5 text-right">{pct(b.win_pct)}</td>
              <td className="py-1.5 text-right">{b.corrected_pct == null ? 'n.d.' : pct(b.corrected_pct)}</td>
              <td className={`py-1.5 text-right ${b.units > 0 ? 'text-emerald-700' : b.units < 0 ? 'text-rose-700' : ''}`}>{b.settled ? unitsText(b.units) : '—'}</td>
            </tr>
          ))}
          {/* correttivi del 04/12/2026 (prompt 6): con «sotto 60» e «n.d.» il totale torna alle giocate chiuse */}
          <tr className="font-semibold">
            <td className="py-1.5">Totale = giocate chiuse</td>
            <td className="py-1.5 text-right">{bands.reduce((n, b) => n + b.settled, 0)}</td>
            <td className="py-1.5 text-right" />
            <td className="py-1.5 text-right" />
            <td className="py-1.5 text-right">{unitsText(bands.reduce((n, b) => n + b.units, 0))}</td>
          </tr>
        </tbody>
      </table>
    </section>
  )
}

function monthLabel(m: string): string {
  const [y, mm] = m.split('-').map(Number)
  return new Date(y, mm - 1, 1).toLocaleDateString('it-IT', { month: 'long', year: 'numeric' })
}

const SMALL_SAMPLE = 30

// 16/12/2026 (Parte B): la notizia dell'ultima ora salvata con la giocata
function EntryNewsBox({ news }: { news: EntryNews }) {
  const s = news.search
  return (
    <div className="text-[13px] text-slate-700">
      <p>
        Notizia dell'ultima ora: <b className="text-slate-900">{news.label}</b>
        {news.text ? ` · ${news.text}` : ''}
      </p>
      {news.proposal ? (
        <p className="text-[12px] text-slate-500">
          Proposta del tool: {NEWS_ANSWERS.find((a) => a.key === news.proposal?.answer)?.label ?? news.proposal.answer}
          {news.proposal.text ? ` (${news.proposal.text})` : ''}
          {news.changed ? ' · cambiata dall\'analista' : ' · confermata'}
        </p>
      ) : (
        <p className="text-[12px] text-slate-500">Salvata senza «Cerca notizie».</p>
      )}
      {news.quota_save != null ? (
        <p className="text-[12px] text-slate-500">
          Quota al salvataggio {news.quota_save.toFixed(2).replace('.', ',')}
          {news.quota_save_source === 'mattino' ? ' (del mattino)' : ' (Bet365)'}
        </p>
      ) : null}
      {s ? (
        <p className="text-[12px] text-slate-500">
          Ricerca delle {hhmmRome(s.at)}
          {s.quota != null ? ` · quota ${s.quota.toFixed(2).replace('.', ',')}${s.quota_source === 'mattino' ? ' (del mattino)' : ' (Bet365)'}` : ''} · formazioni uscite:{' '}
          {s.lineups_out ? 'sì' : 'no'} · {news.version}
        </p>
      ) : null}
    </div>
  )
}

// 20/12/2026: X e X PT nella progressione del mese dopo la regola del 17/12: restano (soldi giocati), segnate
/** Tabelle semplici del 30/12/2026: titolo, spiegazione, colonne; la prima colonna a sinistra. */
function PlainTable({ title, subtitle, cols, rows }: { title: string; subtitle: string; cols: string[]; rows: { key: string; cells: string[] }[] }) {
  if (!rows.length) return null
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>{title}</h2>
        <p className={todaySectionSubtitle}>{subtitle}</p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              {cols.map((c, i) => (
                <th key={c} className={`px-3 py-2 font-medium ${i ? 'text-right' : 'text-left'}`}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.key}>
                {r.cells.map((v, i) => (
                  <td key={i} className={`whitespace-nowrap px-3 py-2 ${i ? 'text-right tabular-nums' : 'text-left text-slate-900'}`}>
                    {v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function DoppieReport({ rows }: { rows: ComboReportRow[] }) {
  return (
    <PlainTable
      title="Doppie"
      subtitle="Per mese e analista: le doppie della progressione contro quante dovevano vincere secondo la quota di chiusura delle due gare. Quelle sulla carta si contano solo nell'ultima colonna."
      cols={['Mese · analista', 'Giocate', 'Vinte', 'Attese', 'Puntato', 'Profitto', 'CLV medio', 'Sulla carta']}
      rows={rows.map((r) => ({
        key: `${r.month}-${r.user_id}`,
        cells: [
          `${monthLabel(r.month)} · ${r.user_name ?? 'analista'}`,
          `${r.played} (${r.closed} chiuse)`,
          String(r.won),
          r.expected_wins == null ? 'n.d.' : `${dec1(r.expected_wins)} su ${r.expected_n}`,
          formatEuro(r.staked),
          money(r.profit),
          r.clv_avg_pct == null ? 'n.d.' : `${pct(r.clv_avg_pct)} (${r.clv_n})`,
          String(r.paper),
        ],
      }))}
    />
  )
}

function PaperSegniReport({ rows }: { rows: PaperSegniRow[] }) {
  return (
    <PlainTable
      title="Segni X e X PT in PROVA"
      subtitle="Puntate sulla cassa di prova, senza euro veri: non entrano nel profitto né nel puntato qui sopra."
      cols={['Mese · analista', 'Segno', 'Giocate', 'Vinte', 'Resa', 'Puntato (prova)', 'Profitto (prova)']}
      rows={rows.map((r) => ({
        key: `${r.month}-${r.user_id}-${r.kind}`,
        cells: [`${monthLabel(r.month)} · ${r.user_name ?? 'analista'}`, r.label, `${r.played} (${r.closed} chiuse)`, String(r.won), pct(r.win_pct), formatEuro(r.staked), money(r.profit)],
      }))}
    />
  )
}

function SharedReport({ rows }: { rows: SharedRow[] }) {
  return (
    <PlainTable
      title="Gare in comune"
      subtitle="Stessa gara giocata da più analisti, mese per mese: quando si perde, si perde due volte."
      cols={['Mese', 'Gare', 'Ancora aperte', 'Perse da tutti', 'Vinte da tutti', 'Profitto']}
      rows={rows.map((r) => ({ key: r.month, cells: [monthLabel(r.month), String(r.games), String(r.open), String(r.all_lost), String(r.all_won), money(r.profit)] }))}
    />
  )
}

function SegniOutOfRuleTable({ rows }: { rows: SegniOutOfRuleRow[] }) {
  if (!rows.length) return null
  const money = (v: string | null) => (v == null ? '—' : `${Number(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`)
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>X e X PT fuori regola</h2>
        <p className={todaySectionSubtitle}>
          Giocate X o X PT messe nella progressione del mese dopo la regola del 17/12: restano dove sono perché i soldi sono stati giocati davvero.
        </p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">Data · analista</th>
              <th className="px-3 py-2 text-left font-medium">Gara</th>
              <th className="px-3 py-2 text-right font-medium">Quota</th>
              <th className="px-3 py-2 text-right font-medium">Puntata</th>
              <th className="px-4 py-2 text-right font-medium">Profitto</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.entry_id}>
                <td className="px-4 py-2 text-slate-700">
                  {r.match_date ? r.match_date.split('-').reverse().slice(0, 2).join('/') : '—'} · {r.user_name ?? '—'}
                </td>
                <td className="px-3 py-2 text-slate-900">
                  {r.game} · {r.market_label}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{Number(r.quota).toFixed(2).replace('.', ',')}</td>
                <td className="px-3 py-2 text-right tabular-nums">{money(r.stake)}</td>
                <td className="px-4 py-2 text-right tabular-nums">{money(r.profit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function hhmmRome(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }) : 'n.d.'
}

// 16/12/2026 (Parte B): conto mensile per risposta, per analista e per tutti insieme
function NewsReportTable({ rows, euro }: { rows: NewsReportRow[]; euro: boolean }) {
  if (!rows.length) return null
  const signed = (v: number | null | undefined, digits = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(digits).replace('.', ',')}%`)
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>Notizia dell'ultima ora</h2>
        <p className={todaySectionSubtitle}>
          Per ogni risposta: giocate, vinte contro attese dalla chiusura senza margine, resa, CLV e quota riletta al salvataggio contro la chiusura (se
          è sopra zero, la notizia non era ancora nel prezzo; per le giocate prima del 20/12 vale la quota al clic di «Cerca notizie»). Non conta quante
          vincono: conta il prezzo.
        </p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">Mese · analista</th>
              <th className="px-3 py-2 text-left font-medium">Risposta</th>
              <th className="px-3 py-2 text-right font-medium">Giocate</th>
              <th className="px-3 py-2 text-right font-medium">Quota media</th>
              <th className="px-3 py-2 text-right font-medium">Vinte / attese</th>
              {euro ? <th className="px-3 py-2 text-right font-medium">Resa €</th> : null}
              <th className="px-3 py-2 text-right font-medium">Resa %</th>
              <th className="px-3 py-2 text-right font-medium">CLV medio</th>
              <th className="px-4 py-2 text-right font-medium">Quota al salvataggio / chiusura</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={`${r.month}-${r.user_id ?? 0}-${r.answer}`} className={r.user_id == null ? 'bg-slate-50/60' : undefined}>
                <td className="px-4 py-2 text-slate-800">
                  {monthLabel(r.month)} · {r.user_name ?? 'analista'}
                </td>
                <td className="px-3 py-2 text-slate-600">
                  {r.label}
                  {r.entries && r.small_sample ? <span className="ml-1.5 text-[11px] text-amber-700">campione piccolo</span> : null}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{r.entries}</td>
                <td className="px-3 py-2 text-right tabular-nums">{dec2(r.avg_quota)}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {r.won}
                  {r.expected_wins != null ? ` / ${r.expected_wins.toFixed(1).replace('.', ',')}` : ''}
                </td>
                {euro ? <td className={`px-3 py-2 text-right tabular-nums ${r.profit > 0 ? 'text-emerald-700' : r.profit < 0 ? 'text-rose-700' : ''}`}>{r.settled ? money(r.profit) : '—'}</td> : null}
                <td className="px-3 py-2 text-right tabular-nums">{signed(euro ? r.roi_pct : r.roi_units_pct)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{signed(r.clv_avg_pct)}</td>
                <td className="px-4 py-2 text-right tabular-nums">
                  {signed(r.click_vs_closing_pct, 2)}
                  {r.click_n ? <span className="text-[11px] text-slate-400"> ({r.click_n})</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

// 17/12/2026 (risposta 4 di Giovanni): quota presa contro quota Bet365 letta dal tool, per mese, analista e book
function BookCompareTable({ rows }: { rows: BookCompareRow[] }) {
  if (!rows.length) return null
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>Quota presa contro Bet365</h2>
        <p className={todaySectionSubtitle}>
          Per ogni book scritto nella giocata: di quanto la quota presa è sopra o sotto la quota Bet365 letta dal tool. Con il book Bet365 la differenza dovrebbe
          stare vicino a zero.
        </p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">Mese · analista</th>
              <th className="px-3 py-2 text-left font-medium">Book</th>
              <th className="px-3 py-2 text-right font-medium">Giocate</th>
              <th className="px-3 py-2 text-right font-medium">Con quota del tool</th>
              <th className="px-3 py-2 text-right font-medium">Differenza media</th>
              <th className="px-4 py-2 text-right font-medium">Quota presa migliore</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={`${r.month}-${r.user_id}-${r.bookmaker}`}>
                <td className="px-4 py-2 text-slate-800">
                  {monthLabel(r.month)} · {r.user_name ?? 'analista'}
                </td>
                <td className="px-3 py-2 text-slate-600">{r.bookmaker}</td>
                <td className="px-3 py-2 text-right tabular-nums">{r.entries}</td>
                <td className="px-3 py-2 text-right tabular-nums">{r.with_tool}</td>
                <td className={`px-3 py-2 text-right tabular-nums ${r.avg_diff_pct == null ? '' : r.avg_diff_pct >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                  {r.avg_diff_pct == null ? '—' : `${r.avg_diff_pct > 0 ? '+' : ''}${r.avg_diff_pct.toFixed(2).replace('.', ',')}%`}
                </td>
                <td className="px-4 py-2 text-right tabular-nums">{pct(r.better_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function ReportTable({
  title,
  subtitle,
  rows,
  firstLabel,
  secondLabel,
  showMoney,
  showTool,
}: {
  title: string
  subtitle?: string
  rows: { key: string; first: string; second?: string; row: ReportRow }[]
  firstLabel: string
  secondLabel?: string
  showMoney?: boolean
  showTool?: boolean
}) {
  if (!rows.length) return null
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>{title}</h2>
        {subtitle ? <p className={todaySectionSubtitle}>{subtitle}</p> : null}
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">{firstLabel}</th>
              {secondLabel ? <th className="px-3 py-2 text-left font-medium">{secondLabel}</th> : null}
              <th className="px-3 py-2 text-right font-medium">Prese</th>
              <th className="px-3 py-2 text-right font-medium">Sbagliate</th>
              <th className="px-3 py-2 text-right font-medium">Resa</th>
              <th className="px-3 py-2 text-right font-medium" title="1 ÷ quota media: la resa che serve per andare in pari">
                Pareggio
              </th>
              <th className="px-3 py-2 text-right font-medium">Quota media</th>
              {showTool ? (
                <>
                  <th className="px-3 py-2 text-right font-medium">Prob. tool</th>
                  <th className="px-3 py-2 text-right font-medium">Differenza</th>
                </>
              ) : null}
              <th className="px-3 py-2 text-right font-medium">Resa a puntata fissa</th>
              {showMoney ? (
                <>
                  <th className="px-3 py-2 text-right font-medium">Profitto</th>
                  <th className="px-3 py-2 text-right font-medium">Resa sulle puntate vere</th>
                  <th className="px-3 py-2 text-right font-medium">Ore</th>
                  <th className="px-4 py-2 text-right font-medium">€/ora</th>
                </>
              ) : null}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map(({ key, first, second, row }) => {
              const above = row.win_pct != null && row.breakeven_pct != null ? row.win_pct > row.breakeven_pct : null
              const diff = row.win_pct != null && row.tool_prob_pct != null ? row.win_pct - row.tool_prob_pct : null
              return (
                <tr key={key}>
                  <td className="px-4 py-2 capitalize text-slate-800">
                    {first}
                    {row.settled && row.settled < SMALL_SAMPLE ? <span className="ml-1.5 text-[11px] normal-case text-amber-700">campione piccolo</span> : null}
                  </td>
                  {secondLabel ? <td className="px-3 py-2 text-slate-600">{second}</td> : null}
                  <td className="px-3 py-2 text-right tabular-nums">{row.won}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{row.lost}</td>
                  <td className={`px-3 py-2 text-right font-semibold tabular-nums ${above == null ? '' : above ? 'text-emerald-700' : 'text-rose-700'}`}>{pct(row.win_pct)}</td>
                  <td className="px-3 py-2 text-right tabular-nums text-slate-500">{pct(row.breakeven_pct)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{dec2(row.avg_quota)}</td>
                  {showTool ? (
                    <>
                      <td className="px-3 py-2 text-right tabular-nums">{pct(row.tool_prob_pct)}</td>
                      <td className={`px-3 py-2 text-right tabular-nums ${diff == null ? '' : diff >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>{diff == null ? '—' : points(diff)}</td>
                    </>
                  ) : null}
                  <td className={`px-3 py-2 text-right tabular-nums ${row.profit_units > 0 ? 'text-emerald-700' : row.profit_units < 0 ? 'text-rose-700' : ''}`}>
                    {row.settled ? (
                      <>
                        {pct(row.roi_units_pct)}
                        <span className="block text-[11px] text-slate-500">{unitsText(row.profit_units)}</span>
                      </>
                    ) : (
                      '—'
                    )}
                  </td>
                  {showMoney ? (
                    <>
                      <td className="px-3 py-2 text-right tabular-nums">{row.staked ? money(row.profit) : '—'}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{pct(row.roi_pct)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{dec1(row.hours)}</td>
                      <td className="px-4 py-2 text-right tabular-nums">{row.profit_per_hour !== null ? money(row.profit_per_hour) : '—'}</td>
                    </>
                  ) : null}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

// --- regole di acquisto (07/11/2026) --------------------------------------------------------------

function numText(v: number | undefined): string {
  return v === undefined ? '' : String(v).replace('.', ',')
}

function parseNum(text: string): number | undefined {
  const v = Number(text.replace(',', '.'))
  return text.trim() && Number.isFinite(v) && v > 0 ? v : undefined
}

type BlockDraft = {
  r1_block: boolean
  r1_pct: string
  r2_home_block: boolean
  r2_home_points_min: string
  r2_pt_block: boolean
  r2_pt_zero_min: string
  anomaly_pct: string
  advice_day: string
  advice_slot: string
}
const BLOCK_DEFAULTS: BlockDraft = {
  r1_block: true,
  r1_pct: '10',
  r2_home_block: false,
  r2_home_points_min: '4',
  r2_pt_block: true,
  r2_pt_zero_min: '3',
  anomaly_pct: '30',
  advice_day: '3',
  advice_slot: '2',
}

/** Quote minime e massime per segno (PDF di Giovanni): tutti le leggono, gli amministratori le cambiano. */
function RulesTab() {
  const [rules, setRules] = useState<BuyRules | null>(null)
  const [markets, setMarkets] = useState<MarketInfo[]>([])
  const [canEdit, setCanEdit] = useState(false)
  const [draft, setDraft] = useState<Record<string, Record<string, string>>>({})
  const [avoid, setAvoid] = useState<Record<string, boolean>>({})
  const [checklistMin, setChecklistMin] = useState('5')
  const [blocks, setBlocks] = useState<BlockDraft>(BLOCK_DEFAULTS)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const apply = useCallback((r: BuyRules) => {
    setRules(r)
    setChecklistMin(String(r.checklist_min))
    setBlocks({
      r1_block: r.r1_block ?? true,
      r1_pct: String(r.r1_pct ?? 10),
      r2_home_block: r.r2_home_block ?? false,
      r2_home_points_min: String(r.r2_home_points_min ?? 4),
      r2_pt_block: r.r2_pt_block ?? true,
      r2_pt_zero_min: String(r.r2_pt_zero_min ?? 3),
      anomaly_pct: String(r.anomaly_pct ?? 30),
      advice_day: String(r.advice_day ?? 3),
      advice_slot: String(r.advice_slot ?? 2),
    })
    const d: Record<string, Record<string, string>> = {}
    const a: Record<string, boolean> = {}
    for (const [key, rule] of Object.entries(r.markets)) {
      d[key] = { min: numText(rule.min), max: numText(rule.max), cecchino_mult: numText(rule.cecchino_mult) }
      a[key] = Boolean(rule.avoid)
    }
    setDraft(d)
    setAvoid(a)
  }, [])

  useEffect(() => {
    getBuyRules().then(
      (r) => {
        apply(r.rules)
        setMarkets(r.markets)
        setCanEdit(r.can_edit)
      },
      (e: unknown) => setError(errorText(e)),
    )
  }, [apply])

  const save = async () => {
    if (!rules) return
    const out: Record<string, MarketRule> = {}
    for (const m of markets) {
      const d = draft[m.key] ?? {}
      const rule: MarketRule = {}
      if (avoid[m.key]) rule.avoid = true
      const min = parseNum(d.min ?? '')
      const max = parseNum(d.max ?? '')
      const mult = parseNum(d.cecchino_mult ?? '')
      if (min !== undefined) rule.min = min
      if (max !== undefined) rule.max = max
      if (mult !== undefined) rule.cecchino_mult = mult
      if (Object.keys(rule).length) out[m.key] = rule
    }
    setBusy(true)
    try {
      const r = await saveBuyRules({
        ...rules,
        checklist_min: Number(checklistMin) || 0,
        markets: out,
        r1_block: blocks.r1_block,
        r1_pct: Number(blocks.r1_pct) || 10,
        r2_home_block: blocks.r2_home_block,
        r2_home_points_min: Number(blocks.r2_home_points_min) || 0,
        r2_pt_block: blocks.r2_pt_block,
        r2_pt_zero_min: Number(blocks.r2_pt_zero_min) || 3,
        anomaly_pct: Number(blocks.anomaly_pct) || 30,
        advice_day: Number(blocks.advice_day) || 3,
        advice_slot: Number(blocks.advice_slot) || 2,
      })
      apply(r.rules)
      toast.success('Regole salvate')
    } catch (e) {
      toast.error(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  if (error) return <p className="text-sm text-rose-700">{error}</p>
  if (!rules) return <p className="text-sm text-slate-500">Carico le regole…</p>
  const cell = 'w-20 rounded-md border border-slate-300 px-2 py-1 text-right text-sm tabular-nums disabled:border-transparent disabled:bg-transparent'
  return (
    <section className={`${todayCard} overflow-hidden`}>
      <div className="px-4 pt-4">
        <h2 className={todaySectionTitle}>Regole di acquisto</h2>
        <p className={todaySectionSubtitle}>
          Quote minime e massime per segno: fuori fascia il tool avvisa «non è da comprare», ma l&apos;ultima parola resta all&apos;analista. Per gli
          Under la quota del book deve valere almeno la quota Cecchino × moltiplicatore. In una partita di squilibrio niente Under. Le giocate già
          salvate tengono il controllo del momento in cui sono state salvate.
        </p>
      </div>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="bg-slate-50 text-[12px] uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">Segno</th>
              <th className="px-3 py-2 text-right font-medium">Minima</th>
              <th className="px-3 py-2 text-right font-medium">Massima</th>
              <th className="px-3 py-2 text-right font-medium">× quota Cecchino</th>
              <th className="px-3 py-2 text-center font-medium">Da evitare</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {markets.map((m) => {
              const d = draft[m.key] ?? {}
              // 06/12/2026 (punto 7): si scrive con il punto o con la virgola, si mostra sempre la virgola
              const set = (field: string, value: string) => setDraft((x) => ({ ...x, [m.key]: { ...(x[m.key] ?? {}), [field]: value.replace(/\./g, ',') } }))
              return (
                <tr key={m.key} className={avoid[m.key] ? 'text-slate-400' : 'text-slate-800'}>
                  <td className="px-4 py-1.5">
                    {commaLabel(m.label)} <span className="text-[12px] text-slate-400">{m.group}</span>
                  </td>
                  {(['min', 'max', 'cecchino_mult'] as const).map((field) => (
                    <td key={field} className="px-3 py-1.5 text-right">
                      <input className={cell} value={d[field] ?? ''} disabled={!canEdit} onChange={(e) => set(field, e.target.value)} aria-label={`${m.label} ${field}`} />
                    </td>
                  ))}
                  <td className="px-3 py-1.5 text-center">
                    <input type="checkbox" checked={Boolean(avoid[m.key])} disabled={!canEdit} onChange={(e) => setAvoid((x) => ({ ...x, [m.key]: e.target.checked }))} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="space-y-2 border-t border-slate-100 px-4 py-3 text-sm text-slate-700">
        <p className="font-semibold text-slate-800">Blocchi (capitolato del 24/11/2026)</p>
        <p className="text-[13px] text-slate-500">
          Un segno bloccato si salva solo come eccezione, con il motivo scritto. Prova sullo storico del Today (26/11/2026, 34.757 segni nella fascia): R1
          toglie metà dei segni e quelli tolti rendono −7,6% contro −5,8%; R2 su Over PT 0,5 −8,3% contro −7,0%; R2 su 1 e 1X tolti −2,9% contro −6,9% (cioè
          meglio dei rimasti), per questo resta un avviso finché non si decide.
        </p>
        <label className="flex flex-wrap items-center gap-2">
          <input type="checkbox" checked={blocks.r1_block} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r1_block: e.target.checked }))} />
          R1 · blocca se la quota è sotto la quota Cecchino di oltre
          <input className={cell} value={blocks.r1_pct} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r1_pct: e.target.value.replace(/\D/g, '') }))} />%
        </label>
        <label className="flex flex-wrap items-center gap-2">
          <input type="checkbox" checked={blocks.r2_home_block} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r2_home_block: e.target.checked }))} />
          R2 · su 1 e 1X blocca se la casa ha meno di
          <input className={cell} value={blocks.r2_home_points_min} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r2_home_points_min: e.target.value.replace(/\D/g, '') }))} />
          punti su 15 in casa (spento = solo avviso)
        </label>
        <label className="flex flex-wrap items-center gap-2">
          <input type="checkbox" checked={blocks.r2_pt_block} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r2_pt_block: e.target.checked }))} />
          R2 · su Over PT 0,5 blocca con almeno
          <input className={cell} value={blocks.r2_pt_zero_min} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, r2_pt_zero_min: e.target.value.replace(/\D/g, '') }))} />
          volte 0-0 al PT nelle ultime 5 in casa
        </label>
        <label className="flex flex-wrap items-center gap-2">
          Da verificare · valore secondo il Cecchino oltre
          <input className={cell} value={blocks.anomaly_pct} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, anomaly_pct: e.target.value.replace(/\D/g, '') }))} />%
        </label>
        <p className="pt-2 text-[13px] font-semibold text-slate-700">Consigli (solo informazione: non bloccano la giocata)</p>
        <label className="flex flex-wrap items-center gap-2">
          Soglia consigliata di giocate al giorno
          <input className={cell} value={blocks.advice_day} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, advice_day: e.target.value.replace(/\D/g, '') }))} />
        </label>
        <label className="flex flex-wrap items-center gap-2">
          Soglia consigliata nello stesso orario (entro 15 minuti)
          <input className={cell} value={blocks.advice_slot} disabled={!canEdit} onChange={(e) => setBlocks((b) => ({ ...b, advice_slot: e.target.value.replace(/\D/g, '') }))} />
        </label>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <label className="flex items-center gap-2 text-sm text-slate-700">
          Punti minimi della checklist (solo giocate prima del 26/11)
          <input className={cell} value={checklistMin} disabled={!canEdit} onChange={(e) => setChecklistMin(e.target.value.replace(/\D/g, ''))} />
        </label>
        {canEdit ? (
          <button type="button" className={btnPrimary} onClick={() => void save()} disabled={busy}>
            {busy ? 'Salvo…' : 'Salva regole'}
          </button>
        ) : (
          <span className="text-[13px] text-slate-500">Solo gli amministratori cambiano le regole.</span>
        )}
      </div>
    </section>
  )
}
