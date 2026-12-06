/** Verdetto della forma nell'elenco a sinistra (correzioni di Giovanni del 06/12/2026, punto 9): sostituisce il badge
 *  FACILE / MEDIO / DURO. «[VERDETTO] ▲ x ● y ▼ z» = punti presi contro avversarie più forti, alla pari, più deboli.
 *  Il dettaglio è un riquadro a comparsa: si apre passando il mouse sul badge (sul telefono toccandolo), appena sotto
 *  la riga e sopra l'elenco; si chiude togliendo il mouse (sul telefono toccando fuori). Non sposta le righe sotto e
 *  resta largo quanto la riga, quindi non tocca la scheda di destra. Mai rosso: è una lente, non blocca nulla. */
import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import { createPortal } from 'react-dom'
import type { FormVerdict, FormVerdictCode, TableGame } from '../../lib/analystJournalApi'

const VERDICT_STYLE: Record<FormVerdictCode, { background: string; color: string; borderColor: string }> = {
  calendario_tosto: { background: '#E2ECF8', color: '#1F4F8A', borderColor: '#A9C4E6' },
  cruda_verita: { background: '#FFFFFF', color: '#777777', borderColor: '#D0D0D0' },
  punti_veri: { background: '#D9EFE0', color: '#1D6B3A', borderColor: '#9FD1B0' },
  specchio_allodole: { background: '#FDEBD3', color: '#9A5A00', borderColor: '#F0C383' },
  punti_misti: { background: '#EEEEEA', color: '#555555', borderColor: '#D6D6CF' },
  nd: { background: '#F1F5F9', color: '#94A3B8', borderColor: '#E2E8F0' },
}

const LEVEL_SIGN = { strong: '▲', even: '●', weak: '▼' } as const
const POINTS = { V: 3, N: 1, P: 0 } as const

/** «8 dei 10 punti contro avversarie più deboli», con «nessuna gara contro più forti» se serve */
function verdictPhrase(v: FormVerdict, results: TableGame[]): string {
  if (v.code === 'nd' || v.points == null || v.up == null || v.even == null || v.down == null) return 'Verdetto n.d.: servono 5 gare con il livello dell’avversaria.'
  const strongGames = results.filter((g) => g.level === 'strong').length
  const main = v.down > v.up + v.even ? `${v.down} dei ${v.points} punti contro avversarie più deboli` : `${v.up + v.even} dei ${v.points} punti contro avversarie più forti o alla pari`
  return strongGames ? main : `${main} · nessuna gara contro più forti`
}

function ppg(v: number): string {
  const t = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return v > 0 ? `+${t}` : v < 0 ? `−${t}` : t
}

function ddmm(iso: string | null): string {
  if (!iso) return '—'
  const [, m, d] = iso.split('-')
  return `${d}/${m}`
}

export function FormVerdictBadge({
  verdict,
  results,
  team,
  where,
  strength,
}: {
  verdict: FormVerdict
  results: TableGame[]
  team: string
  where: string
  strength: number | null | undefined
}) {
  const [open, setOpen] = useState(false)
  // il riquadro sta sopra la pagina (portale), ancorato sotto la riga: una riga sbiadita (gara iniziata) o la riga
  // dopo non lo coprono mai
  const [box, setBox] = useState<{ top: number; left: number; width: number } | null>(null)
  const anchor = useRef<HTMLSpanElement>(null)
  const show = () => {
    const el = anchor.current
    const row = (el?.closest('[data-forma-riga]') as HTMLElement | null) ?? el
    if (row) {
      const r = row.getBoundingClientRect()
      setBox({ top: r.bottom + 4, left: r.left, width: r.width })
    }
    setOpen(true)
  }
  useEffect(() => {
    if (!open) return
    const close = () => setOpen(false)
    document.addEventListener('click', close)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('click', close)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [open])
  const style = VERDICT_STYLE[verdict.code] ?? VERDICT_STYLE.nd
  const nd = verdict.code === 'nd'
  const onClick = (e: MouseEvent) => {
    // sul telefono il tocco apre il dettaglio e non seleziona la partita
    e.stopPropagation()
    e.preventDefault()
    show()
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.stopPropagation()
      e.preventDefault()
      if (open) setOpen(false)
      else show()
    }
    if (e.key === 'Escape') setOpen(false)
  }
  return (
    <>
      <span
        ref={anchor}
        role="button"
        tabIndex={0}
        aria-expanded={open}
        aria-label={`Verdetto della forma: ${verdict.label}`}
        className="inline-flex cursor-help items-center gap-1 whitespace-nowrap rounded border px-1 text-[10px] font-semibold leading-4"
        style={style}
        onMouseEnter={show}
        onMouseLeave={() => setOpen(false)}
        onClick={onClick}
        onKeyDown={onKey}
        data-testid="verdetto-forma"
        data-code={verdict.code}
      >
        <span>{verdict.label}</span>
        {nd ? null : (
          <span className="font-medium tabular-nums">
            ▲ {verdict.up} ● {verdict.even} ▼ {verdict.down}
          </span>
        )}
      </span>
      {open && box
        ? createPortal(
        <span
          role="tooltip"
          className="fixed z-[70] block rounded-lg border border-slate-200 bg-white p-2 text-left text-[12px] font-normal normal-case leading-4 tracking-normal text-slate-700 shadow-lg"
          style={{ top: box.top, left: Math.max(4, box.left), width: Math.min(box.width, window.innerWidth - 8) }}
          onClick={(e) => e.stopPropagation()}
          data-testid="verdetto-dettaglio"
        >
          <span className="block text-[13px] font-semibold text-slate-900">
            {team} · {where} · {verdict.label}
          </span>
          <span className="mt-0.5 block">{verdictPhrase(verdict, results)}</span>
          <span className="mt-1 block">
            {results.slice(-5).map((g, i) => (
              <span key={i} className="grid grid-cols-[38px_minmax(0,1fr)_34px_14px_44px_22px] items-center gap-x-1 py-px tabular-nums">
                <span className="text-slate-500">{ddmm(g.date)}</span>
                <span className="truncate">{g.opponent ?? '?'}</span>
                <span className="text-slate-500">{g.opponent_rank_at ? `${g.opponent_rank_at}ª` : '—'}</span>
                <span>{g.level ? LEVEL_SIGN[g.level] : '·'}</span>
                <span>
                  {g.ft ?? '—'} {g.ft_outcome ?? ''}
                </span>
                <span className="text-right font-semibold">{g.ft_outcome ? POINTS[g.ft_outcome] : '—'}</span>
              </span>
            ))}
          </span>
          <span className="mt-1 block text-[11px] text-slate-400">
            Posizione e forza alla data · forza media avversarie {strength != null ? ppg(strength) : 'n.d.'} punti a partita
          </span>
        </span>,
            document.body,
          )
        : null}
    </>
  )
}
