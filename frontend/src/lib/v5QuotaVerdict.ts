/** Verdetto sulla quota trovata (11/12/2026, richiesta dell'utente). Specchio di backend/app/services/cecchino_v5/quota_check.py.
 *  - sotto la quota minima: non conviene;
 *  - sopra: conviene;
 *  - molto sopra (la probabilità che la quota fa pensare è sotto la stima del Cecchino di almeno 15 punti): spia,
 *    perché Bet365 vede la partita in modo molto diverso. Si controllano notizie e formazioni e si guarda la linea
 *    più sicura della stessa giocata. Solo informazione: la scelta resta all'utente. */

export const ALARM_GAP = 0.15

export type QuotaVerdictKind = 'no' | 'si' | 'alta'

export type QuotaVerdict = {
  kind: QuotaVerdictKind
  /** probabilità che la quota fa pensare (1 / quota) */
  implied: number
}

export function quotaVerdict(quota: number, minQuota: number | null | undefined, probability: number | null | undefined): QuotaVerdict | null {
  if (!Number.isFinite(quota) || quota <= 1 || minQuota == null || probability == null) return null
  const implied = 1 / quota
  if (quota < minQuota - 1e-9) return { kind: 'no', implied }
  if (probability - implied >= ALARM_GAP - 1e-9) return { kind: 'alta', implied }
  return { kind: 'si', implied }
}
