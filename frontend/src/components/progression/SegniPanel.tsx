/** Progressioni Segni X e Segni X PT (prompt del 16/12/2026, risposte di Giovanni del 17/12/2026; regole in
 *  docs/regole/REGOLE_16DIC_2026.md). Una scheda per analista con due riquadri separati (immagine 2): conti, righe,
 *  registro dei cicli e, per l'amministratore, modalità e pausa. Dal 20/12/2026 le X e le X PT entrano da sole al
 *  salvataggio del Diario e la puntata la calcola il server, mai l'analista; l'analista toglie una giocata prima del
 *  via, con il motivo. Cassa unica (20/12/2026, sera): cassa, esposizione e stop sono quelli della progressione
 *  normale dell'analista; X e X PT partono a soldi veri; i riquadri si vedono sempre, anche vuoti. */

import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { dayShort, eur, quotaText, setDayLimit } from '../../lib/progressionApi'
import {
  getSegniBoard,
  removeSegni,
  setSegniExposure,
  setSegniMode,
  setSegniPause,
  type EntrySegni,
  type SegniBoard,
  type SegniCycle,
  type SegniDetail,
  type SegniKind,
  type SegniMini,
  type SegniPreview,
  type SegniRow,
} from '../../lib/segniApi'
import { PaperTag } from './Doppie'
import { btnDanger, btnGhost, btnOutline, btnPrimary, Card, cardTitle, OutcomeBadge, Sheet } from './ui'

const errText = (e: unknown) => (e instanceof Error ? e.message : 'Errore')
const hour = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }) : 'n.d.')
const pct = (v: string) => `${v.replace('.', ',')}%`
const signedPct = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x * 100).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`
const num2 = (x: number) => x.toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const KIND_LABEL: Record<SegniKind, string> = { X: 'Segni X', XPT: 'Segni X PT' }

/** Etichetta rossa «SOTTO 1,45» (Capitolo 2 del 16/12/2026): solo un avviso, nessun blocco. */
export function LowQuotaTag() {
  return <span className="inline-flex shrink-0 whitespace-nowrap rounded-full bg-loss-bg px-2 py-0.5 text-[12px] font-bold uppercase tracking-wide text-loss">Sotto 1,45</span>
}

/** Etichetta viola «Segni X» / «Segni X PT» (20/12/2026): dashboard, registro e riquadri. */
export function SegniTag({ label }: { label: string }) {
  return <span className="inline-flex shrink-0 whitespace-nowrap rounded-full bg-violet-100 px-2 py-0.5 text-[12px] font-bold text-violet-800">{label}</span>
}

/** Riga piccola sotto ogni analista in «Tutte le casse»: «ciclo 1 · 1 in corso (4,00 €) · base 3,80 €». */
export function segniMiniText(m: SegniMini): string {
  if (m.empty) return `nessuna giocata ancora${m.base ? ` · base ${eur(m.base)}` : ''}`
  const open = m.open ? ` · ${m.open} in corso (${eur(m.open_stake)})` : ''
  const paper = m.mode === 'carta' ? ' · PROVA' : ''
  return `ciclo ${m.cycle} · ${m.games} di ${m.games_of}${open} · base ${eur(m.base)} · prossima ${eur(m.next_stake)}${paper}`
}

/* --------------------------------------------------------------------------------------------------- */
/* Pagina Progressioni: sezione Segni                                                                     */
/* --------------------------------------------------------------------------------------------------- */

/** Dal 20/12/2026 (cassa unica): sotto la progressione di ogni analista i due riquadri Segni X e Segni X PT, sempre
 *  visibili (vuoti finché non arriva la prima giocata). userId: solo quell'analista, senza il tetto di giocate. */
export function SegniSection({ userId, doppie = [] }: { userId?: number; doppie?: { userId: number; name: string | null; box: ReactNode }[] }) {
  const [board, setBoard] = useState<SegniBoard | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => {
    getSegniBoard().then(
      (b) => {
        setBoard(b)
        setError(null)
      },
      (e: unknown) => setError(errText(e)),
    )
  }, [])
  useEffect(() => load(), [load])

  // il riquadro «Doppie» (02/01/2027) c'è sempre, anche se le Segni non si leggono o l'analista non ne ha
  const alone = (skip: number[]) =>
    doppie
      .filter((d) => !skip.includes(d.userId))
      .map((d) => (
        <div key={`d${d.userId}`} className="space-y-2">
          {userId === undefined ? <p className="text-[14px] font-semibold text-ink">{d.name ?? `Analista ${d.userId}`}</p> : null}
          {d.box}
        </div>
      ))
  if (error || !board)
    return (
      <div className="space-y-4">
        {error ? <p className="rounded-2xl bg-loss-bg px-4 py-3 text-[14px] text-loss">Progressioni Segni: {error}</p> : null}
        {alone([])}
      </div>
    )
  const analysts = userId === undefined ? board.analysts : board.analysts.filter((a) => a.user_id === userId)
  if (!analysts.length && (userId !== undefined || !board.is_admin)) return <div className="space-y-4">{alone([])}</div>
  return (
    <section aria-label="Progressioni Segni X e X PT" className="space-y-4">
      <header>
        <p className={cardTitle}>Progressioni Segni</p>
        <h2 className="mt-1 text-[20px] font-semibold text-ink">{doppie.length ? 'Segni X, Segni X PT e Doppie' : 'Segni X e Segni X PT'}</h2>
        <p className="mt-1 text-[14px] text-muted">
          Dal 30/12/2026 le Segni sono in prova: puntano su una cassa di prova, una per analista, e non toccano la cassa vera. La X si chiude a fine partita, la X PT a fine primo tempo.
        </p>
      </header>
      {analysts.map((a) => (
        <div key={a.user_id} className="space-y-2">
          {board.is_admin && userId === undefined ? <p className="text-[14px] font-semibold text-ink">{a.user_name ?? `Analista ${a.user_id}`}</p> : null}
          <div className="grid items-start gap-4 xl:grid-cols-2">
            {(['X', 'XPT'] as SegniKind[]).map((k) =>
              a[k] ? (
                <SegniBox key={k} d={a[k] as SegniDetail} isAdmin={board.is_admin} onChanged={load} />
              ) : (
                <EmptyBox key={k} kind={k} preview={a.previews?.[k]} />
              ),
            )}
            {doppie.filter((d) => d.userId === a.user_id).map((d) => (
              <div key="doppie" className="xl:col-span-2">
                {d.box}
              </div>
            ))}
          </div>
        </div>
      ))}
      {alone(analysts.map((a) => a.user_id))}
      {board.is_admin && userId === undefined ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <DayLimitsCard board={board} onDone={load} />
        </div>
      ) : null}
    </section>
  )
}

function BoxHead({ kind, title, minText, paper, paused, pausedText }: { kind: SegniKind; title: string; minText: string; paper: boolean; paused?: boolean; pausedText?: string }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-violet-200 bg-violet-50 px-4 py-3 sm:px-5">
      <h3 className="flex min-w-0 flex-wrap items-center gap-2 text-[15px] font-semibold text-ink">
        <SegniTag label={KIND_LABEL[kind]} />
        <span className="min-w-0">
          Progressione {title.replace(/^Progressione\s+/i, '')} · {minText}
        </span>
      </h3>
      <div className="flex flex-wrap gap-1.5">
        {paper ? <PaperTag /> : <span className="rounded-full bg-brand-tint px-2.5 py-0.5 text-[12px] font-bold uppercase text-brand">Soldi veri</span>}
        {paused ? <span className="rounded-full bg-warn-bg px-2.5 py-0.5 text-[12px] font-bold uppercase text-warn">{pausedText ?? 'In pausa'}</span> : null}
      </div>
    </div>
  )
}

function EmptyBox({ kind, preview }: { kind: SegniKind; preview?: SegniPreview }) {
  const sign = kind === 'X' ? 'X' : 'X PT'
  return (
    <Card className="overflow-hidden">
      <BoxHead kind={kind} title={KIND_LABEL[kind]} minText={preview?.min_text ?? (kind === 'X' ? 'quota da 3,00' : 'quota oltre 2,00')} paper={preview?.mode === 'carta'} />
      <div className="px-4 py-4 sm:px-5">
        <p className="text-[14px] text-ink">Nessuna giocata ancora: si riempie alla prima {sign} salvata nel Diario.</p>
        {preview?.cycle_bank ? (
          <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-3">
            <Fact label="Ciclo" value={`n. 1 · 0 di ${preview.games_of} gare`} />
            <Fact label="Cassa del ciclo · base" value={`${eur(preview.cycle_bank)} · ${eur(preview.base)}`} />
            <Fact label="Prima puntata" value={eur(preview.base)} tone="text-brand" />
            <Fact label="Stop del ciclo" value={`${eur(preview.stop_win, true)} / ${eur(preview.stop_loss, true)}`} />
          </div>
        ) : (
          <p className="mt-1 text-[13px] text-muted">Senza progressione aperta le {sign} restano sulla carta («nessuna cassa aperta»).</p>
        )}
        {preview?.bank ? <p className="mt-3 text-[13px] text-muted">Calcolati sulla {preview.mode === 'carta' ? 'cassa di prova' : 'cassa unica'} di oggi ({eur(preview.bank)}): 20% per la cassa del ciclo, 2% per la base.</p> : null}
      </div>
    </Card>
  )
}

function Fact({ label, value, tone, sub }: { label: string; value: string; tone?: string; sub?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-[13px] text-muted">{label}</p>
      <p className={`text-[14px] font-semibold tabular-nums ${tone ?? 'text-ink'}`}>{value}</p>
      {sub ? <p className="text-[13px] text-muted">{sub}</p> : null}
    </div>
  )
}

const modeText = (m: { closed: number; won: number; played: number }) => (m.played ? `${m.won} vinte su ${m.closed} chiuse` : 'nessuna')

function SegniBox({ d, isAdmin, onChanged }: { d: SegniDetail; isAdmin: boolean; onChanged: () => void }) {
  const c = d.cycle
  const pnl = Number(c.pnl)
  const openRows = d.rows.filter((r) => r.state === 'in_corso')
  const openStake = c.open_stake ?? d.in_play
  const unified = d.cassa_unica ?? false
  const afterOpen = openRows.length && c.next_if_won && c.next_if_lost ? `dopo la gara in corso: ${eur(c.next_if_won)} se vinta · ${eur(c.next_if_lost)} se persa` : undefined
  const pausedText = d.bank_stopped ? 'Cassa ferma' : d.general_stop_hit ? 'Stop generale' : 'In pausa'
  return (
    <Card className="overflow-hidden">
      <BoxHead kind={d.kind} title={d.title} minText={d.min_text} paper={d.paper} paused={d.paused} pausedText={pausedText} />
      {d.paused ? (
        <p className="bg-warn-bg px-4 py-2 text-[13px] text-warn sm:px-5">
          {d.bank_stopped && d.paper
            ? `La cassa di prova ha toccato lo stop del mese${d.month_stop ? ` (${eur(d.month_stop)})` : ''}: niente nuove giocate di prova fino al 1° del mese.`
            : d.bank_stopped
            ? 'La cassa unica è ferma (stop del mese o pausa della progressione): niente nuove giocate Segni finché non riparte.'
            : d.general_stop_hit && d.general_stop
              ? `La cassa è scesa a ${eur(d.bank)}, sotto lo stop generale di ${eur(d.general_stop)}: niente nuove giocate finché l’amministratore non conferma la ripartenza.`
              : 'In pausa per decisione dell’amministratore: niente nuove giocate.'}
        </p>
      ) : null}
      <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-4 py-4 sm:px-5">
        <Fact label="Modalità" value={d.paper ? 'In prova' : 'Soldi veri'} sub={d.paper && d.paper_since ? `dal ${new Date(d.paper_since).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', timeZone: 'Europe/Rome' })}` : undefined} />
        <Fact label="Ciclo" value={`n. ${c.number} · ${c.games} di ${c.games_of} gare`} />
        <Fact label="Cassa del ciclo" value={eur(c.cycle_bank)} />
        <Fact label="Base" value={eur(c.base)} />
        <Fact label="Prossima puntata" value={eur(d.next_stake)} tone="text-brand" sub={afterOpen} />
        <Fact label="Distanza dagli stop" value={`${eur(c.to_stop_win, true)} / −${eur(c.to_stop_loss)}`} sub={`stop a ${eur(c.stop_win, true)} / ${eur(c.stop_loss, true)}`} />
        <Fact
          label="Risultato del ciclo"
          value={`${eur(c.pnl, true)}${openRows.length ? ` · ${openRows.length} in corso` : ''}`}
          tone={pnl > 0 ? 'text-brand' : pnl < 0 ? 'text-loss' : undefined}
          sub={openRows.length ? `in gioco ${eur(openStake)}` : undefined}
        />
        <Fact
          label={d.paper ? 'Cassa di prova' : unified ? 'Cassa unica' : 'Cassa attuale'}
          value={eur(d.bank)}
          sub={d.paper ? (d.real_bank ? `cassa vera ${eur(d.real_bank)}, non toccata` : undefined) : unified ? 'la stessa della progressione' : d.initial_bank ? `iniziale ${eur(d.initial_bank)}` : undefined}
        />
        <Fact label="Vinte / perse" value={`${d.won} / ${d.lost}${d.void ? ` (${d.void} ${d.void === 1 ? 'nulla' : 'nulle'})` : ''}`} />
        {d.by_mode ? (
          <>
            <Fact label="Solo prova" value={modeText(d.by_mode.carta)} sub={d.by_mode.carta.played ? eur(d.by_mode.carta.profit, true) : undefined} />
            <Fact label="Solo soldi veri" value={modeText(d.by_mode.reale)} sub={d.by_mode.reale.played ? eur(d.by_mode.reale.profit, true) : undefined} />
          </>
        ) : null}
        <Fact
          label="Esposizione"
          value={unified && d.exposure_open ? `${eur(d.exposure_open)} su ${eur(d.exposure_cap)}` : `${pct(d.exposure_pct)} · massimo ${eur(d.exposure_cap)}`}
          sub={unified ? `${d.paper ? 'solo prova' : 'normali + Segni'} · tetto ${pct(d.exposure_pct)}` : undefined}
        />
        {!unified && d.general_stop ? <Fact label="Stop generale" value={`${eur(d.general_stop)} (distanza ${eur(d.general_stop_distance ?? '0')})`} /> : null}
        <Fact
          label="Vinte contro attese"
          value={d.expected_wins === null ? 'n.d.' : `${d.won_with_prob} contro ${num2(d.expected_wins)} (su ${d.expected_wins_on})`}
        />
        <Fact label="CLV medio" value={d.clv_avg === null ? 'n.d.' : `${signedPct(d.clv_avg)} su ${d.clv_n}`} />
      </div>
      {isAdmin ? <AdminControls d={d} onChanged={onChanged} /> : null}
      {/* dal 20/12 sera bank_after e' la cassa unica dopo l'esito (vuota sulla carta) */}
      <SegniRows rows={d.rows} showBank />
      <CyclesTable cycles={d.cycles} />
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 sm:px-5">
        <p className="min-w-0 flex-1 basis-60 text-[13px] text-muted">
          Esito e profitto si aggiornano da soli ({d.closes}). Puntata calcolata dal tool, tetto 10% della cassa per gara. Le{' '}
          {d.kind === 'X' ? 'X' : 'X PT'} salvate nel Diario entrano da sole.
        </p>
        <Link to="/diario-analisi?scheda=giocate" className={`${btnOutline} text-[13px]`}>
          Vai al Diario
        </Link>
      </div>
    </Card>
  )
}

function SegniRows({ rows, showBank }: { rows: SegniRow[]; showBank: boolean }) {
  if (!rows.length) return <p className="border-t border-line px-4 py-4 text-[14px] text-muted sm:px-5">Nessuna giocata ancora.</p>
  const shown = [...rows].sort((a, b) => b.n - a.n)
  const cols = ['N', 'Data', 'Gara', 'Quota', 'Book', 'Puntata', 'Esito', 'Profitto', ...(showBank ? ['Cassa'] : []), 'CLV']
  return (
    <div className="border-t border-line">
      {/* telefono e riquadri affiancati (xl): una carta per giocata */}
      <ul className="divide-y divide-line lg:hidden xl:block 2xl:hidden">
        {shown.map((r) => (
          <li key={r.row_id} className="px-4 py-3">
            <div className="flex items-start justify-between gap-2">
              <p className="min-w-0 text-[14px] font-semibold text-ink">
                {r.n}. {r.home_team} – {r.away_team}
              </p>
              <OutcomeBadge state={r.state} />
            </div>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted">
              <span>
                {dayShort(r.day)} {hour(r.kickoff)} · {r.market_label} {quotaText(r.quota)} · {r.bookmaker ?? 'book n.d.'}
              </span>
              {r.low_quota ? <LowQuotaTag /> : null}
            </p>
            <p className="mt-0.5 text-[13px] text-ink">
              Puntata {eur(r.stake)}
              {r.mode === 'carta' ? <> <PaperTag /></> : null}
              {r.profit !== null ? ` · ${eur(r.profit, true)}` : ''}
              {showBank && r.bank_after ? ` · cassa ${eur(r.bank_after)}` : ''}
              {r.clv !== null ? ` · CLV ${signedPct(r.clv)}` : ''}
            </p>
            {r.cycle_closed ? <p className="text-[13px] font-semibold text-brand">Chiude il ciclo {r.cycle}</p> : null}
            {r.is_exception && r.exception_reason ? <p className="text-[13px] text-warn">Eccezione: {r.exception_reason}</p> : null}
          </li>
        ))}
      </ul>
      {/* riquadro largo: tabella come nell'immagine 2 */}
      <div className="hidden overflow-x-auto lg:block xl:hidden 2xl:block">
        <table className="w-full text-[13px]">
          <thead className="bg-surface-2 text-left text-muted">
            <tr>
              {cols.map((h) => (
                <th key={h} className="whitespace-nowrap px-3 py-2 font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {shown.map((r) => (
              <tr key={r.row_id} className="align-top">
                <td className="px-3 py-2 tabular-nums">{r.n}</td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">
                  {dayShort(r.day)} {hour(r.kickoff)}
                </td>
                <td className="min-w-52 px-3 py-2">
                  <span className="text-ink">
                    {r.home_team} – {r.away_team}
                  </span>
                  {r.cycle_closed ? <span className="block font-semibold text-brand">chiude il ciclo {r.cycle}</span> : null}
                  {r.is_exception && r.exception_reason ? <span className="block text-warn">Eccezione: {r.exception_reason}</span> : null}
                </td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">
                  {quotaText(r.quota)} {r.low_quota ? <LowQuotaTag /> : null}
                </td>
                <td className="px-3 py-2">{r.bookmaker ?? 'n.d.'}</td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">
                  {eur(r.stake)}
                  {r.mode === 'carta' ? (
                    <span className="mt-0.5 block">
                      <PaperTag />
                    </span>
                  ) : null}
                </td>
                <td className="px-3 py-2">
                  <OutcomeBadge state={r.state} />
                </td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{r.profit !== null ? eur(r.profit, true) : '—'}</td>
                {showBank ? <td className="whitespace-nowrap px-3 py-2 tabular-nums">{r.bank_after ? eur(r.bank_after) : '—'}</td> : null}
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{r.clv !== null ? signedPct(r.clv) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function CyclesTable({ cycles }: { cycles: SegniCycle[] }) {
  if (!cycles.length) return null
  return (
    <details className="border-t border-line px-4 py-3 sm:px-5">
      <summary className="cursor-pointer text-[14px] font-semibold text-ink">Registro dei cicli ({cycles.length})</summary>
      <ul className="mt-2 space-y-1.5">
        {[...cycles].reverse().map((c) => (
          <li key={c.number} className="text-[13px] text-ink">
            <b>Ciclo {c.number}</b> · {c.reason_label} · {c.games} gare ({c.won} vinte, {c.lost} perse{c.void ? `, ${c.void} nulle` : ''}) · utile {eur(c.pnl, true)} ·
            cassa del ciclo {eur(c.cycle_bank)} · base {eur(c.base)}
          </li>
        ))}
      </ul>
    </details>
  )
}

function AdminControls({ d, onChanged }: { d: SegniDetail; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      onChanged()
    } catch (e) {
      setError(errText(e))
    }
    setBusy(false)
  }
  return (
    <div className="border-t border-line bg-surface-2 px-4 py-3 sm:px-5">
      <p className="text-[13px] font-semibold text-muted">Amministratore</p>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        {d.exposure_options.length ? (
          <label className="block">
            <span className="block text-[13px] text-muted">Esposizione</span>
            <select
              value={d.exposure_pct}
              disabled={busy}
              onChange={(e) => void run(() => setSegniExposure(d.id, e.target.value))}
              className="mt-1 min-h-11 rounded-xl border border-line bg-surface px-3 text-[16px] text-ink sm:text-[14px]"
            >
              {d.exposure_options.map((o) => (
                <option key={o} value={o}>
                  {pct(o)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <button type="button" className={btnGhost} disabled={busy} onClick={() => void run(() => setSegniMode(d.id, d.paper ? 'reale' : 'carta'))}>
          {d.paper ? 'Passa a soldi veri' : 'Passa in prova'}
        </button>
        {d.paused && !d.bank_stopped ? (
          <button type="button" className={btnPrimary} disabled={busy} onClick={() => void run(() => setSegniPause(d.id, 'resume'))}>
            Conferma ripartenza
          </button>
        ) : !d.paused ? (
          <button type="button" className={btnGhost} disabled={busy} onClick={() => void run(() => setSegniPause(d.id, 'pause'))}>
            Metti in pausa
          </button>
        ) : null}
      </div>
      <p className="mt-1.5 text-[13px] text-muted">
        Le modifiche valgono dalla prossima giocata: le puntate già salvate non cambiano.
        {d.cassa_unica ? ' L’esposizione è quella della cassa unica: si cambia nelle regole delle progressioni.' : ''}
      </p>
      {error ? <p className="mt-1 text-[13px] text-loss">{error}</p> : null}
    </div>
  )
}

function DayLimitsCard({ board, onDone }: { board: SegniBoard; onDone: () => void }) {
  const [userId, setUserId] = useState('')
  const [limit, setLimit] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const limits = board.day_limits ?? {}
  const names = new Map((board.candidates ?? []).map((c) => [String(c.user_id), c.user_name]))
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await setDayLimit(Number(userId), limit.trim() === '' ? null : Number(limit))
      setLimit('')
      onDone()
    } catch (e) {
      setError(errText(e))
    }
    setBusy(false)
  }
  return (
    <Card className="p-4">
      <p className="text-[14px] font-semibold text-ink">Tetto di giocate al giorno</p>
      <p className="mt-1 text-[13px] text-muted">
        È solo un avviso giallo, sul giorno della partita: la giocata si salva sempre, senza motivo. Contano le giocate vere in progressione, la doppia vale 1, le Segni in
        prova non contano.
      </p>
      <ul className="mt-2 space-y-1 text-[13px] text-ink">
        {Object.keys(limits).length ? (
          Object.entries(limits).map(([uid, n]) => (
            <li key={uid}>
              {names.get(uid) ?? `Analista ${uid}`}: <b>{n}</b> al giorno
            </li>
          ))
        ) : (
          <li className="text-muted">Nessun tetto impostato.</li>
        )}
      </ul>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        <label className="block min-w-40 flex-1">
          <span className="text-[13px] text-muted">Analista</span>
          <select value={userId} onChange={(e) => setUserId(e.target.value)} className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] text-ink sm:text-[14px]">
            <option value="">Scegli…</option>
            {(board.candidates ?? []).map((c) => (
              <option key={c.user_id} value={String(c.user_id)}>
                {c.user_name}
              </option>
            ))}
          </select>
        </label>
        <label className="block w-28">
          <span className="text-[13px] text-muted">Giocate</span>
          <input
            inputMode="numeric"
            value={limit}
            placeholder="vuoto = nessuno"
            onChange={(e) => setLimit(e.target.value.replace(/\D/g, ''))}
            className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] tabular-nums text-ink placeholder:text-[13px] sm:text-[14px]"
          />
        </label>
        <button type="button" className={btnPrimary} disabled={!userId || busy} onClick={() => void submit()}>
          Salva
        </button>
      </div>
      {error ? <p className="mt-2 text-[13px] text-loss">{error}</p> : null}
    </Card>
  )
}

/* --------------------------------------------------------------------------------------------------- */
/* Diario: cella «Segni» delle X e X PT, conferma e tolta                                                 */
/* --------------------------------------------------------------------------------------------------- */

export type SegniTarget = { kind: SegniKind; entryId: number; game: string }

export function EntrySegniCell({ value, mine, onRemove }: { value: EntrySegni | null | undefined; mine: boolean; onRemove: () => void }) {
  if (!value) return null
  if (value.state === 'in') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-full bg-brand-tint px-2.5 py-1 text-[13px] font-semibold text-brand">
          In {KIND_LABEL[value.kind]} · {eur(value.stake)}
        </span>
        {value.paper ? <PaperTag /> : null}
        {mine && value.can_remove ? (
          <button type="button" onClick={onRemove} className={`${btnGhost} min-h-9 px-3 text-[13px]`}>
            Togli
          </button>
        ) : null}
      </div>
    )
  }
  // 20/12/2026: sulla carta (fuori da tutte le progressioni) o tolta dall'analista, sempre con il motivo
  if (value.state === 'tolta') return <span className="text-[13px] text-muted">Tolta da {KIND_LABEL[value.kind]}: {value.reason}</span>
  return <span className="text-[13px] text-muted">Sulla carta: {value.reason}</span>
}

export function SegniRemoveSheet({ target, onClose, onDone }: { target: SegniTarget; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await removeSegni(target.kind, target.entryId, reason.trim())
      onDone()
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }
  return (
    <Sheet
      title={`Togli da ${KIND_LABEL[target.kind]}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnDanger} flex-1`} disabled={reason.trim().length < 5 || busy} onClick={() => void submit()}>
            Togli
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            Annulla
          </button>
        </>
      }
    >
      <p className="mt-1 text-[14px] text-muted">{target.game}</p>
      <label className="mt-3 block text-[13px] font-medium text-ink" htmlFor="segni-remove-reason">
        Motivo (almeno 5 caratteri)
      </label>
      <textarea
        id="segni-remove-reason"
        rows={3}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        className="mt-1 w-full rounded-xl border border-line bg-surface px-3 py-2 text-[16px] text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
      />
      <p className="mt-2 text-[13px] text-muted">Si toglie solo prima del via. La riga resta nel registro.</p>
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
    </Sheet>
  )
}
