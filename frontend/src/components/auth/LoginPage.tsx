import { useAuth } from '../../contexts/AuthContext'
import { LoginForm } from './LoginForm'
import { BrandLockup } from '../brand/BrandLockup'

/** Pagina di accesso: con la protezione attiva, chi non ha una sessione vede solo questa. */
export function LoginPage() {
  const { refresh } = useAuth()
  return (
    <div data-mode="campo" className="flex min-h-screen items-center justify-center bg-page px-4">
      <div className="w-full max-w-sm rounded-3xl bg-surface p-6 shadow-card">
        <BrandLockup />
        <h1 className="mt-4 text-xl font-semibold text-slate-900">Accedi al Cecchino</h1>
        <p className="mt-1 text-sm text-slate-500">Usa l&apos;email e la password che ti ha mandato l&apos;amministratore.</p>
        <div className="mt-5">
          <LoginForm onSuccess={refresh} />
        </div>
      </div>
    </div>
  )
}
