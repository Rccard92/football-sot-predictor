/** Schede e permessi (dal 29/10/2026). Le chiavi coincidono con il catalogo del backend
 *  (`app/core/access_control.py`): il backend blocca i dati, qui si nasconde il menu e si chiude la rotta. */

import { NAV_ALL, type NavItem } from './navItems'

/** L'Admin resta solo agli amministratori: non e' una scheda assegnabile. */
export const ADMIN_ONLY_TAB = 'admin'

/** La Dashboard (home dal 05/12/2026) non e' una scheda del backend: legge solo dati di Cecchino Today e del
 *  Diario, quindi la vede chi ha almeno una di queste due schede; ogni riquadro si mostra solo con la sua. */
export const DASHBOARD_TAB = 'dashboard'
export const DASHBOARD_SOURCE_TABS = ['cecchino-today', 'diario-analisi'] as const

export function tabKeyOfPath(path: string): string {
  const key = path.replace(/^\/+/, '').split(/[/?#]/)[0] ?? ''
  return key === '' ? DASHBOARD_TAB : key
}

/** Scheda a cui appartiene un indirizzo della dashboard (null = nessuna scheda, es. pagina inesistente). */
export function tabKeyForPathname(pathname: string): string | null {
  const p = pathname.replace(/\/+$/, '') || '/'
  if (p === '/') return DASHBOARD_TAB
  if (p === '/cecchino') return 'cecchino-today'
  if (p === '/monitoraggio-segnali-lab' || p.startsWith('/cecchino/ricerca-')) return 'monitoraggio-moduli'
  const first = tabKeyOfPath(p)
  if (first === ADMIN_ONLY_TAB) return ADMIN_ONLY_TAB
  return NAV_ALL.some((item) => tabKeyOfPath(item.to) === first) ? first : null
}

export function canSeeTab(key: string | null, isAdmin: boolean, allowed: readonly string[]): boolean {
  if (isAdmin) return true
  if (key === null) return true
  if (key === ADMIN_ONLY_TAB) return false
  if (key === DASHBOARD_TAB) return DASHBOARD_SOURCE_TABS.some((k) => allowed.includes(k))
  return allowed.includes(key)
}

export function visibleNavItems(items: NavItem[], isAdmin: boolean, allowed: readonly string[]): NavItem[] {
  return items.filter((item) => canSeeTab(tabKeyOfPath(item.to), isAdmin, allowed))
}

/** Prima scheda consentita, per mandare l'utente dove puo' stare. */
export function firstAllowedPath(isAdmin: boolean, allowed: readonly string[]): string | null {
  const item = NAV_ALL.find((i) => canSeeTab(tabKeyOfPath(i.to), isAdmin, allowed))
  return item ? item.to : null
}
