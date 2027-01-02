/** Mattoni comuni delle pagine Progressioni: stesse carte della Dashboard, colori del marchio (Campo/Notte). */

import { useEffect, useRef, type ReactNode } from 'react'
import type { ProgStatus, RowState } from '../../lib/progressionApi'
import { T } from './progressionTexts'

export const card = 'rounded-3xl border border-line bg-surface shadow-card'
export const cardTitle = 'text-[13px] font-semibold uppercase tracking-wide text-muted'
export const btnPrimary =
  'inline-flex min-h-11 items-center justify-center rounded-xl bg-cta px-4 text-[14px] font-semibold text-cta-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:opacity-50'
export const btnGhost =
  'inline-flex min-h-11 items-center justify-center rounded-xl border border-line bg-surface px-4 text-[14px] font-semibold text-ink hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:opacity-50'
export const btnOutline =
  'inline-flex min-h-11 items-center justify-center rounded-xl border-2 border-brand px-3 text-[14px] font-semibold text-brand hover:bg-brand-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand'
export const btnDanger =
  'inline-flex min-h-11 items-center justify-center rounded-xl bg-loss px-4 text-[14px] font-semibold text-white hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:opacity-40'

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`${card} ${className}`}>{children}</section>
}

const STATUS_TONE: Record<ProgStatus, string> = {
  attiva: 'bg-win-bg text-win',
  pausa: 'bg-warn-bg text-warn',
  stop: 'bg-loss-bg text-loss',
  chiusa: 'bg-surface-2 text-muted',
}

const SHORT: Record<ProgStatus, string> = { attiva: 'Attiva', pausa: 'In pausa', stop: 'Stop', chiusa: 'Chiusa' }

export function StatusBadge({ status, short = false }: { status: ProgStatus; short?: boolean }) {
  return <span className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-[13px] font-semibold ${STATUS_TONE[status]}`}>{short ? SHORT[status] : T.statusLabels[status]}</span>
}

const ROW_TONE: Record<RowState, string> = {
  vinta: 'bg-win-bg text-win',
  persa: 'bg-loss-bg text-loss',
  in_corso: 'bg-brand-tint text-brand',
  nulla: 'bg-surface-2 text-muted',
}
const ROW_LABEL: Record<RowState, string> = { vinta: 'Vinta', persa: 'Persa', in_corso: 'In corso', nulla: 'Nulla' }

export function OutcomeBadge({ state }: { state: RowState }) {
  return <span className={`inline-flex shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-[13px] font-semibold ${ROW_TONE[state]}`}>{ROW_LABEL[state]}</span>
}

export function Bar({ value, tone = 'bg-brand', label }: { value: number; tone?: string; label: string }) {
  const v = Math.max(0, Math.min(1, value))
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)}>
      <div className={`h-full rounded-full ${tone}`} style={{ width: `${v * 100}%` }} />
    </div>
  )
}

export function Stat({ label, value, sub, tone, children, className = '' }: { label: string; value: string; sub?: string; tone?: string; children?: ReactNode; className?: string }) {
  return (
    <Card className={`p-4 ${className}`}>
      <p className="text-[13px] font-medium text-muted">{label}</p>
      <p className={`mt-1 text-[22px] font-semibold leading-tight tabular-nums ${tone ?? 'text-ink'}`}>{value}</p>
      {children}
      {sub ? <p className="mt-1.5 text-[13px] text-muted">{sub}</p> : null}
    </Card>
  )
}

/** Riquadro: al centro su schermi larghi, foglio che sale dal basso su telefono. Esc e clic fuori chiudono. */
export function Sheet({ title, onClose, children, footer }: { title: string; onClose: () => void; children: ReactNode; footer: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    ref.current?.querySelector<HTMLElement>('button, textarea, input')?.focus()
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center" role="presentation">
      <button type="button" aria-label="Chiudi" className="absolute inset-0 bg-black/45" onClick={onClose} />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative flex max-h-[92vh] w-full flex-col rounded-t-3xl bg-surface text-ink shadow-lift sm:max-w-lg sm:rounded-3xl"
      >
        <div className="overflow-y-auto px-5 pb-3 pt-5">
          <h2 className="text-[18px] font-semibold">{title}</h2>
          {children}
        </div>
        <div className="flex gap-2 border-t border-line px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">{footer}</div>
      </div>
    </div>
  )
}
