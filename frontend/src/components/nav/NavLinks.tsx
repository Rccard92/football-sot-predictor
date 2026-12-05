import { NavLink } from 'react-router-dom'
import type { NavItem } from '../../config/navItems'
import { NavIcon } from '../icons/NavIcons'

const focusRing = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2 focus-visible:ring-offset-surface'

function linkClass(collapsed: boolean, isActive: boolean) {
  const base = collapsed
    ? `flex items-center justify-center rounded-xl p-2.5 transition-colors ${focusRing}`
    : `flex min-h-[40px] items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${focusRing}`
  return `${base} ${isActive ? 'bg-brand-tint text-brand' : 'text-ink hover:bg-surface-2'}`
}

export function NavLinks({
  items,
  collapsed,
  onNavigate,
}: {
  items: NavItem[]
  collapsed: boolean
  onNavigate?: () => void
}) {
  return (
    <>
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === '/'}
          title={collapsed ? item.label : undefined}
          onClick={onNavigate}
          className={({ isActive }) => linkClass(collapsed, isActive)}
        >
          {({ isActive }) => (
            <>
              <NavIcon name={item.icon} className={`h-[19px] w-[19px] shrink-0 ${isActive ? 'text-brand' : 'text-muted'}`} />
              {collapsed ? <span className="sr-only">{item.label}</span> : <span>{item.label}</span>}
            </>
          )}
        </NavLink>
      ))}
    </>
  )
}
