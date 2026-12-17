/** Aggiunte di Giocate per le Progressioni (P2, P2b, P2c, P2d): carta dell'esposizione, «Come funziona», colonna
 *  «Progressione» di ogni giocata, riquadro di conferma con i 5 controlli e riquadro del motivo per togliere.
 *  Il server rifà i 5 controlli: il pulsante spento non basta. */

import { useEffect, useState } from 'react'
import {
  addCombo,
  addEntry,
  checkAdd,
  checkCombo,
  eur,
  quotaText,
  removeCombo,
  removeEntry,
  type AddCheck,
  type ComboCheck,
  type EntryCombo,
  type EntryProgression,
  type ProgSummary,
} from '../../lib/progressionApi'
import { T, comma } from './progressionTexts'
import { Bar, btnGhost, btnOutline, btnDanger, btnPrimary, Card, Sheet } from './ui'

function CheckList({ checks, blocked }: { checks: AddCheck['checks']; blocked: string | null }) {
  return (
    <ul className="mt-3 space-y-1.5">
      {checks.map((c) => (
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
      {blocked ? <li className="text-[13px] text-loss">{blocked}</li> : null}
    </ul>
  )
}

/** Oltre il tetto di giocate al giorno (risposta 5 di Giovanni, 17/12/2026): la giocata entra solo come eccezione,
 *  con il motivo scritto. Il campo compare solo quando il controllo lo permette; il server rifà il controllo. */
export function CapReasonField({ checks, value, onChange }: { checks: { key: string; overridable?: boolean }[]; value: string; onChange: (v: string) => void }) {
  if (!checks.some((c) => c.key === 'day_count' && c.overridable)) return null
  return (
    <label className="mt-3 block">
      <span className="text-[13px] font-medium text-ink">Motivo per giocare oltre il tetto del giorno</span>
      <textarea
        rows={2}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Almeno 5 caratteri: la giocata entra come eccezione"
        className="mt-1 w-full rounded-xl border border-line bg-surface px-3 py-2 text-[16px] text-ink placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
      />
    </label>
  )
}

/** Il motivo si manda al server mezzo secondo dopo l'ultimo tasto, e solo da 5 caratteri in su. */
export function useCapReason(): [string, (v: string) => void, string | null] {
  const [text, setText] = useState('')
  const [sent, setSent] = useState<string | null>(null)
  useEffect(() => {
    const t = window.setTimeout(() => setSent(text.trim().length >= 5 ? text.trim() : null), 500)
    return () => window.clearTimeout(t)
  }, [text])
  return [text, setText, sent]
}

/** Puntata e vincita possibile: uguali per singola e schedina. */
function StakeBoxes({ chk }: { chk: AddCheck | ComboCheck }) {
  return (
    <div className="mt-3 grid grid-cols-2 gap-2">
      <div className="rounded-2xl bg-surface-2 p-3">
        <p className="text-[13px] text-muted">{T.stakeLabel(chk.pct)}</p>
        <p className="text-[20px] font-semibold tabular-nums text-brand">{eur(chk.stake)}</p>
        {chk.stake_formula ? <p className="mt-0.5 text-[12px] leading-snug text-muted">{chk.stake_formula}</p> : null}
      </div>
      <div className="rounded-2xl bg-surface-2 p-3">
        <p className="text-[13px] text-muted">{T.winLabel}</p>
        <p className="text-[20px] font-semibold tabular-nums text-brand">{eur(chk.potential_win, true)}</p>
      </div>
    </div>
  )
}

function BankLines({ chk }: { chk: AddCheck | ComboCheck }) {
  return (
    <>
      <p className="mt-3 text-[13px] text-muted">
        {T.exposureAfter}: {eur(chk.exposure_before)} + {eur(chk.stake)} = <b className="text-ink">{eur(chk.exposure_after)}</b> su {eur(chk.exposure_cap)}
      </p>
      {chk.reference_bank ? (
        <p className="mt-1 text-[13px] text-muted">
          Cassa disponibile {eur(chk.reference_bank)}
          {chk.bank_after_stake ? (
            <>
              {' '}→ <b className="text-ink">{eur(chk.bank_after_stake)}</b> dopo la conferma
            </>
          ) : null}{' '}
          · calo attuale {comma(chk.calo_pct)}%
        </p>
      ) : null}
    </>
  )
}

/** Conferma della schedina da 2 gare: quota totale modificabile, la puntata la ricalcola il server. */
export function ConfirmComboSheet({ picks, onClose, onDone }: { picks: ComboPick[]; onClose: () => void; onDone: () => void }) {
  const [chk, setChk] = useState<ComboCheck | null>(null)
  const [quota, setQuota] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState(true)
  const [capText, setCapText, capReason] = useCapReason()
  const pid = picks[0].progressionId
  useEffect(() => {
    let alive = true
    // mentre si scrive si aspetta mezzo secondo: una richiesta sola, non una per tasto
    const t = window.setTimeout(
      () => {
        checkCombo(pid, picks.map((p) => p.entryId), quota, capReason).then(
          (c) => {
            if (!alive) return
            setChk(c)
            setError(null)
            setPending(false)
          },
          (e: unknown) => {
            if (!alive) return
            setError(errText(e))
            setPending(false)
          },
        )
      },
      quota === null ? 0 : 500,
    )
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [pid, picks, quota, capReason])

  const confirm = async () => {
    setBusy(true)
    setError(null)
    try {
      await addCombo(pid, picks.map((p) => p.entryId), quota, capReason)
      onDone()
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }

  return (
    <Sheet
      title={T.comboTitle}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!chk?.ok || pending || busy || !!error} onClick={() => void confirm()}>
            {T.confirm}
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            {T.cancel}
          </button>
        </>
      }
    >
      <ul className="mt-2 space-y-1.5">
        {(chk?.legs ?? []).map((l) => (
          <li key={l.entry_id}>
            <p className="text-[14px] font-semibold">
              {l.home_team} – {l.away_team}
            </p>
            <p className="text-[13px] text-muted">{T.confirmLine(l.market_label, quotaText(l.quota), hour(l.kickoff))}</p>
          </li>
        ))}
      </ul>
      {chk ? (
        <>
          <label className="mt-3 block">
            <span className="text-[13px] font-medium text-ink">{T.comboQuota}</span>
            <input
              inputMode="decimal"
              value={quota ?? quotaText(chk.quota_product)}
              onChange={(e) => {
                setPending(true)
                setQuota(e.target.value)
              }}
              className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] font-semibold tabular-nums text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
            />
            <span className="mt-1 block text-[13px] text-muted">{T.comboQuotaHint(quotaText(chk.quota_product))}</span>
          </label>
          <div className={pending ? 'opacity-50' : ''}>
            <StakeBoxes chk={chk} />
            <CheckList checks={chk.checks} blocked={chk.blocked} />
            <BankLines chk={chk} />
          </div>
          <CapReasonField checks={chk.checks} value={capText} onChange={setCapText} />
          <p className="mt-2 text-[13px] text-muted">{T.comboNote}</p>
        </>
      ) : !error ? (
        <p className="mt-2 text-[14px] text-muted">Controllo le regole…</p>
      ) : null}
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
    </Sheet>
  )
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : 'Errore'
}

function hour(iso: string | null): string {
  return iso ? new Date(iso).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }) : 'n.d.'
}

/** Sottotitolo, esposizione di oggi e «Come funziona» sopra l'elenco delle giocate. */
export function GiocateProgressionHeader({ prog }: { prog: ProgSummary | null }) {
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="space-y-3">
        <p className="text-[14px] text-muted">{T.giocateSubtitle}</p>
        {prog ? (
          <Card className="p-4">
            <p className="text-[13px] font-medium text-muted">{T.exposureTitle}</p>
            <p className="mt-1 text-[14px] text-ink">
              <b className="text-[20px] tabular-nums">{eur(prog.exposure)}</b> <span className="text-muted">{T.exposureOf(eur(prog.exposure_cap))}</span>
            </p>
            <div className="mt-2">
              <Bar value={Number(prog.exposure_cap) ? Number(prog.exposure) / Number(prog.exposure_cap) : 0} label={T.exposureTitle} />
            </div>
            <p className="mt-1.5 text-[13px] text-muted">{T.exposureSub(eur(prog.reference_bank ?? prog.bank_morning), prog.pct, eur(prog.next_stake))}</p>
          </Card>
        ) : null}
      </div>
      <Card className="p-4">
        <p className="text-[14px] font-semibold text-ink">{T.howTitle}</p>
        <p className="mt-1 text-[14px] text-muted">{T.how}</p>
      </Card>
    </div>
  )
}

type CellProps = {
  value: EntryProgression | null | undefined
  mine: boolean
  onAdd: () => void
  onRemove: () => void
}

/** Colonna «Progressione» (P2-4…P2-7). Fuori dal pulsante della riga: su telefono diventa una riga di azioni. */
export function EntryProgressionCell({ value, mine, onAdd, onRemove }: CellProps) {
  if (!value || value.state === 'none') return null
  if (value.state === 'in') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-full bg-brand-tint px-2.5 py-1 text-[13px] font-semibold text-brand">{T.inProg(eur(value.stake))}</span>
        {mine && value.can_remove ? (
          <button type="button" onClick={onRemove} className={`${btnGhost} min-h-9 px-3 text-[13px]`}>
            {T.remove}
          </button>
        ) : null}
      </div>
    )
  }
  if (value.state === 'started') return <span className="text-[13px] text-muted">{T.started}</span>
  if (value.state === 'blocked') return <span className="text-[13px] text-muted">{value.reason}</span>
  if (!mine) return null
  return (
    <button type="button" onClick={onAdd} className={`${btnOutline} min-h-9 text-[13px]`}>
      {T.put}
    </button>
  )
}

/** rowId: schedina (12/12/2026); altrimenti la giocata singola */
type Target = { progressionId: number; entryId: number; game: string; sign: string; rowId?: number }

/** Gara scelta per la schedina. */
export type ComboPick = { progressionId: number; entryId: number; game: string; sign: string }

/** Schedine della giocata e pulsante per sceglierla (12/12/2026). Una giocata già singola può stare in una schedina. */
export function EntryComboCell({
  value,
  mine,
  picked,
  full,
  onPick,
  onRemove,
}: {
  value: EntryProgression | null | undefined
  mine: boolean
  picked: boolean
  /** due gare già scelte */
  full: boolean
  onPick: () => void
  onRemove: (c: EntryCombo) => void
}) {
  if (!value) return null
  return (
    <>
      {(value.combos ?? []).map((c) => (
        <div key={c.row_id} className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-brand-tint px-2.5 py-1 text-[13px] font-semibold text-brand">{T.comboIn(c.with, eur(c.stake))}</span>
          {mine && c.can_remove ? (
            <button type="button" onClick={() => onRemove(c)} className={`${btnGhost} min-h-9 px-3 text-[13px]`}>
              {T.comboRemove}
            </button>
          ) : null}
        </div>
      ))}
      {mine && value.can_combo ? (
        <button
          type="button"
          aria-pressed={picked}
          disabled={full && !picked}
          onClick={onPick}
          className={`${picked ? btnPrimary : btnGhost} min-h-9 px-3 text-[13px]`}
        >
          {picked ? T.comboPicked : T.comboPick}
        </button>
      ) : null}
    </>
  )
}

/** Barra in basso mentre si scelgono le due gare. */
export function ComboBar({ picks, onClear, onCreate }: { picks: ComboPick[]; onClear: () => void; onCreate: () => void }) {
  if (!picks.length) return null
  return (
    <div className="sticky bottom-3 z-30 rounded-2xl border border-line bg-surface p-3 shadow-lift">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex-1 basis-56">
          <p className="text-[13px] font-semibold text-brand">{picks.length === 1 ? T.comboBarOne : T.comboBarTwo}</p>
          {picks.map((p) => (
            <p key={p.entryId} className="truncate text-[14px] text-ink">
              {p.game} <span className="text-muted">· {p.sign}</span>
            </p>
          ))}
        </div>
        <div className="flex gap-2">
          <button type="button" className={btnGhost} onClick={onClear}>
            {T.cancel}
          </button>
          <button type="button" className={btnPrimary} disabled={picks.length !== 2} onClick={onCreate}>
            {T.comboCreate}
          </button>
        </div>
      </div>
    </div>
  )
}

export function ConfirmAddSheet({ target, onClose, onDone }: { target: Target; onClose: () => void; onDone: () => void }) {
  const [chk, setChk] = useState<AddCheck | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [capText, setCapText, capReason] = useCapReason()
  useEffect(() => {
    checkAdd(target.progressionId, target.entryId, capReason).then(setChk, (e: unknown) => setError(errText(e)))
  }, [target, capReason])

  const confirm = async () => {
    setBusy(true)
    setError(null)
    try {
      await addEntry(target.progressionId, target.entryId, capReason)
      onDone()
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }

  return (
    <Sheet
      title={T.confirmTitle}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!chk?.ok || busy} onClick={() => void confirm()}>
            {T.confirm}
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            {T.cancel}
          </button>
        </>
      }
    >
      <p className="mt-1 text-[14px] font-semibold">{target.game}</p>
      {chk ? (
        <>
          <p className="text-[13px] text-muted">{T.confirmLine(chk.market_label, quotaText(chk.quota), hour(chk.kickoff))}</p>
          <StakeBoxes chk={chk} />
          <CheckList checks={chk.checks} blocked={chk.blocked} />
          <CapReasonField checks={chk.checks} value={capText} onChange={setCapText} />
          <BankLines chk={chk} />
          <p className="mt-2 text-[13px] text-muted">{T.confirmNote}</p>
        </>
      ) : !error ? (
        <p className="mt-2 text-[14px] text-muted">Controllo le regole…</p>
      ) : null}
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
    </Sheet>
  )
}

export function RemoveSheet({ target, onClose, onDone }: { target: Target; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const ok = reason.trim().length >= 5
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      if (target.rowId !== undefined) await removeCombo(target.progressionId, target.rowId, reason.trim())
      else await removeEntry(target.progressionId, target.entryId, reason.trim())
      onDone()
    } catch (e) {
      setError(errText(e))
      setBusy(false)
    }
  }
  return (
    <Sheet
      title={T.removeTitle}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnDanger} flex-1`} disabled={!ok || busy} onClick={() => void submit()}>
            {T.removeButton}
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            {T.cancel}
          </button>
        </>
      }
    >
      <p className="mt-1 text-[14px] text-muted">
        {target.game} · {target.sign}
      </p>
      <label className="mt-3 block text-[13px] font-medium text-ink" htmlFor="prog-remove-reason">
        {T.removeReason}
      </label>
      <textarea
        id="prog-remove-reason"
        rows={3}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        placeholder={T.removePlaceholder}
        className="mt-1 w-full rounded-xl border border-line bg-surface px-3 py-2 text-[16px] text-ink placeholder:text-muted focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
      />
      <p className="mt-2 text-[13px] text-muted">{T.removeNote}</p>
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
    </Sheet>
  )
}

export type { Target as ProgressionTarget }
