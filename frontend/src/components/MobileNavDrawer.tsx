import { useEffect, useRef } from 'react'
import { NAV_CECCHINO, NAV_MAIN, NAV_TECH } from '../config/navItems'
import { visibleNavItems } from '../config/tabAccess'
import { useAuth } from '../contexts/AuthContext'
import { UserMenu } from './auth/UserMenu'
import { useSidebarLayout } from '../contexts/SidebarLayoutContext'
import { BrandLockup } from './brand/BrandLockup'
import { NavLinks } from './nav/NavLinks'
import { ThemeToggle } from './ThemeToggle'

const sectionTitle = 'px-3 pb-1 text-[12px] font-medium text-muted'

export function MobileNavDrawer() {
  const { mobileOpen, closeMobile } = useSidebarLayout()
  const panelRef = useRef<HTMLElement>(null)
  const { isAdmin, allowedTabs } = useAuth()
  const cecchino = visibleNavItems(NAV_CECCHINO, isAdmin, allowedTabs)
  const main = visibleNavItems(NAV_MAIN, isAdmin, allowedTabs)
  const tech = visibleNavItems(NAV_TECH, isAdmin, allowedTabs)

  useEffect(() => {
    if (!mobileOpen) return
    const t = window.setTimeout(() => {
      panelRef.current?.querySelector<HTMLElement>('a')?.focus()
    }, 0)
    return () => window.clearTimeout(t)
  }, [mobileOpen])

  if (!mobileOpen) return null

  return (
    <div className="fixed inset-0 z-50 md:hidden" role="presentation">
      <button type="button" aria-label="Chiudi menu" className="absolute inset-0 bg-black/45" onClick={closeMobile} />
      <aside
        id="mobile-nav-drawer"
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label="Menu di navigazione"
        className="absolute inset-y-0 left-0 flex w-[min(288px,86vw)] flex-col rounded-r-3xl bg-surface text-ink shadow-lift"
      >
        <div className="flex items-center justify-between px-4 pb-3 pt-4">
          <BrandLockup size="sm" />
          <button
            type="button"
            aria-label="Chiudi menu di navigazione"
            onClick={closeMobile}
            className="flex h-10 w-10 items-center justify-center rounded-xl bg-surface-2 text-ink hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              className="h-4 w-4"
              aria-hidden
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="flex flex-1 flex-col gap-3 overflow-y-auto px-3 pb-3">
          {cecchino.length ? (
            <div>
              <p className={`${sectionTitle} pt-1`}>Cecchino</p>
              <nav className="mt-0.5 flex flex-col gap-0.5" aria-label="Cecchino">
                <NavLinks items={cecchino} collapsed={false} onNavigate={closeMobile} />
              </nav>
            </div>
          ) : null}
          {main.length ? (
            <div className="border-t border-line pt-3">
              <p className={sectionTitle}>Generale</p>
              <nav className="flex flex-col gap-0.5" aria-label="Generale">
                <NavLinks items={main} collapsed={false} onNavigate={closeMobile} />
              </nav>
            </div>
          ) : null}
          {tech.length ? (
            <div className="border-t border-line pt-3">
              <p className={sectionTitle}>Strumenti tecnici</p>
              <nav className="mt-0.5 flex flex-col gap-0.5" aria-label="Strumenti tecnici">
                <NavLinks items={tech} collapsed={false} onNavigate={closeMobile} />
              </nav>
            </div>
          ) : null}
        </div>
        <div className="space-y-2 border-t border-line p-3">
          <ThemeToggle />
          <UserMenu collapsed={false} />
        </div>
      </aside>
    </div>
  )
}
