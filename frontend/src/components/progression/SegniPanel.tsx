/** Progressioni Segni X e Segni X PT (prompt del 16/12/2026, risposte di Giovanni del 17/12/2026; regole in
 *  docs/regole/REGOLE_16DIC_2026.md). Una scheda per analista con due riquadri separati (immagine 2): conti, righe,
 *  registro dei cicli e, per l'amministratore, esposizione, modalità e pausa. Le giocate si mettono dal Diario
 *  (cella «Segni» delle X e delle X PT): la puntata la calcola il server, mai l'analista. */

import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { dayShort, eur, quotaText, setDayLimit } from '../../lib/progressionApi'
import {
  addSegni,
  checkSegni,
  getSegniBoard,
  openSegni,
  removeSegni,
  setSegniExposure,
  setSegniMode,
  setSegniPause,
  type EntrySegni,
  type SegniBoard,
  type SegniCheck,
  type SegniCycle,
  type SegniDetail,
  type SegniKind,
  type SegniRow,
} from '../../lib/segniApi'
import { CapReasonField, useCapReason } from './GiocateProgression'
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

/* --------------------------------------------------------------------------------------------------- */
/* Pagina Progressioni: sezione Segni                                                                     */
/* --------------------------------------------------------------------------------------------------- */

export function SegniSection() {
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

  if (error) return <p className="rounded-2xl bg-loss-bg px-4 py-3 text-[14px] text-loss">Progressioni Segni: {error}</p>
  if (!board) return null
  if (!board.analysts.length && !board.is_admin) return null
  return (
    <section aria-label="Progressioni Segni X e X PT" className="space-y-4">
      <header>
        <p className={cardTitle}>Progressioni Segni</p>
        <h2 className="mt-1 text-[20px] font-semibold text-ink">Segni X e Segni X PT</h2>
        <p className="mt-1 text-[14px] text-muted">Casse separate dalla progressione del mese. La X si chiude a fine partita, la X PT a fine primo tempo.</p>
      </header>
      {board.analysts.map((a) => (
        <div key={a.user_id} className="space-y-2">
          {board.is_admin ? <p className="text-[14px] font-semibold text-ink">{a.user_name ?? `Analista ${a.user_id}`}</p> : null}
          <div className="grid gap-4 xl:grid-cols-2">
            {(['X', 'XPT'] as SegniKind[]).map((k) =>
              a[k] ? <SegniBox key={k} d={a[k] as SegniDetail} isAdmin={board.is_admin} onChanged={load} /> : <EmptyBox key={k} kind={k} />,
            )}
          </div>
        </div>
      ))}
      {board.is_admin ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <OpenSegniCard board={board} onDone={load} />
          <DayLimitsCard board={board} onDone={load} />
        </div>
      ) : null}
    </section>
  )
}

function EmptyBox({ kind }: { kind: SegniKind }) {
  return (
    <Card className="p-4">
      <p className="text-[14px] font-semibold text-ink">Progressione {KIND_LABEL[kind]}</p>
      <p className="mt-1 text-[14px] text-muted">Non attiva: la attiva l’amministratore con la cassa iniziale.</p>
    </Card>
  )
}

function Fact({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-[13px] text-muted">{label}</p>
      <p className={`text-[14px] font-semibold tabular-nums ${tone ?? 'text-ink'}`}>{value}</p>
    </div>
  )
}

function SegniBox({ d, isAdmin, onChanged }: { d: SegniDetail; isAdmin: boolean; onChanged: () => void }) {
  const c = d.cycle
  const pnl = Number(c.pnl)
  const openRow = d.rows.filter((r) => r.state === 'in_corso')
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-brand px-4 py-3 text-white sm:px-5">
        <h3 className="text-[15px] font-semibold">
          {d.title} · {d.min_text}
        </h3>
        <div className="flex flex-wrap gap-1.5">
          {d.paper ? <span className="rounded-full bg-white/20 px-2.5 py-0.5 text-[12px] font-bold uppercase">Carta</span> : null}
          {d.paused ? <span className="rounded-full bg-warn-bg px-2.5 py-0.5 text-[12px] font-bold uppercase text-warn">{d.general_stop_hit ? 'Stop generale' : 'In pausa'}</span> : null}
        </div>
      </div>
      {d.paused ? (
        <p className="bg-warn-bg px-4 py-2 text-[13px] text-warn sm:px-5">
          {d.general_stop_hit
            ? `La cassa è scesa a ${eur(d.bank)}, sotto lo stop generale di ${eur(d.general_stop)}: niente nuove giocate finché l’amministratore non conferma la ripartenza.`
            : 'In pausa per decisione dell’amministratore: niente nuove giocate.'}
        </p>
      ) : null}
      <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-4 py-4 sm:px-5">
        <Fact label="Cassa iniziale" value={eur(d.initial_bank)} />
        <Fact label="Cassa attuale" value={eur(d.bank)} />
        <Fact label="Disponibile" value={eur(d.available)} tone="text-brand" />
        <Fact label="In gioco" value={`${eur(d.in_play)}${openRow.length ? ` (${openRow.length} ${openRow.length === 1 ? 'gara' : 'gare'})` : ''}`} />
        <Fact label="Ciclo" value={`n. ${c.number} · ${c.games} gare chiuse su ${c.games_of}`} />
        <Fact label="Cassa del ciclo · base" value={`${eur(c.cycle_bank)} · ${eur(c.base)}`} />
        <Fact label="Utile del ciclo" value={`${eur(c.pnl, true)}`} tone={pnl > 0 ? 'text-brand' : pnl < 0 ? 'text-loss' : undefined} />
        <Fact label="Prossima puntata" value={eur(d.next_stake)} tone="text-brand" />
        <Fact label="Stop del ciclo" value={`${eur(c.stop_win, true)} / ${eur(c.stop_loss, true)}`} />
        <Fact label="Stop generale" value={`${eur(d.general_stop)} (distanza ${eur(d.general_stop_distance)})`} />
        <Fact label="Vinte / perse" value={`${d.won} / ${d.lost}${d.void ? ` (${d.void} ${d.void === 1 ? 'nulla' : 'nulle'})` : ''}`} />
        <Fact label="Esposizione" value={`${pct(d.exposure_pct)} · massimo ${eur(d.exposure_cap)}`} />
        <Fact
          label="Vinte contro attese"
          value={d.expected_wins === null ? 'n.d.' : `${d.won_with_prob} contro ${num2(d.expected_wins)} (su ${d.expected_wins_on})`}
        />
        <Fact label="CLV medio" value={d.clv_avg === null ? 'n.d.' : `${signedPct(d.clv_avg)} su ${d.clv_n}`} />
      </div>
      {isAdmin ? <AdminControls d={d} onChanged={onChanged} /> : null}
      <SegniRows rows={d.rows} />
      <CyclesTable cycles={d.cycles} />
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 sm:px-5">
        <p className="min-w-0 flex-1 basis-60 text-[13px] text-muted">
          Esito e profitto si aggiornano da soli ({d.closes}). Puntata calcolata dal tool, tetto 10% della cassa per gara.
        </p>
        <Link to="/diario-analisi?scheda=giocate" className={`${btnOutline} text-[13px]`}>
          Inserisci gara dal Diario
        </Link>
      </div>
    </Card>
  )
}

function SegniRows({ rows }: { rows: SegniRow[] }) {
  if (!rows.length) return <p className="border-t border-line px-4 py-4 text-[14px] text-muted sm:px-5">Nessuna giocata ancora.</p>
  const shown = [...rows].sort((a, b) => b.n - a.n)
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
              {r.profit !== null ? ` · ${eur(r.profit, true)}` : ''}
              {r.bank_after ? ` · cassa ${eur(r.bank_after)}` : ''}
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
              {['N', 'Data', 'Gara', 'Quota', 'Book', 'Puntata', 'Esito', 'Profitto', 'Cassa', 'CLV'].map((h) => (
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
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{eur(r.stake)}</td>
                <td className="px-3 py-2">
                  <OutcomeBadge state={r.state} />
                </td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{r.profit !== null ? eur(r.profit, true) : '—'}</td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{r.bank_after ? eur(r.bank_after) : '—'}</td>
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
            cassa {eur(c.bank_start)} → {eur(c.bank_end)} · base {eur(c.base)}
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
        <button type="button" className={btnGhost} disabled={busy} onClick={() => void run(() => setSegniMode(d.id, d.paper ? 'reale' : 'carta'))}>
          {d.paper ? 'Passa a soldi veri' : 'Passa sulla carta'}
        </button>
        {d.paused ? (
          <button type="button" className={btnPrimary} disabled={busy} onClick={() => void run(() => setSegniPause(d.id, 'resume'))}>
            Conferma ripartenza
          </button>
        ) : (
          <button type="button" className={btnGhost} disabled={busy} onClick={() => void run(() => setSegniPause(d.id, 'pause'))}>
            Metti in pausa
          </button>
        )}
      </div>
      <p className="mt-1.5 text-[13px] text-muted">Le modifiche valgono dalla prossima giocata: le puntate già salvate non cambiano.</p>
      {error ? <p className="mt-1 text-[13px] text-loss">{error}</p> : null}
    </div>
  )
}

function OpenSegniCard({ board, onDone }: { board: SegniBoard; onDone: () => void }) {
  const [userId, setUserId] = useState<string>('')
  const [kind, setKind] = useState<SegniKind>('X')
  const [bank, setBank] = useState('1000')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const taken = new Set(board.analysts.flatMap((a) => (['X', 'XPT'] as SegniKind[]).filter((k) => a[k]).map((k) => `${a.user_id}-${k}`)))
  const can = userId !== '' && Number(bank.replace(',', '.')) > 0 && !taken.has(`${userId}-${kind}`)
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await openSegni(Number(userId), kind, bank.replace(',', '.'))
      onDone()
    } catch (e) {
      setError(errText(e))
    }
    setBusy(false)
  }
  return (
    <Card className="p-4">
      <p className="text-[14px] font-semibold text-ink">Attiva una progressione Segni</p>
      <p className="mt-1 text-[13px] text-muted">La X parte con soldi veri, la X PT sulla carta: la modalità si cambia poi dal riquadro.</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-3">
        <label className="block">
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
        <label className="block">
          <span className="text-[13px] text-muted">Progressione</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as SegniKind)} className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] text-ink sm:text-[14px]">
            <option value="X">Segni X</option>
            <option value="XPT">Segni X PT</option>
          </select>
        </label>
        <label className="block">
          <span className="text-[13px] text-muted">Cassa iniziale (€)</span>
          <input
            inputMode="decimal"
            value={bank}
            onChange={(e) => setBank(e.target.value)}
            className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] tabular-nums text-ink sm:text-[14px]"
          />
        </label>
      </div>
      {userId !== '' && taken.has(`${userId}-${kind}`) ? <p className="mt-2 text-[13px] text-muted">Già attiva per questo analista.</p> : null}
      <button type="button" className={`${btnPrimary} mt-3`} disabled={!can || busy} onClick={() => void submit()}>
        Attiva
      </button>
      {error ? <p className="mt-2 text-[13px] text-loss">{error}</p> : null}
    </Card>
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
        Contano le giocate con soldi veri in progressione (quella del mese e le Segni; la schedina vale 1). Oltre il tetto si entra solo come eccezione con il motivo. Il
        Diario resta libero.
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

export function EntrySegniCell({ value, mine, onAdd, onRemove }: { value: EntrySegni | null | undefined; mine: boolean; onAdd: () => void; onRemove: () => void }) {
  if (!value) return null
  if (value.state === 'in') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-full bg-brand-tint px-2.5 py-1 text-[13px] font-semibold text-brand">
          In {KIND_LABEL[value.kind]} · {eur(value.stake)}
          {value.paper ? ' (carta)' : ''}
        </span>
        {mine && value.can_remove ? (
          <button type="button" onClick={onRemove} className={`${btnGhost} min-h-9 px-3 text-[13px]`}>
            Togli
          </button>
        ) : null}
      </div>
    )
  }
  if (value.state === 'blocked') return <span className="text-[13px] text-muted">{KIND_LABEL[value.kind]}: {value.reason}</span>
  if (!mine) return null
  return (
    <button type="button" onClick={onAdd} className={`${btnOutline} min-h-9 text-[13px]`}>
      Metti in {KIND_LABEL[value.kind]}
    </button>
  )
}

export function SegniConfirmSheet({ target, onClose, onDone }: { target: SegniTarget; onClose: () => void; onDone: () => void }) {
  const [chk, setChk] = useState<SegniCheck | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [capText, setCapText, capReason] = useCapReason()
  useEffect(() => {
    checkSegni(target.kind, target.entryId, capReason).then(setChk, (e: unknown) => setError(errText(e)))
  }, [target, capReason])
  const confirm = async () => {
    setBusy(true)
    setError(null)
    try {
      await addSegni(target.kind, target.entryId, capReason)
      onDone()
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }
  return (
    <Sheet
      title={`Metti in ${KIND_LABEL[target.kind]}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!chk?.ok || busy} onClick={() => void confirm()}>
            Conferma
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            Annulla
          </button>
        </>
      }
    >
      <p className="mt-1 text-[14px] font-semibold">{target.game}</p>
      {chk ? (
        <>
          <p className="text-[13px] text-muted">
            {chk.market_label} a {quotaText(chk.quota)} ({chk.bookmaker ?? 'book n.d.'}) · ore {hour(chk.kickoff)}
            {chk.mode === 'carta' ? ' · sulla carta' : ''}
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <div className="rounded-2xl bg-surface-2 p-3">
              <p className="text-[13px] text-muted">Puntata (ciclo {chk.cycle}, base {eur(chk.cycle_base)})</p>
              <p className="text-[20px] font-semibold tabular-nums text-brand">{eur(chk.stake)}</p>
              {chk.stake_capped ? <p className="mt-0.5 text-[12px] text-muted">Ridotta dal tetto del 10% (catena {eur(chk.chain_stake)})</p> : null}
            </div>
            <div className="rounded-2xl bg-surface-2 p-3">
              <p className="text-[13px] text-muted">Vincita possibile</p>
              <p className="text-[20px] font-semibold tabular-nums text-brand">{eur(chk.potential_win, true)}</p>
            </div>
          </div>
          <ul className="mt-3 space-y-1.5">
            {chk.checks.map((c) => (
              <li key={c.key} className="flex items-start gap-2 text-[14px]">
                <span aria-hidden className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[12px] font-bold ${c.ok ? 'bg-win-bg text-win' : 'bg-loss-bg text-loss'}`}>
                  {c.ok ? '✓' : '✕'}
                </span>
                <span>
                  {c.label}
                  <span className="sr-only">{c.ok ? ' (ok)' : ' (non passa)'}</span>
                  {!c.ok && c.reason ? <span className="block text-[13px] text-loss">{c.reason}</span> : null}
                </span>
              </li>
            ))}
            {chk.blocked ? <li className="text-[13px] text-loss">{chk.blocked}</li> : null}
          </ul>
          <CapReasonField checks={chk.checks} value={capText} onChange={setCapText} />
          <p className="mt-3 text-[13px] text-muted">
            Cassa {eur(chk.bank)} · in gioco {eur(chk.in_play)} su {eur(chk.exposure_cap)}. La puntata la calcola il tool e non cambia più.
          </p>
        </>
      ) : !error ? (
        <p className="mt-2 text-[14px] text-muted">Controllo le regole…</p>
      ) : null}
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
    </Sheet>
  )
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
