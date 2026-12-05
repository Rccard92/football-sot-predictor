import type { CSSProperties, ReactNode } from 'react'

/** La scritta CECCHINO in stile stencil, disegnata a tratti (niente font da scaricare).
 *  Griglia: lettere alte 20 su una tela alta 24, tratto 3,6, ponti stencil di 1,6 tra le parti. */
const S = 3.6 // spessore del tratto
const H = S / 2
const R = 8.2 // raggio delle lettere tonde (C e O): bordo esterno a 10
const Y0 = 2
const Y1 = 22
const CY = 12
const GAP = 1.6 // ponte stencil
const SPACING = 3.5

const rad = (deg: number) => (deg * Math.PI) / 180
const pt = (cx: number, deg: number) => `${(cx + R * Math.cos(rad(deg))).toFixed(2)} ${(CY + R * Math.sin(rad(deg))).toFixed(2)}`
/** arco in senso orario da a1 a a2 (gradi, 0 = destra, 90 = basso) */
const arc = (cx: number, a1: number, a2: number) =>
  `M${pt(cx, a1)}A${R} ${R} 0 ${a2 - a1 > 180 ? 1 : 0} 1 ${pt(cx, a2)}`
const v = (x: number, y1 = Y0, y2 = Y1) => `M${x} ${y1}V${y2}`
const h = (y: number, x1: number, x2: number) => `M${x1} ${y}H${x2}`

type Letter = { width: number; d: (x: number) => string }

const C: Letter = { width: 17.1, d: (x) => `${arc(x + 10, 45, 170)}${arc(x + 10, 190, 315)}` }
const E: Letter = {
  width: 13,
  d: (x) => `${v(x + H)}${h(Y0 + H, x + S + GAP, x + 13)}${h(CY, x + S + GAP, x + 11.5)}${h(Y1 - H, x + S + GAP, x + 13)}`,
}
const HH: Letter = {
  width: 15,
  d: (x) => `${v(x + H)}${v(x + 15 - H)}${h(CY, x + S + GAP, x + 15 - S - GAP)}`,
}
const I: Letter = { width: S, d: (x) => v(x + H) }
const N: Letter = {
  width: 15,
  d: (x) => `${v(x + H)}${v(x + 15 - H)}M${x + S + GAP + 0.2} ${Y0 + 2}L${x + 15 - S - GAP - 0.2} ${Y1 - 2}`,
}
const O: Letter = { width: 20, d: (x) => `${arc(x + 10, -80, 80)}${arc(x + 10, 100, 260)}` }

const LETTERS: Letter[] = [C, E, C, C, HH, I, N, O]

const LAYOUT = (() => {
  let x = 0
  return LETTERS.map((l) => {
    const at = x
    x += l.width + SPACING
    return { letter: l, x: at }
  })
})()

export const WORDMARK_WIDTH = LAYOUT[LAYOUT.length - 1].x + O.width // circa 142,4

export function Wordmark({
  className,
  typing = false,
  title,
}: {
  className?: string
  /** CECCHINO compare lettera per lettera (fine dell'animazione di apertura) */
  typing?: boolean
  title?: string
}): ReactNode {
  return (
    <svg
      viewBox={`-0.5 0 ${(WORDMARK_WIDTH + 1).toFixed(1)} 24`}
      className={`${typing ? 'ck-typing' : ''} ${className ?? ''}`}
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
      fill="none"
      strokeWidth={S}
      strokeLinecap="butt"
      strokeLinejoin="miter"
      style={{ stroke: 'var(--c-brand)' }}
    >
      {LAYOUT.map(({ letter, x }, i) => (
        <path
          key={i}
          className="ck-letter"
          d={letter.d(x)}
          style={{ '--i': i, transformBox: 'fill-box' } as CSSProperties}
        />
      ))}
    </svg>
  )
}
