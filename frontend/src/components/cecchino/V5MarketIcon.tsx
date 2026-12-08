import type { V5BoardStat } from '../../lib/cecchinoV5Api'

// Icone dei mercati della V5 (08/12/2026): fanno capire a colpo d'occhio su cosa è la giocata. Tratto unico, colore
// ereditato dal testo, così seguono Campo e Notte.

export const MARKET_LABEL: Record<V5BoardStat, string> = {
  sot: 'Tiri in porta',
  shots: 'Tiri',
  corners: 'Angoli',
  cards: 'Cartellini',
  fouls: 'Falli',
  saves: 'Parate',
}

function Shape({ stat }: { stat: V5BoardStat | null }) {
  switch (stat) {
    case 'sot': // la porta con il pallone dentro
      return (
        <>
          <path d="M3 19V6h18v13" />
          <path d="M3 10h18M8 6v4M16 6v4" strokeOpacity="0.45" />
          <circle cx="12" cy="15.5" r="2.6" />
        </>
      )
    case 'shots': // il pallone calciato
      return (
        <>
          <circle cx="15" cy="12" r="5.5" />
          <path d="M15 9.2l2.6 1.9-1 3.1h-3.2l-1-3.1z" />
          <path d="M2.5 8.5h5M2 12h4.5M2.5 15.5h5" />
        </>
      )
    case 'corners': // la bandierina sull'angolo del campo
      return (
        <>
          <path d="M7 21V3.5" />
          <path d="M7 4l10 3.2L7 10.5" />
          <path d="M7 21h13M13 21a6 6 0 0 0-6-6" />
        </>
      )
    case 'cards': // i due cartellini
      return (
        <>
          <rect x="5" y="6.5" width="9" height="13" rx="1.6" transform="rotate(-10 9.5 13)" />
          <rect x="11" y="4.5" width="9" height="13" rx="1.6" transform="rotate(8 15.5 11)" fill="currentColor" fillOpacity="0.28" />
        </>
      )
    case 'fouls': // il fischietto
      return (
        <>
          <circle cx="9" cy="14.5" r="5.5" />
          <path d="M13 10.5h8.5v3.5h-6.6" />
          <path d="M9 3.5v3M5 4.5l1.5 2.4M13 4.5l-1.5 2.4" />
        </>
      )
    case 'saves': // il guanto del portiere
      return (
        <>
          <path d="M7.5 12.5V6.2a1.6 1.6 0 0 1 3.2 0V11" />
          <path d="M10.7 11V4.6a1.6 1.6 0 0 1 3.2 0V11" />
          <path d="M13.9 11V5.8a1.6 1.6 0 0 1 3.2 0V12" />
          <path d="M17.1 12V8.6a1.6 1.6 0 0 1 3.2 0v6.2a6.4 6.4 0 0 1-6.4 6.4h-1.3a6.4 6.4 0 0 1-5.4-3l-3-4.8a1.5 1.5 0 0 1 2.5-1.7l.8 1.1" />
        </>
      )
    default: // mercato non riconosciuto: il mirino
      return (
        <>
          <circle cx="12" cy="12" r="8" />
          <circle cx="12" cy="12" r="2.2" />
          <path d="M12 2v4M12 18v4" />
        </>
      )
  }
}

export function V5MarketIcon({ stat, size = 24, title }: { stat: V5BoardStat | null; size?: number; title?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <Shape stat={stat} />
    </svg>
  )
}
