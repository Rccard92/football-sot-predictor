/** Tema Cecchino Lab: dal 05/12/2026 segue i colori del marchio (Campo/Notte). */

export const labCssVars = {
  '--lab-bg': 'var(--c-bg)',
  '--lab-bg-elevated': 'var(--c-surface)',
  '--lab-surface': 'var(--c-surface)',
  '--lab-surface-2': 'var(--c-surface-2)',
  '--lab-border': 'var(--c-border)',
  '--lab-cyan': 'var(--c-brand)',
  '--lab-cyan-dim': 'color-mix(in oklab, var(--c-brand) 15%, transparent)',
  '--lab-ok': 'var(--color-emerald-600)',
  '--lab-warn': 'var(--color-amber-600)',
  '--lab-err': 'var(--color-red-600)',
  '--lab-text': 'var(--c-text)',
  '--lab-muted': 'var(--c-text-muted)',
} as const

export function qualityLabel(status: string): string {
  switch (status) {
    case 'complete':
      return 'Completo'
    case 'complete_with_warnings':
      return 'Completo con warning'
    case 'partial':
      return 'Parziale'
    case 'error':
      return 'Errore'
    case 'poor':
      return 'Scarso'
    default:
      return status || '—'
  }
}
