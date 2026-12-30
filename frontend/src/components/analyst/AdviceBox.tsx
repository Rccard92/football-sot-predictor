import { useEffect, useState } from 'react'
import { getAdvice, type ToolAdvice } from '../../lib/analystJournalApi'
import { C } from './diarioFormat'

/** «Consigli del tool» (Word unico del 30/12/2026, punto 12): sopra il pulsante di salvataggio, tutti gli avvisi
 *  insieme e la probabilità corretta. Informano e basta: niente è obbligatorio e niente blocca. */

const p1 = (v: number) => `${v.toLocaleString('it-IT', { maximumFractionDigits: 1 })}%`
const dm = (iso: string) => iso.slice(0, 10).split('-').reverse().slice(0, 2).join('/')

/** «71,2% (1.240 casi dal 21/09 al 29/12)» oppure «n.d. (87 casi, ne servono 200)». */
export function correctedText(p: NonNullable<ToolAdvice['probability']>): string {
  if (p.pct === null) return p.n ? `n.d. (${p.n} casi, ne servono 200)` : 'n.d.'
  const n = String(p.n).replace(/\B(?=(\d{3})+(?!\d))/g, '.')
  return `${p1(p.pct)} (${n} casi${p.from && p.to ? ` dal ${dm(p.from)} al ${dm(p.to)}` : ''})`
}

/** Consigli per il segno e la quota scritti adesso; null finché non ci sono. */
export function useAdvice(todayFixtureId: number, marketKey: string, quota: number | null): ToolAdvice | null {
  const want = `${todayFixtureId}|${marketKey}|${quota ?? ''}`
  const [got, setGot] = useState<{ key: string; advice: ToolAdvice | null } | null>(null)
  useEffect(() => {
    if (!marketKey) return
    let alive = true
    const t = window.setTimeout(() => {
      getAdvice(todayFixtureId, marketKey, quota).then(
        (r) => alive && setGot({ key: want, advice: r.advice }),
        () => alive && setGot({ key: want, advice: null }),
      )
    }, 350)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [todayFixtureId, marketKey, quota, want])
  return got && got.key === want ? got.advice : null
}

export function AdviceBox({ advice, extra = [], title = 'Consigli del tool' }: { advice: ToolAdvice | null; extra?: { key: string; text: string }[]; title?: string }) {
  const items = [...(advice?.items ?? []), ...extra.map((x) => ({ ...x, tone: 'yellow' as const }))]
  const prob = advice?.probability ?? null
  if (!items.length && !prob) return null
  return (
    <section className="space-y-1.5 rounded-xl border border-slate-200 p-3" aria-label={title} data-testid="consigli-del-tool">
      <p className="text-[13px] font-semibold text-slate-800">
        {title} <span className="font-normal text-slate-400">· informano, non bloccano</span>
      </p>
      {items.map((x, i) => (
        <p
          key={`${x.key}-${i}`}
          className="rounded-lg px-2.5 py-1.5 text-[13px]"
          style={x.tone === 'red' ? { color: C.loss.text, background: C.loss.bg } : { color: C.warn.text, background: C.warn.bg }}
        >
          {x.text}
        </p>
      ))}
      {prob ? (
        <p className="text-[13px] text-slate-700">
          Probabilità del tool <b className="tabular-nums">{p1(prob.tool_pct)}</b> · probabilità corretta <b className="tabular-nums">{correctedText(prob)}</b>
        </p>
      ) : null}
    </section>
  )
}
