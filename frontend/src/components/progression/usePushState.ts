import { useCallback, useEffect, useState } from 'react'
import { currentSubscription, pushSupport, syncSubscription, type PushSupport } from '../../lib/progressionLiveApi'

/** Stato delle notifiche su questo dispositivo (09/12/2026): supporto, permesso, iscrizione attiva. */

export type PushState = {
  support: PushSupport
  permission: NotificationPermission | 'n/d'
  active: boolean
  recheck: () => void
}

export function usePushState(): PushState {
  const support = pushSupport()
  const [permission, setPermission] = useState<NotificationPermission | 'n/d'>(() =>
    typeof Notification === 'undefined' ? 'n/d' : Notification.permission,
  )
  const [active, setActive] = useState(false)
  const recheck = useCallback(() => {
    if (support !== 'ok') return
    currentSubscription()
      .then((s) => {
        setPermission(Notification.permission)
        setActive(Boolean(s) && Notification.permission === 'granted')
      })
      .catch(() => setActive(false))
  }, [support])
  useEffect(() => {
    recheck()
    // all'apertura riconferma l'iscrizione al server (riaccende quelle spente dopo un errore)
    syncSubscription().catch(() => undefined)
  }, [recheck])
  return { support, permission, active, recheck }
}
