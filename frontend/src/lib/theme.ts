/** Tema del marchio (05/12/2026): Campo = chiaro, Notte = scuro. Lo sceglie l'utente; la prima volta si segue
 *  il dispositivo. Lo script in index.html applica il tema prima del primo disegno (niente lampo bianco). */

import { useCallback, useEffect, useState } from 'react'

export type ThemeMode = 'campo' | 'notte'

export const THEME_STORAGE_KEY = 'cecchino-mode'
const THEME_EVENT = 'cecchino-mode-change'

/** colore della barra del browser sul telefono, uguale allo sfondo della pagina */
const THEME_COLOR: Record<ThemeMode, string> = { campo: '#F6F6F2', notte: '#0A120E' }

export function currentMode(): ThemeMode {
  if (typeof document === 'undefined') return 'campo'
  return document.documentElement.getAttribute('data-mode') === 'notte' ? 'notte' : 'campo'
}

export function applyMode(mode: ThemeMode): void {
  document.documentElement.setAttribute('data-mode', mode)
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEME_COLOR[mode])
  try {
    localStorage.setItem(THEME_STORAGE_KEY, mode)
  } catch {
    // navigazione privata: il tema vale solo per questa pagina
  }
  window.dispatchEvent(new CustomEvent<ThemeMode>(THEME_EVENT, { detail: mode }))
}

export function useThemeMode(): { mode: ThemeMode; setMode: (m: ThemeMode) => void; toggle: () => void } {
  const [mode, setModeState] = useState<ThemeMode>(currentMode)

  useEffect(() => {
    const onChange = () => setModeState(currentMode())
    window.addEventListener(THEME_EVENT, onChange)
    return () => window.removeEventListener(THEME_EVENT, onChange)
  }, [])

  const setMode = useCallback((m: ThemeMode) => applyMode(m), [])
  const toggle = useCallback(() => applyMode(currentMode() === 'notte' ? 'campo' : 'notte'), [])
  return { mode, setMode, toggle }
}
