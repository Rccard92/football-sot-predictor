import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import {
  disableOnThisDevice,
  enableOnThisDevice,
  getPushConfig,
  isIos,
  savePushPrefs,
  sendPushTest,
  type PushConfig,
  type PushEventKind,
  type PushPrefs,
} from '../../lib/progressionLiveApi'
import type { PushState } from './usePushState'

/** Notifiche push delle progressioni (09/12/2026): attivazione su questo dispositivo, quali avvisi ricevere, chi
 *  seguire (amministratori) e gli ultimi avvisi. Su iPhone/iPad funzionano solo dal sito aggiunto alla Home. */

const ORDER: PushEventKind[] = ['started', 'settled', 'added', 'day', 'goal']
const HINTS: Record<PushEventKind, string> = {
  started: '«Partita di Giovanni iniziata»',
  settled: '«Cristian ha vinto: +18,40 €, cassa …»',
  added: 'quando una giocata entra in progressione',
  day: 'a fine giornata: vinte, perse, utile e cassa',
  goal: 'a ogni gol nelle partite giocate (tanti avvisi)',
}

function fmtAt(iso: string): string {
  return new Intl.DateTimeFormat('it-IT', { timeZone: 'Europe/Rome', day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(iso))
}

function Toggle({ on, onChange, label, hint }: { on: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-3 py-2.5">
      <span className="min-w-0">
        <span className="block text-[14px] font-medium text-ink">{label}</span>
        {hint ? <span className="block text-[12px] text-muted">{hint}</span> : null}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        onClick={() => onChange(!on)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${on ? 'bg-brand' : 'bg-line'}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${on ? 'translate-x-[22px]' : 'translate-x-0.5'}`} />
      </button>
    </label>
  )
}

export function PushPanel({ onClose, state }: { onClose: () => void; state: PushState }) {
  const [cfg, setCfg] = useState<PushConfig | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    getPushConfig()
      .then(setCfg)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Errore'))
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const update = async (patch: Partial<PushPrefs>) => {
    if (!cfg) return
    const next = { ...cfg.prefs, ...patch }
    setCfg({ ...cfg, prefs: next })
    try {
      const out = await savePushPrefs(next)
      setCfg((c) => (c ? { ...c, prefs: out.prefs } : c))
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Preferenze non salvate')
    }
  }

  const enable = async () => {
    if (!cfg?.public_key) return
    setBusy(true)
    try {
      const devices = await enableOnThisDevice(cfg.public_key)
      setCfg({ ...cfg, devices })
      toast.success('Notifiche attive su questo dispositivo')
      state.recheck()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Attivazione non riuscita')
      state.recheck()
    } finally {
      setBusy(false)
    }
  }

  const disable = async () => {
    setBusy(true)
    try {
      const devices = await disableOnThisDevice()
      if (cfg && devices != null) setCfg({ ...cfg, devices })
      toast.success('Notifiche spente su questo dispositivo')
      state.recheck()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Non riuscito')
    } finally {
      setBusy(false)
    }
  }

  const test = async () => {
    setBusy(true)
    try {
      const out = await sendPushTest()
      if (out.sent) toast.success(`Avviso di prova mandato a ${out.sent} ${out.sent === 1 ? 'dispositivo' : 'dispositivi'}`)
      else toast.error('Nessun dispositivo ha ricevuto la prova')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Prova non riuscita')
    } finally {
      setBusy(false)
    }
  }

  const follow = cfg?.prefs.follow
  const followed = (uid: number) => follow === 'all' || (Array.isArray(follow) && follow.includes(uid))
  const toggleFollow = (uid: number, on: boolean) => {
    if (!cfg) return
    const all = cfg.analysts.map((a) => a.user_id)
    const cur = follow === 'all' ? all : Array.isArray(follow) ? follow : []
    const next = on ? [...new Set([...cur, uid])] : cur.filter((x) => x !== uid)
    void update({ follow: next.length === all.length ? 'all' : next })
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Notifiche" onClick={onClose}>
      <div
        className="max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-surface p-5 shadow-card sm:max-w-[520px] sm:rounded-3xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[18px] font-semibold text-ink">Notifiche delle progressioni</h2>
            <p className="mt-0.5 text-[13px] text-muted">Avvisi sul telefono o sul PC, senza aprire il sito.</p>
          </div>
          <button type="button" onClick={onClose} className="rounded-xl px-2 py-1 text-[20px] leading-none text-muted hover:bg-surface-2" aria-label="Chiudi">
            ×
          </button>
        </div>

        {/* questo dispositivo */}
        <div className="rounded-2xl bg-surface-2 p-4">
          <p className="text-[13px] font-semibold uppercase tracking-wide text-muted">Questo dispositivo</p>
          {state.support === 'ios-home' ? (
            <div className="mt-2 space-y-1.5 text-[14px] text-ink">
              <p>Su iPhone e iPad le notifiche arrivano solo dall'icona sulla Home:</p>
              <ol className="list-decimal space-y-1 pl-5 text-[14px]">
                <li>apri cecchino.app con Safari;</li>
                <li>tocca Condividi (il quadrato con la freccia) → «Aggiungi alla schermata Home»;</li>
                <li>apri Cecchino dall'icona, poi torna qui e tocca «Attiva».</li>
              </ol>
              <p className="text-[12px] text-muted">Serve iOS 16.4 o più recente.</p>
            </div>
          ) : state.support === 'unsupported' ? (
            <p className="mt-2 text-[14px] text-ink">Questo browser non gestisce le notifiche push. Prova con Chrome, Edge, Firefox o Safari aggiornato.</p>
          ) : state.permission === 'denied' ? (
            <p className="mt-2 text-[14px] text-ink">
              Le notifiche sono bloccate per questo sito. Riattivale dalle impostazioni del browser
              {isIos() ? ' (Impostazioni → Notifiche → Cecchino)' : ' (lucchetto accanto all’indirizzo → Notifiche)'}, poi torna qui.
            </p>
          ) : (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${state.active ? 'bg-win-bg text-win' : 'bg-wait-bg text-wait'}`}>
                {state.active ? 'Attive' : 'Spente'}
              </span>
              {state.active ? (
                <>
                  <button type="button" disabled={busy} onClick={test} className="rounded-xl bg-cta px-3 py-1.5 text-[13px] font-semibold text-cta-ink disabled:opacity-50">
                    Manda una prova
                  </button>
                  <button type="button" disabled={busy} onClick={disable} className="rounded-xl border border-line px-3 py-1.5 text-[13px] font-semibold text-ink disabled:opacity-50">
                    Spegni qui
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  disabled={busy || !cfg?.enabled}
                  onClick={enable}
                  className="rounded-xl bg-cta px-3 py-1.5 text-[13px] font-semibold text-cta-ink disabled:opacity-50"
                >
                  Attiva su questo dispositivo
                </button>
              )}
            </div>
          )}
          {cfg ? (
            <p className="mt-2 text-[12px] text-muted">
              Dispositivi attivi con il tuo accesso: {cfg.devices}
              {cfg.enabled ? '' : ' · notifiche spente dal server'}
            </p>
          ) : null}
        </div>

        {error ? <p className="mt-3 rounded-2xl bg-warn-bg px-4 py-3 text-[13px] text-warn">Impostazioni non disponibili: {error}</p> : null}

        {cfg ? (
          <>
            <div className="mt-4">
              <p className="text-[13px] font-semibold uppercase tracking-wide text-muted">Cosa ricevere</p>
              <div className="divide-y divide-line">
                {ORDER.map((k) => (
                  <Toggle
                    key={k}
                    on={cfg.prefs.events[k]}
                    label={cfg.event_labels[k] ?? k}
                    hint={HINTS[k]}
                    onChange={(v) => void update({ events: { ...cfg.prefs.events, [k]: v } })}
                  />
                ))}
              </div>
            </div>

            {cfg.is_admin && cfg.analysts.length ? (
              <div className="mt-4">
                <p className="text-[13px] font-semibold uppercase tracking-wide text-muted">Di chi</p>
                <div className="divide-y divide-line">
                  {cfg.analysts.map((a) => (
                    <Toggle key={a.user_id} on={followed(a.user_id)} label={a.name ?? `Analista ${a.user_id}`} onChange={(v) => toggleFollow(a.user_id, v)} />
                  ))}
                </div>
              </div>
            ) : null}

            <div className="mt-4">
              <p className="text-[13px] font-semibold uppercase tracking-wide text-muted">Ultimi avvisi</p>
              {cfg.recent.length ? (
                <ul className="mt-1 divide-y divide-line">
                  {cfg.recent.slice(0, 10).map((ev) => (
                    <li key={ev.key} className="py-2">
                      <div className="flex items-baseline justify-between gap-2">
                        <p className="min-w-0 truncate text-[14px] font-medium text-ink">{ev.title}</p>
                        <span className="shrink-0 text-[12px] tabular-nums text-muted">{fmtAt(ev.at)}</span>
                      </div>
                      <p className="text-[13px] text-muted">{ev.body}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-[13px] text-muted">Ancora nessun avviso: il primo arriva al prossimo controllo (ogni 10 minuti).</p>
              )}
            </div>
          </>
        ) : !error ? (
          <div className="mt-4 h-40 animate-pulse rounded-2xl bg-surface-2" />
        ) : null}
      </div>
    </div>
  )
}
