/** Aggiunte di Giocate per le Progressioni (P2, P2b, P2c, P2d): carta dell'esposizione, «Come funziona», colonna
 *  «Progressione» di ogni giocata, riquadro di conferma con i 5 controlli e riquadro del motivo per togliere.
 *  Il server rifà i 5 controlli: il pulsante spento non basta. */

import { useEffect, useState } from 'react'
import {
  addEntry,
  checkAdd,
  eur,
  quotaText,
  removeEntry,
  type AddCheck,
  type EntryProgression,
  type ProgSummary,
} from '../../lib/progressionApi'
import { T, comma } from './progressionTexts'
import { Bar, btnGhost, btnOutline, btnDanger, btnPrimary, Card, Sheet } from './ui'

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

type Target = { progressionId: number; entryId: number; game: string; sign: string }

export function ConfirmAddSheet({ target, onClose, onDone }: { target: Target; onClose: () => void; onDone: () => void }) {
  const [chk, setChk] = useState<AddCheck | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    checkAdd(target.progressionId, target.entryId).then(setChk, (e: unknown) => setError(errText(e)))
  }, [target])

  const confirm = async () => {
    setBusy(true)
    setError(null)
    try {
      await addEntry(target.progressionId, target.entryId)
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
          <p className="mt-3 text-[13px] text-muted">
            {T.exposureAfter}: {eur(chk.exposure_before)} + {eur(chk.stake)} = <b className="text-ink">{eur(chk.exposure_after)}</b> su {eur(chk.exposure_cap)}
          </p>
          {chk.reference_bank ? (
            <p className="mt-1 text-[13px] text-muted">
              Cassa di riferimento {eur(chk.reference_bank)} · massimo {eur(chk.calo_peak)} · calo attuale {comma(chk.calo_pct)}%
            </p>
          ) : null}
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
      await removeEntry(target.progressionId, target.entryId, reason.trim())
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
