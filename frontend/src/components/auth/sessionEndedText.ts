/** Perche' questo dispositivo e' stato scollegato (dal 06/12/2026): prima l'utente non lo sapeva. */
export function sessionEndedText(reason: string | undefined, maxDevices: number | undefined): string | null {
  switch (reason) {
    case 'limite_dispositivi':
      return `Sei stato scollegato da questo dispositivo perché hai fatto l'accesso da un altro: si può restare collegati al massimo su ${maxDevices ?? 3} dispositivi. Rientra con la tua password.`
    case 'password':
      return 'La password è stata cambiata (da te su un altro dispositivo o dall’amministratore): rientra con la password nuova.'
    case 'revoca':
      return 'L’amministratore ha chiuso le sessioni del tuo account: rientra con la tua password.'
    case 'scaduta':
      return 'L’accesso è scaduto dopo 30 giorni: rientra con la tua password.'
    case 'disattivato':
      return 'Il tuo account è stato disattivato. Contatta l’amministratore.'
    default:
      return null
  }
}
