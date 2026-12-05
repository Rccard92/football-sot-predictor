import { Outlet, useLocation } from 'react-router-dom'
import { AdminSessionGate } from './AdminSessionGate'
import { TabGuard } from './auth/TabGuard'
import { CompetitionProvider } from '../contexts/CompetitionContext'
import { ModelSelectionProvider } from '../contexts/ModelSelectionContext'
import { SidebarLayoutProvider } from '../contexts/SidebarLayoutContext'
import { MobileNavDrawer } from './MobileNavDrawer'
import { MobileTopBar } from './MobileTopBar'
import { Sidebar } from './Sidebar'
import { Splash } from './brand/Splash'

const CECCHINO_TODAY_PATH = '/cecchino-today'
const BET_BUILDER_PATH = '/bet-builder'
const CECCHINO_LAB_PATH = '/cecchino-lab'
const MONITORAGGIO_MODULI_PATH = '/monitoraggio-moduli'
const MONITORAGGIO_SEGNO_1_PATH = '/monitoraggio-segno-1'
const MASTER_PATTERN_PATH = '/master-pattern'
const ROADMAP_PATH = '/roadmap'
const MODELS_GUIDE_PATH = '/guida-modelli'
const LIVE_OBSERVATION_PATH = '/osservazione-live'
const ENGINES_COMPARE_PATH = '/confronto-motori'
const DIARIO_PATH = '/diario-analisi' // 03/12/2026 (Giovanni, prompt 5): tutta larghezza solo nel Diario

/** Pagine gia' portate ai colori del marchio (05/12/2026): seguono il tema Campo/Notte. Le altre restano chiare
 *  anche di notte ("isola Campo") finche' non vengono migrate una per una, cosi' nessuna appare rotta al buio. */
const THEMED_PATHS = new Set(['/'])

export function Layout() {
  const location = useLocation()
  const isFullWidthWorkspace =
    location.pathname === CECCHINO_TODAY_PATH ||
    location.pathname.startsWith(`${CECCHINO_TODAY_PATH}/`) ||
    location.pathname === BET_BUILDER_PATH ||
    location.pathname.startsWith(`${BET_BUILDER_PATH}/`) ||
    location.pathname === CECCHINO_LAB_PATH ||
    location.pathname.startsWith(`${CECCHINO_LAB_PATH}/`) ||
    location.pathname === MONITORAGGIO_MODULI_PATH ||
    location.pathname.startsWith(`${MONITORAGGIO_MODULI_PATH}/`) ||
    location.pathname === MONITORAGGIO_SEGNO_1_PATH ||
    location.pathname.startsWith(`${MONITORAGGIO_SEGNO_1_PATH}/`) ||
    location.pathname === MASTER_PATTERN_PATH ||
    location.pathname === LIVE_OBSERVATION_PATH ||
    location.pathname === ENGINES_COMPARE_PATH ||
    location.pathname === ROADMAP_PATH ||
    location.pathname === MODELS_GUIDE_PATH ||
    location.pathname === DIARIO_PATH

  const themed = THEMED_PATHS.has(location.pathname)

  const contentClass = isFullWidthWorkspace
    ? 'w-full max-w-none px-3 py-4 sm:px-4 lg:px-5'
    : 'content-container mx-auto w-full max-w-[1320px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8'

  return (
    <CompetitionProvider>
      <ModelSelectionProvider>
        <SidebarLayoutProvider>
          <div className="theme-fade flex min-h-screen overflow-x-hidden bg-page text-ink md:h-screen md:overflow-hidden">
            <Sidebar />
            <div className="flex min-h-0 min-w-0 flex-1 flex-col md:overflow-hidden">
              <MobileTopBar />
              <MobileNavDrawer />
              <main className="min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto">
                <div
                  data-mode={themed ? undefined : 'campo'}
                  className={themed ? 'min-h-full' : 'min-h-full bg-page text-ink md:rounded-tl-3xl'}
                >
                  <div className={contentClass}>
                    <TabGuard>
                      <Outlet />
                    </TabGuard>
                  </div>
                </div>
              </main>
            </div>
          </div>
          <AdminSessionGate />
          <Splash />
        </SidebarLayoutProvider>
      </ModelSelectionProvider>
    </CompetitionProvider>
  )
}
