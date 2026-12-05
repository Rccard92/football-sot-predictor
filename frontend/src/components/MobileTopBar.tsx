import { useSidebarLayout } from '../contexts/SidebarLayoutContext'
import { BrandLockup } from './brand/BrandLockup'
import { ThemeToggle } from './ThemeToggle'

function MenuIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-5 w-5"
      aria-hidden
    >
      <line x1="4" y1="6" x2="20" y2="6" />
      <line x1="4" y1="12" x2="20" y2="12" />
      <line x1="4" y1="18" x2="20" y2="18" />
    </svg>
  )
}

export function MobileTopBar() {
  const { mobileOpen, openMobile } = useSidebarLayout()

  return (
    <header className="theme-fade sticky top-0 z-40 flex h-14 shrink-0 items-center gap-3 bg-surface px-3 text-ink shadow-card md:hidden">
      <button
        type="button"
        id="mobile-nav-trigger"
        aria-label="Apri menu di navigazione"
        aria-expanded={mobileOpen}
        aria-controls="mobile-nav-drawer"
        onClick={openMobile}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-surface-2 text-ink transition-colors hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
      >
        <MenuIcon />
      </button>
      <div className="flex min-w-0 flex-1 justify-center">
        <BrandLockup size="sm" />
      </div>
      <ThemeToggle variant="icon" />
    </header>
  )
}
