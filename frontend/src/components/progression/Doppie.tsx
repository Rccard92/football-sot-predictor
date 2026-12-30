/** Word unico di Giovanni del 30/12/2026: avvisi che non bloccano, etichetta «PROVA» e riquadro «Doppie». */

import { eur, type DoppieStats, type Warn } from '../../lib/progressionApi'
import { Card } from './ui'

const TONE: Record<Warn['tone'], string> = { yellow: 'bg-warn-bg text-warn', red: 'bg-loss-bg text-loss' }

/** Avvisi gialli e rossi: informano, il pulsante di conferma resta acceso. */
export function WarnList({ items, className = '' }: { items?: Warn[] | null; className?: string }) {
  if (!items?.length) return null
  return (
    <ul className={`space-y-1.5 ${className}`} role="status">
      {items.map((w, i) => (
        <li key={`${w.key}-${i}`} className={`rounded-xl px-3 py-2 text-[13px] font-medium ${TONE[w.tone]}`}>
          {w.text}
        </li>
      ))}
    </ul>
  )
}

/** Etichetta gialla «PROVA»: puntata sulla carta, nessun euro vero. */
export function PaperTag({ text = 'Prova' }: { text?: string }) {
  return <span className="inline-flex shrink-0 whitespace-nowrap rounded-full bg-warn-bg px-2 py-0.5 text-[12px] font-bold uppercase tracking-wide text-warn">{text}</span>
}

const num = (x: number) => x.toLocaleString('it-IT', { maximumFractionDigits: 1 })
export const clvPct = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x * 100).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`

function Item({ label, value, tone, sub }: { label: string; value: string; tone?: string; sub?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-[13px] text-muted">{label}</p>
      <p className={`text-[14px] font-semibold tabular-nums ${tone ?? 'text-ink'}`}>{value}</p>
      {sub ? <p className="text-[13px] text-muted">{sub}</p> : null}
    </div>
  )
}

/** Riquadro fisso «Doppie» (punto 9): giocate del mese, vinte contro attese, euro, CLV medio, aperte ed euro in gioco. */
export function DoppieBox({ d, className = '' }: { d: DoppieStats; className?: string }) {
  const profit = Number(d.profit)
  return (
    <Card className={`overflow-hidden ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-brand-tint px-4 py-3 sm:px-5">
        <h3 className="text-[15px] font-semibold text-ink">Doppie del mese</h3>
        <span className="text-[13px] font-medium text-brand">
          {d.open} di {d.max_open} aperte
        </span>
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-4 py-4 sm:grid-cols-3 sm:px-5">
        <Item label="Giocate" value={String(d.played)} sub={`${d.closed} chiuse · ${d.won} vinte`} />
        <Item label="Vinte contro attese" value={d.expected_wins === null ? 'n.d.' : `${d.won_with_closing} contro ${num(d.expected_wins)}`} />
        <Item label="Utile" value={eur(d.profit, true)} tone={profit > 0 ? 'text-brand' : profit < 0 ? 'text-loss' : undefined} />
        <Item label="CLV medio" value={d.clv_avg === null ? 'n.d.' : `${clvPct(d.clv_avg)} su ${d.clv_n}`} />
        <Item label="Aperte" value={String(d.open)} />
        <Item label="In gioco" value={eur(d.open_stake)} />
      </div>
      <p className="border-t border-line px-4 py-3 text-[13px] text-muted sm:px-5">
        Al massimo {d.max_open} doppie aperte insieme: la successiva si segue sulla carta e non tocca la cassa.
        {d.paper ? ` Sulla carta questo mese: ${d.paper}.` : ''}
      </p>
    </Card>
  )
}
