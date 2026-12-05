/**
 * Progress ring 0–100 per Indice di Acquistabilità V3.6.
 * Colore semaforico dallo score; classLabel solo da item.class persistita (mai ricalcolata).
 */

export type PurchasabilityScoreRingSize = 'sm' | 'md' | 'lg'

export type PurchasabilityScoreRingProps = {
  score: number | null | undefined
  /** Classe qualitativa già persistita (es. item.class). Non ricalcolare. */
  classLabel?: string | null
  size?: PurchasabilityScoreRingSize
  /** Label accessibile / testo accanto (default: Acquistabilità). */
  title?: string
  unavailableMessage?: string
  testId?: string
  /** Testo sotto il numero (default "/100"); "%" per una probabilita' 0-100. */
  suffix?: string
}

/** Colore stroke/tint da fasce score (allineate CLASS_THRESHOLDS backend). Non ricalcola class. */
export function scoreSemaphorePalette(score: number): {
  stroke: string
  tint: string
  track: string
} {
  if (score < 40) {
    return { stroke: 'var(--color-red-600)', tint: 'color-mix(in oklab, var(--color-red-600) 9%, transparent)', track: 'var(--color-red-200)' }
  }
  if (score < 50) {
    return { stroke: 'var(--color-orange-600)', tint: 'color-mix(in oklab, var(--color-orange-600) 9%, transparent)', track: 'var(--color-orange-200)' }
  }
  if (score < 60) {
    return { stroke: 'var(--color-yellow-600)', tint: 'color-mix(in oklab, var(--color-yellow-600) 9%, transparent)', track: 'var(--color-yellow-200)' }
  }
  if (score < 70) {
    return { stroke: 'var(--color-lime-600)', tint: 'color-mix(in oklab, var(--color-lime-600) 9%, transparent)', track: 'var(--color-lime-200)' }
  }
  return { stroke: 'var(--color-green-600)', tint: 'color-mix(in oklab, var(--color-green-600) 9%, transparent)', track: 'var(--color-green-200)' }
}

const SIZE_MAP: Record<PurchasabilityScoreRingSize, { dim: number; stroke: number; num: string }> = {
  sm: { dim: 52, stroke: 4, num: 'text-sm' },
  md: { dim: 64, stroke: 5, num: 'text-base' },
  lg: { dim: 80, stroke: 6, num: 'text-xl' },
}

export function PurchasabilityScoreRing({
  score,
  classLabel,
  size = 'lg',
  title = 'Acquistabilità',
  unavailableMessage = 'Indice V3.6 non disponibile',
  testId = 'purchasability-score-ring',
  suffix = '/100',
}: PurchasabilityScoreRingProps) {
  const hasScore = score != null && !Number.isNaN(Number(score))
  const clamped = hasScore ? Math.max(0, Math.min(100, Number(score))) : 0
  const rounded = hasScore ? Math.round(Number(score)) : null
  const { dim, stroke, num } = SIZE_MAP[size]
  const r = (dim - stroke) / 2
  const c = 2 * Math.PI * r
  const offset = hasScore ? c * (1 - clamped / 100) : c
  const palette = hasScore
    ? scoreSemaphorePalette(clamped)
    : { stroke: 'var(--color-slate-400)', tint: 'color-mix(in oklab, var(--color-slate-400) 6%, transparent)', track: 'var(--color-slate-200)' }

  const aria = hasScore
    ? `${title} ${rounded}${suffix === '%' ? '%' : ' su 100'}${classLabel ? `, ${classLabel}` : ''}`
    : unavailableMessage

  return (
    <div
      className="flex max-w-full flex-col items-start gap-2 sm:flex-row sm:items-center sm:gap-3"
      aria-label={aria}
      data-testid={testId}
    >
      <div
        className="relative shrink-0 overflow-hidden rounded-full"
        style={{ width: dim, height: dim, backgroundColor: palette.tint }}
        role="img"
        aria-label={hasScore ? (suffix === '%' ? `${rounded}%` : `${rounded} su 100`) : 'N/D'}
      >
        <svg width={dim} height={dim} viewBox={`0 0 ${dim} ${dim}`} aria-hidden>
          <circle
            cx={dim / 2}
            cy={dim / 2}
            r={r}
            fill="none"
            style={{ stroke: palette.track }}
            strokeWidth={stroke}
          />
          <circle
            cx={dim / 2}
            cy={dim / 2}
            r={r}
            fill="none"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={offset}
            transform={`rotate(-90 ${dim / 2} ${dim / 2})`}
            style={{ stroke: palette.stroke, transition: 'stroke-dashoffset 0.35s ease-out' }}
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span
            className={`font-semibold tabular-nums leading-none text-slate-900 ${num}`}
            data-testid={`${testId}-score`}
          >
            {hasScore ? rounded : 'N/D'}
          </span>
          {hasScore ? (
            <span className="text-[10px] font-medium text-slate-500">{suffix}</span>
          ) : null}
        </div>
      </div>
      <div className="min-w-0 max-w-full space-y-0.5">
        <p className="break-words text-[10px] font-semibold uppercase tracking-wide text-slate-400">
          {title}
        </p>
        {hasScore && classLabel ? (
          <p
            className="break-words text-sm font-semibold text-slate-800"
            data-testid={`${testId}-class`}
          >
            {classLabel}
          </p>
        ) : null}
        {!hasScore ? (
          <p className="text-sm text-slate-500" data-testid={`${testId}-unavailable`}>
            {unavailableMessage}
          </p>
        ) : null}
      </div>
    </div>
  )
}
