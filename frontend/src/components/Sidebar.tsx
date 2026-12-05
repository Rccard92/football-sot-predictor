import { NAV_CECCHINO, NAV_MAIN, NAV_TECH } from '../config/navItems'
import { visibleNavItems } from '../config/tabAccess'
import { useAuth } from '../contexts/AuthContext'
import { UserMenu } from './auth/UserMenu'
import { useSidebarLayout } from '../contexts/SidebarLayoutContext'
import { BrandLockup } from './brand/BrandLockup'
import { CompetitionSelector } from './CompetitionSelector'
import { NavLinks } from './nav/NavLinks'
import { ThemeToggle } from './ThemeToggle'

function ChevronIcon({ collapsed }: { collapsed: boolean }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`h-4 w-4 transition-transform ${collapsed ? 'rotate-180' : ''}`}
      aria-hidden
    >
      <polyline points="15 18 9 12 15 6" />
    </svg>
  )
}

const sectionTitle = 'px-3 pb-1 text-[12px] font-medium text-muted'

export function Sidebar() {
  const { collapsed, toggleCollapsed } = useSidebarLayout()
  const { isAdmin, allowedTabs } = useAuth()
  // solo le schede assegnate all'account (29/10/2026); le altre non compaiono
  const cecchino = visibleNavItems(NAV_CECCHINO, isAdmin, allowedTabs)
  const main = visibleNavItems(NAV_MAIN, isAdmin, allowedTabs)
  const tech = visibleNavItems(NAV_TECH, isAdmin, allowedTabs)

  return (
    <aside
      className={`theme-fade sticky top-0 z-30 hidden h-screen max-h-screen shrink-0 self-start flex-col border-r border-line bg-surface text-ink transition-[width] duration-200 md:flex ${
        collapsed ? 'w-[76px]' : 'w-[248px]'
      }`}
    >
      <div className={collapsed ? 'flex justify-center px-2 pb-3 pt-5' : 'px-5 pb-3 pt-5'}>
        <BrandLockup compact={collapsed} />
      </div>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto px-3 pb-3">
        {cecchino.length ? (
          <div>
            {!collapsed ? <p className={`${sectionTitle} pt-2`}>Cecchino</p> : null}
            <nav className="mt-0.5 flex flex-col gap-0.5" aria-label="Cecchino">
              <NavLinks items={cecchino} collapsed={collapsed} />
            </nav>
          </div>
        ) : null}

        {main.length ? (
          <div className="border-t border-line pt-3">
            {!collapsed ? <p className={sectionTitle}>Generale</p> : null}
            <nav className="flex flex-col gap-0.5" aria-label="Generale">
              <NavLinks items={main} collapsed={collapsed} />
            </nav>
          </div>
        ) : null}

        {tech.length ? (
          <div className="border-t border-line pt-3">
            {!collapsed ? <p className={sectionTitle}>Strumenti tecnici</p> : null}
            <nav className="mt-0.5 flex flex-col gap-0.5" aria-label="Strumenti tecnici">
              <NavLinks items={tech} collapsed={collapsed} />
            </nav>
          </div>
        ) : null}

        {!collapsed ? (
          <div className="border-t border-line px-1 pt-3">
            <CompetitionSelector />
          </div>
        ) : null}
      </div>

      <div className="space-y-2 border-t border-line p-3">
        <ThemeToggle collapsed={collapsed} />
        <UserMenu collapsed={collapsed} />
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label={collapsed ? 'Espandi menu' : 'Comprimi menu'}
          className={`flex w-full items-center rounded-xl text-muted transition-colors hover:bg-surface-2 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${
            collapsed ? 'justify-center p-2.5' : 'gap-2 px-3 py-2 text-[13px] font-medium'
          }`}
        >
          <ChevronIcon collapsed={collapsed} />
          {!collapsed ? <span>Comprimi menu</span> : null}
        </button>
      </div>
    </aside>
  )
}
