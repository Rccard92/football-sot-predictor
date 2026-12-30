/** Giocate LIVE (correzioni di Giovanni del 06/12/2026, punto 10).
 *  - LiveBadge: badge viola «LIVE 63' · 0-0» (minuto e risultato al momento dell'acquisto), «da verificare» e
 *    «annullata» accanto, in Giocate, nelle Progressioni e nella scheda della Tabella.
 *  - LiveSaveButton: a gara iniziata, fino all'80', «+ Salva giocata live» al posto di «La partita è iniziata».
 *    Lo stato live si rilegge ogni minuto finché la scheda è aperta (il server tiene la lettura per un minuto).
 *  - LiveSaveDialog: segno, quota live Bet365 obbligatoria, regole in live (fascia, da evitare, squilibrio, R2),
 *    R1/anomalia/valore «n.d. in live», eccezione con motivo; minuto e risultato li mette il server. Subito dopo il
 *    salvataggio, e solo lì, «Metti in progressione». */
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  createEntry,
  getLiveState,
  liveBadgeText,
  reviewLive,
  type EntryLive,
  type JournalEntry,
  type LiveState,
  type MatchTableRow,
  type NewsInput,
} from '../../lib/analystJournalApi'
import { listProgressions, type ProgSummary } from '../../lib/progressionApi'
import { ConfirmAddSheet } from '../progression/GiocateProgression'
import { q2, signLabel } from './diarioFormat'
import { AdviceBox, useAdvice } from './AdviceBox'
import { NewsQuestion } from './NewsQuestion'

const EXCEPTION_MIN = 15
const LIVE_WINDOW_MS = 3 * 60 * 60 * 1000
const POLL_MS = 60_000
const LIVE_STYLE = { background: '#EDE7F6', color: '#5B2A86', borderColor: '#C9B6E4' }

function errText(e: unknown): string {
  return e instanceof Error ? e.message : 'Errore'
}

function pct(v: number | null | undefined): string {
  if (v == null) return 'n.d.'
  const n = Math.round(v * 100)
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n)}%`
}

function parseQuota(text: string): number | null {
  const v = Number(text.replace(',', '.').trim())
  return Number.isFinite(v) && v >= 1.01 ? v : null
}

export function LiveBadge({ live, className = '' }: { live: EntryLive | null | undefined; className?: string }) {
  const text = liveBadgeText(live)
  if (!live || !text) return null
  return (
    <span className={`inline-flex flex-wrap items-center gap-1 ${className}`}>
      <span
        className="whitespace-nowrap rounded-full border px-2 py-0.5 text-[12px] font-semibold tabular-nums"
        style={LIVE_STYLE}
        title={live.saved_at ? `Salvata alle ${new Date(live.saved_at).toLocaleTimeString('it-IT', { timeZone: 'Europe/Rome' })} (ora del server)` : undefined}
        data-testid="badge-live"
      >
        {text}
      </span>
      {live.annulled ? (
        <span className="whitespace-nowrap rounded-full bg-slate-200 px-2 py-0.5 text-[12px] font-semibold text-slate-600" title={live.annul_reason ?? undefined}>
          annullata dal Report
        </span>
      ) : live.check === 'da_verificare' ? (
        <span className="whitespace-nowrap rounded-full bg-amber-100 px-2 py-0.5 text-[12px] font-semibold text-amber-800" title={live.check_reason ?? undefined}>
          da verificare
        </span>
      ) : null}
    </span>
  )
}

/** Riga delle progressioni (CF 06/12/2026): la live annullata resta, segnata «annullata dal Report» con il motivo. */
export function LiveAnnulledText({ text }: { text: string | null | undefined }) {
  if (!text) return null
  return (
    <span className="mt-1 block text-[12px] font-medium text-slate-600" data-testid="live-annullata">
      {text}
    </span>
  )
}

/** Testo breve del badge per chi ha solo la stringa (scheda della Tabella, righe delle Progressioni). */
export function LiveBadgeText({ text }: { text: string | null | undefined }) {
  if (!text) return null
  return (
    <span className="whitespace-nowrap rounded-full border px-2 py-0.5 text-[12px] font-semibold tabular-nums" style={LIVE_STYLE} data-testid="badge-live">
      {text}
    </span>
  )
}

/** Solo amministratori: conferma una giocata live «da verificare» (entra nel Report) o la annulla con il motivo
 *  (resta nel Diario segnata, fuori dal Report; mai cancellata). */
export function LiveReview({ entry, onChanged }: { entry: JournalEntry; onChanged: () => void }) {
  const [mode, setMode] = useState<'idle' | 'annulla'>('idle')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const live = entry.live
  if (!live || live.annulled) return null
  const run = async (action: 'conferma' | 'annulla') => {
    setBusy(true)
    setError(null)
    try {
      await reviewLive(entry.id, action, reason.trim())
      setMode('idle')
      onChanged()
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <span className="inline-flex flex-wrap items-center gap-2" data-testid="live-revisione">
      {live.check === 'da_verificare' ? (
        <button type="button" disabled={busy} onClick={() => void run('conferma')} className="min-h-9 rounded-lg border border-emerald-300 bg-emerald-50 px-3 text-[13px] font-semibold text-emerald-800">
          Conferma live
        </button>
      ) : null}
      {mode === 'idle' ? (
        <button type="button" disabled={busy} onClick={() => setMode('annulla')} className="min-h-9 rounded-lg border border-slate-300 bg-white px-3 text-[13px] font-medium text-slate-700">
          Annulla live
        </button>
      ) : (
        <span className="flex w-full flex-wrap items-center gap-2">
          <input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={`Motivo (almeno ${EXCEPTION_MIN} caratteri)`}
            aria-label="Motivo dell'annullamento"
            className="min-w-0 flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-[14px]"
          />
          <button
            type="button"
            disabled={busy || reason.trim().length < EXCEPTION_MIN}
            onClick={() => void run('annulla')}
            className="min-h-9 rounded-lg border border-rose-300 bg-rose-50 px-3 text-[13px] font-semibold text-rose-700 disabled:opacity-50"
          >
            Annulla la giocata
          </button>
          <button type="button" onClick={() => setMode('idle')} className="min-h-9 px-2 text-[13px] text-slate-500">
            Indietro
          </button>
        </span>
      )}
      {error ? <span className="text-[13px] text-rose-700">{error}</span> : null}
    </span>
  )
}

export function LiveSaveButton({ row, onSaved }: { row: MatchTableRow; onSaved?: (entry: JournalEntry) => void }) {
  const [state, setState] = useState<LiveState | null>(null)
  const [open, setOpen] = useState(false)
  const kickoff = row.kickoff ? new Date(row.kickoff).getTime() : null
  const [recent] = useState(() => kickoff != null && Date.now() - kickoff < LIVE_WINDOW_MS)
  useEffect(() => {
    if (!recent) return
    let alive = true
    const load = () =>
      getLiveState(row.today_fixture_id).then(
        (s) => alive && setState(s),
        () => alive && setState(null),
      )
    void load()
    const t = window.setInterval(load, POLL_MS)
    return () => {
      alive = false
      window.clearInterval(t)
    }
  }, [row.today_fixture_id, recent])
  if (!recent) return <span className="text-[12px] text-slate-400">La partita è iniziata</span>
  if (!state) return <span className="text-[12px] text-slate-400">Leggo i dati live…</span>
  if (!state.can_save) return <span className="text-[12px] text-slate-500" data-testid="live-non-salvabile">{state.reason ?? 'Giocata live non disponibile'}</span>
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        data-testid="salva-giocata-live"
        className="rounded-lg border px-3 py-1.5 text-[13px] font-semibold"
        style={LIVE_STYLE}
        title={`Minuto e risultato li mette il tool · fino all'${state.max_minute}'`}
      >
        + Salva giocata live · {state.minute_label} · {state.score_home}-{state.score_away}
      </button>
      {/* portale: la scheda e la barra dei filtri fissa non coprono mai la finestra */}
      {open
        ? createPortal(
            <LiveSaveDialog
              row={row}
              initial={state}
              onClose={() => setOpen(false)}
              onSaved={(e) => {
                onSaved?.(e)
              }}
            />,
            document.body,
          )
        : null}
    </>
  )
}

const STATE_TEXT: Record<string, string> = { playable: 'dentro le regole', out: 'fuori fascia', blocked: 'bloccato', check: 'da verificare' }

export function LiveSaveDialog({
  row,
  initial,
  onClose,
  onSaved,
}: {
  row: MatchTableRow
  initial: LiveState
  onClose: () => void
  onSaved?: (entry: JournalEntry) => void
}) {
  const [live, setLive] = useState<LiveState>(initial)
  const [key, setKey] = useState('')
  const [quotaText, setQuotaText] = useState('')
  const [exception, setException] = useState(false)
  const [reason, setReason] = useState('')
  const [notes, setNotes] = useState('')
  // «Notizia dell'ultima ora?»: facoltativa dal 30/12/2026
  const [news, setNews] = useState<NewsInput>({ answer: '', text: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<JournalEntry | null>(null)
  const [prog, setProg] = useState<ProgSummary | null>(null)
  const [adding, setAdding] = useState(false)
  const [added, setAdded] = useState(false)
  const quota = parseQuota(quotaText)
  const sign = live.sign && live.sign.key === key ? live.sign : null
  const advice = useAdvice(row.today_fixture_id, key, quota)

  // regole in live: il server valuta il segno con la quota scritta (letture live dalla memoria del server)
  useEffect(() => {
    if (!key) return
    const t = window.setTimeout(() => {
      getLiveState(row.today_fixture_id, key, quota).then(setLive, (e: unknown) => setError(errText(e)))
    }, 350)
    return () => window.clearTimeout(t)
  }, [row.today_fixture_id, key, quota])

  useEffect(() => {
    if (!saved) return
    listProgressions().then(
      (p) => setProg(p.mine && p.mine.status === 'attiva' ? p.mine : null),
      () => setProg(null),
    )
  }, [saved])

  const blocked = sign != null && (sign.state === 'blocked' || sign.state === 'out')
  const whyNot = sign?.why_not ?? live.signs?.find((s) => s.key === key)?.why_not ?? null
  const canSave =
    live.can_save && Boolean(key) && quota != null && !whyNot && sign != null && (!blocked || (exception && reason.trim().length >= EXCEPTION_MIN)) && !busy

  // ritocchi del 17/12/2026 (ritocco 3): conferma con un clic «Ho controllato i dati», mai un blocco
  const [askData, setAskData] = useState(false)
  const save = async (dataConfirmed = false) => {
    if (!quota) return
    if (row.data_verify?.flag && !dataConfirmed) return setAskData(true)
    setAskData(false)
    setBusy(true)
    setError(null)
    try {
      const res = await createEntry({
        today_fixture_id: row.today_fixture_id,
        market_key: key,
        quota,
        bookmaker: 'Bet365',
        source: 'tabella',
        live: true,
        exception: blocked ? exception : false,
        exception_reason: blocked && exception ? reason.trim() : undefined,
        notes: notes.trim() || undefined,
        news: news.answer ? { ...news, text: news.text.trim() } : undefined,
        data_checked: Boolean(row.data_verify?.flag && dataConfirmed),
      })
      setSaved(res.entry)
      onSaved?.(res.entry)
    } catch (e) {
      setError(errText(e))
    } finally {
      setBusy(false)
    }
  }

  if (adding && saved && prog) {
    return (
      <ConfirmAddSheet
        target={{ progressionId: prog.id, entryId: saved.id, game: `${row.home_team} – ${row.away_team}`, sign: saved.market_label }}
        onClose={() => setAdding(false)}
        onDone={() => {
          setAdding(false)
          setAdded(true)
        }}
      />
    )
  }

  const groups = new Map<string, NonNullable<LiveState['signs']>>()
  for (const s of live.signs ?? []) {
    const g = s.group ?? 'ALTRI'
    groups.set(g, [...(groups.get(g) ?? []), s])
  }

  return (
    <div
      className="fixed inset-0 z-[75] flex items-start justify-center overflow-y-auto bg-slate-900/50 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Giocata live"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="w-full max-w-xl space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Giocata live</h2>
            <p className="text-sm text-slate-600">
              {row.home_team} – {row.away_team} · {row.league}
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-slate-500">
              <span className="rounded-full border px-2 py-0.5 font-semibold tabular-nums" style={LIVE_STYLE}>
                {live.minute_label} · {live.score_home}-{live.score_away}
              </span>
              <span>minuto e risultato dai dati live: li mette il tool al salvataggio</span>
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-200 px-2.5 py-1 text-sm text-slate-600 hover:bg-slate-50">
            Chiudi
          </button>
        </div>

        {saved ? (
          <div className="space-y-3" data-testid="live-salvata">
            <p className="text-[14px] text-slate-800">
              Salvata: <b>{signLabel(saved.market_label)}</b> a <b>{q2(saved.quota)}</b> su Bet365
            </p>
            <LiveBadge live={saved.live} />
            {saved.live?.check === 'da_verificare' ? (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
                {saved.live.check_reason}: resta fuori dal Report finché un amministratore non la conferma.
              </p>
            ) : (
              <p className="text-[13px] text-slate-500">Tra 5 minuti il tool ricontrolla i dati della gara.</p>
            )}
            {added ? (
              <p className="text-[13px] font-semibold text-emerald-700">In progressione: dalla gara in corso non si toglie più.</p>
            ) : prog ? (
              <button type="button" className="rounded-lg border px-3 py-1.5 text-[13px] font-semibold" style={LIVE_STYLE} onClick={() => setAdding(true)} data-testid="live-metti-in-progressione">
                Metti in progressione
              </button>
            ) : null}
            {prog && !added ? <p className="text-[12px] text-slate-500">Decidi adesso: hai al massimo 2 minuti, poi la giocata live non si mette più in progressione.</p> : null}
          </div>
        ) : !live.can_save ? (
          <p className="rounded-lg bg-slate-100 px-3 py-2 text-[14px] text-slate-700">{live.reason}</p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="text-[13px] font-medium text-slate-600">Segno</span>
                <select
                  value={key}
                  onChange={(e) => {
                    setKey(e.target.value)
                    setException(false)
                  }}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-[14px]"
                  aria-label="Segno live"
                >
                  <option value="">Scegli il segno</option>
                  {[...groups.entries()].map(([g, list]) => (
                    <optgroup key={g} label={g}>
                      {list.map((s) => (
                        <option key={s.key} value={s.key} disabled={!s.savable}>
                          {signLabel(s.label)}
                          {s.savable ? '' : ` — ${s.why_not}`}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="text-[13px] font-medium text-slate-600">Quota live Bet365 (obbligatoria)</span>
                <input
                  inputMode="decimal"
                  value={quotaText}
                  onChange={(e) => setQuotaText(e.target.value)}
                  placeholder="es. 2,10"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-[14px] tabular-nums"
                  aria-label="Quota live Bet365"
                />
              </label>
            </div>

            {whyNot ? <p className="rounded-lg bg-slate-100 px-3 py-2 text-[13px] text-slate-700">{whyNot}</p> : null}
            {sign && !whyNot ? (
              <div className="space-y-1.5 rounded-xl border border-slate-200 p-3 text-[13px]" data-testid="live-regole">
                <p>
                  Regole in live:{' '}
                  <b className={sign.state === 'playable' ? 'text-emerald-700' : 'text-rose-700'}>{quota == null ? 'scrivi la quota' : STATE_TEXT[sign.state]}</b>
                </p>
                {quota != null
                  ? sign.reasons.map((r) => (
                      <p key={r.code} className="text-rose-700">
                        {r.text.replace(/(\d)\.(\d)/g, '$1,$2')}
                      </p>
                    ))
                  : null}
                {sign.notes.map((r) => (
                  <p key={r.code} className="text-amber-700">
                    {r.text}
                  </p>
                ))}
                <p className="text-slate-400">{sign.nd}</p>
                <p className="text-slate-400">Valore pre-gara {pct(sign.pre_value)} · solo riferimento</p>
              </div>
            ) : null}

            {blocked && quota != null && !whyNot ? (
              <div className="space-y-2 rounded-xl bg-rose-50 p-3">
                <label className="flex items-center gap-2 text-[13px] font-medium text-rose-800">
                  <input type="checkbox" checked={exception} onChange={(e) => setException(e.target.checked)} />
                  Compra come eccezione
                </label>
                {exception ? (
                  <textarea
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    rows={2}
                    placeholder={`Motivo dell'eccezione (almeno ${EXCEPTION_MIN} caratteri)`}
                    className="w-full rounded-lg border border-rose-200 px-2 py-1.5 text-[14px]"
                    aria-label="Motivo dell'eccezione"
                  />
                ) : null}
              </div>
            ) : null}

            <NewsQuestion todayFixtureId={row.today_fixture_id} marketKey={key || null} value={news} onChange={setNews} />

            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Note (facoltative)</span>
              <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-[14px]" />
            </label>

            <AdviceBox advice={advice} />
            {error ? <p className="text-[13px] text-rose-700">{error}</p> : null}
            {askData ? (
              <section className="rounded-xl border-2 border-slate-800 p-3" role="alertdialog" aria-label="Questa gara ha dati da verificare" data-testid="conferma-dati">
                <p className="text-[14px] font-semibold text-slate-900">
                  Salva giocata · {signLabel(sign?.label ?? key)} a {quota ? q2(quota) : 'n.d.'}
                </p>
                <p className="mt-1 text-[13px] text-slate-700">Questa gara ha dati da verificare: {(row.data_verify?.reasons ?? []).join(' · ')}.</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" onClick={() => void save(true)} disabled={busy} className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                    {busy ? 'Salvo…' : 'Ho controllato i dati'}
                  </button>
                  <button type="button" onClick={() => setAskData(false)} disabled={busy} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                    Annulla
                  </button>
                </div>
              </section>
            ) : null}
            <div className={`flex flex-wrap items-center gap-2 ${askData ? 'hidden' : ''}`}>
              <button
                type="button"
                disabled={!canSave}
                onClick={() => void save()}
                className="rounded-lg border px-3 py-2 text-[14px] font-semibold disabled:opacity-50"
                style={LIVE_STYLE}
                data-testid="conferma-giocata-live"
              >
                {busy ? 'Salvo…' : key && quota ? `Salva giocata live · ${signLabel(sign?.label ?? key)} a ${q2(quota)}` : 'Salva giocata live'}
              </button>
              <span className="text-[12px] text-slate-500">Dopo il salvataggio la giocata è bloccata: solo un amministratore può annullarla.</span>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
