import { useAuth } from '../../contexts/AuthContext'
import { LoginForm } from './LoginForm'
import { BrandLockup } from '../brand/BrandLockup'
import { sessionEndedText } from './sessionEndedText'

/** Pagina di accesso: con la protezione attiva, chi non ha una sessione vede solo questa. */
export function LoginPage() {
  const { refresh, me } = useAuth()
  const ended = sessionEndedText(me?.session_ended, me?.max_devices)
  return (
    <div className="flex min-h-screen items-center justify-center bg-page px-4">
      <div className="w-full max-w-sm rounded-3xl bg-surface p-6 shadow-card">
        <BrandLockup />
        <h1 className="mt-4 text-xl font-semibold text-slate-900">Accedi al Cecchino</h1>
        <p className="mt-1 text-sm text-slate-500">
          Usa la tua email. Al primo accesso la password è quella mandata dall&apos;amministratore; dopo, quella che
          hai scelto tu.
        </p>
        {ended ? (
          <p role="status" className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[13px] text-amber-900">
            {ended}
          </p>
        ) : null}
        <div className="mt-5">
          <LoginForm onSuccess={refresh} />
        </div>
      </div>
    </div>
  )
}
