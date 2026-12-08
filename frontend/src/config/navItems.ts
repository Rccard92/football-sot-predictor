export type NavIconName =
  | 'activity'
  | 'file-text'
  | 'calendar'
  | 'target'
  | 'crosshair'
  | 'landmark'
  | 'history'
  | 'bug'
  | 'database'
  | 'bar-chart'
  | 'heart-pulse'
  | 'rotate-ccw'
  | 'flask'
  | 'book-open'
  | 'settings'
  | 'home'
  | 'trending-up'

export type NavSection = 'cecchino' | 'main' | 'tech'

export type NavItem = {
  to: string
  label: string
  icon: NavIconName
  section: NavSection
}

/** Voci del menu laterale. Dal 05/12/2026 sera la Dashboard e' la pagina iniziale. Restano anche Cecchino Today (base del Diario), Confronto motori
 *  (risultati della V5) e Diario analisi; le altre sono in NAV_CECCHINO_CONGELATE: le pagine esistono ancora
 *  all'indirizzo diretto e nei permessi per scheda, ma non compaiono nel menu. */
export const NAV_CECCHINO: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: 'home', section: 'cecchino' },
  { to: '/cecchino-today', label: 'Cecchino Today', icon: 'calendar', section: 'cecchino' },
  { to: '/cecchino-v5', label: 'Cecchino V5', icon: 'crosshair', section: 'cecchino' },
  { to: '/confronto-motori', label: 'Confronto motori', icon: 'bar-chart', section: 'cecchino' },
  { to: '/diario-analisi', label: 'Diario analisi', icon: 'file-text', section: 'cecchino' },
  { to: '/progressioni', label: 'Progressioni', icon: 'trending-up', section: 'cecchino' },
]

/** Congelate il 05/12/2026 (nessun profitto: vedi recap del 05/12). Fuori dal menu, dentro NAV_ALL. */
export const NAV_CECCHINO_CONGELATE: NavItem[] = [
  { to: '/cecchino-v4', label: 'Cecchino V4', icon: 'crosshair', section: 'cecchino' },
  { to: '/bet-builder', label: 'Bet Builder', icon: 'target', section: 'cecchino' },
  { to: '/bet-builder-v3', label: 'Bet Builder V3', icon: 'target', section: 'cecchino' },
  { to: '/master-pattern', label: 'Master Pattern', icon: 'flask', section: 'cecchino' },
  { to: '/osservazione-live', label: 'Osservazione live', icon: 'activity', section: 'cecchino' },
  { to: '/cecchino-lab', label: 'Cecchino Lab', icon: 'database', section: 'cecchino' },
  { to: '/monitoraggio-moduli', label: 'Monitoraggio Moduli', icon: 'activity', section: 'cecchino' },
  { to: '/monitoraggio-segno-1', label: 'Monitoraggio Segno 1', icon: 'target', section: 'cecchino' },
  { to: '/monitoraggio-segnali', label: 'Monitoraggio Segnali', icon: 'target', section: 'cecchino' },
  { to: '/segnali-kpi', label: 'Segnali KPI', icon: 'bar-chart', section: 'cecchino' },
]

export const NAV_MAIN: NavItem[] = [
  { to: '/bookmakers', label: 'Bookmakers', icon: 'landmark', section: 'main' },
  { to: '/changelog', label: 'Changelog', icon: 'history', section: 'main' },
  { to: '/roadmap', label: 'Roadmap', icon: 'book-open', section: 'main' },
  { to: '/guida-modelli', label: 'Guida ai modelli', icon: 'file-text', section: 'main' },
]

export const NAV_TECH: NavItem[] = [
  { to: '/data-health', label: 'Data Health', icon: 'heart-pulse', section: 'tech' },
  { to: '/admin', label: 'Admin', icon: 'settings', section: 'tech' },
]

export const NAV_ALL: NavItem[] = [...NAV_CECCHINO, ...NAV_CECCHINO_CONGELATE, ...NAV_MAIN, ...NAV_TECH]
