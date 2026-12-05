import { useState } from 'react'
import { useAuth } from '../../contexts/AuthContext'
import { requestAdminLogin } from '../../lib/adminAuthEvents'
import { ChangePasswordDialog } from './ChangePasswordDialog'

const buttonBase = 'flex w-full items-center rounded-xl border text-[13px] font-medium transition-colors'

/** In fondo al menu: chi ha fatto l'accesso, cambio password ed esci (prende il posto di "Accedi come admin"). */
export function UserMenu({ collapsed }: { collapsed: boolean }) {
  const { me, logout } = useAuth()
  const [changing, setChanging] = useState(false)

  if (!me?.authenticated) {
    const label = 'Accedi'
    return (
      <button
        type="button"
        onClick={() => requestAdminLogin('Accedi con il tuo account.')}
        aria-label={label}
        title={label}
        data-testid="user-menu-login"
        className={`mb-2 ${buttonBase} border-line bg-surface text-ink hover:bg-surface-2 ${
          collapsed ? 'justify-center p-2.5' : 'gap-2 px-3 py-2'
        }`}
      >
        <span aria-hidden>○</span>
        {!collapsed ? <span>{label}</span> : null}
      </button>
    )
  }

  const user = me.user
  const name = user ? `${user.first_name} ${user.last_name}` : 'Accesso di emergenza'
  const role = me.is_admin ? 'Amministratore' : 'Utente'
  return (
    <div className="space-y-1" data-testid="user-menu">
      {!collapsed ? (
        <div className="px-3 py-1">
          <p className="truncate text-[13px] font-semibold text-ink" title={user?.email ?? name}>
            {name}
          </p>
          <p className="text-[12px] text-muted">{role}</p>
        </div>
      ) : null}
      {user && !collapsed ? (
        <button
          type="button"
          onClick={() => setChanging(true)}
          className={`${buttonBase} gap-2 border-line bg-surface px-3 py-2 text-ink hover:bg-surface-2`}
        >
          Cambia password
        </button>
      ) : null}
      <button
        type="button"
        onClick={() => void logout()}
        aria-label="Esci"
        title={collapsed ? `${name} · esci` : 'Esci'}
        className={`${buttonBase} border-line bg-surface text-ink hover:bg-surface-2 ${
          collapsed ? 'justify-center p-2.5' : 'gap-2 px-3 py-2'
        }`}
      >
        <span aria-hidden>⏻</span>
        {!collapsed ? <span>Esci</span> : null}
      </button>
      {changing ? (
        <div data-mode="campo">
          <ChangePasswordDialog required={false} onClose={() => setChanging(false)} />
        </div>
      ) : null}
    </div>
  )
}
