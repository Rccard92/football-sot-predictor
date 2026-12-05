import { forwardRef, type SVGProps } from 'react'

/** Il simbolo del marchio (proposta C, 05/12/2026): anello a C aperto a destra, tacca sopra e sotto, punto rosso
 *  al centro. Niente tacca interna a sinistra (con quella la C sembrava il simbolo dell'euro).
 *  Disegnato su 40x40: anello r=10, tratto 4, apertura centrata a destra (49 di tratto su 62,8 di circonferenza). */
export const MARK_RING_DASH = '49 13.8'
export const MARK_RING_OFFSET = '-6.9'

type Props = SVGProps<SVGSVGElement> & { title?: string }

export const CecchinoMark = forwardRef<SVGSVGElement, Props>(function CecchinoMark({ title, className, ...rest }, ref) {
  return (
    <svg
      ref={ref}
      viewBox="0 0 40 40"
      className={className}
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
      overflow="visible"
      {...rest}
    >
      <circle
        data-ck="ring"
        cx="20"
        cy="20"
        r="10"
        fill="none"
        strokeWidth="4"
        strokeDasharray={MARK_RING_DASH}
        strokeDashoffset={MARK_RING_OFFSET}
        style={{ stroke: 'var(--c-brand)' }}
      />
      <line data-ck="tick-top" x1="20" y1="11" x2="20" y2="15" strokeWidth="2" style={{ stroke: 'var(--c-brand)' }} />
      <line data-ck="tick-bottom" x1="20" y1="25" x2="20" y2="29" strokeWidth="2" style={{ stroke: 'var(--c-brand)' }} />
      <circle
        data-ck="pulse"
        cx="20"
        cy="20"
        r="3"
        fill="none"
        strokeWidth="1"
        style={{ stroke: 'var(--c-mirino)', opacity: 0, transformBox: 'fill-box', transformOrigin: 'center' }}
      />
      <circle
        data-ck="dot"
        cx="20"
        cy="20"
        r="3"
        style={{ fill: 'var(--c-mirino)', transformBox: 'fill-box', transformOrigin: 'center' }}
      />
    </svg>
  )
})
