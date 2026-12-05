import type { ReactNode } from 'react'
import { useThemeMode } from '../lib/theme'

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" className="h-4 w-4" aria-hidden>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden>
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  )
}

/** Interruttore Campo (chiaro) / Notte (scuro). `variant="segmented"` nel menu, `icon` nella barra del telefono. */
export function ThemeToggle({ variant = 'segmented', collapsed = false }: { variant?: 'segmented' | 'icon'; collapsed?: boolean }) {
  const { mode, setMode, toggle } = useThemeMode()

  if (variant === 'icon' || collapsed) {
    const next = mode === 'notte' ? 'Campo (chiaro)' : 'Notte (scuro)'
    return (
      <button
        type="button"
        onClick={toggle}
        aria-label={`Passa al tema ${next}`}
        title={`Tema: ${mode === 'notte' ? 'Notte' : 'Campo'}`}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-surface-2 text-ink transition-colors hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
      >
        {mode === 'notte' ? <MoonIcon /> : <SunIcon />}
      </button>
    )
  }

  const option = (value: 'campo' | 'notte', label: string, icon: ReactNode) => (
    <button
      type="button"
      role="radio"
      aria-checked={mode === value}
      onClick={() => setMode(value)}
      className={`flex min-h-[36px] flex-1 items-center justify-center gap-1.5 rounded-[10px] px-2 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${
        mode === value ? 'bg-surface text-ink shadow-card' : 'text-muted hover:text-ink'
      }`}
    >
      {icon}
      {label}
    </button>
  )
  return (
    <div role="radiogroup" aria-label="Tema" className="flex gap-1 rounded-xl bg-surface-2 p-1">
      {option('campo', 'Campo', <SunIcon />)}
      {option('notte', 'Notte', <MoonIcon />)}
    </div>
  )
}
