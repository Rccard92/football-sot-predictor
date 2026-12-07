/** Icone meteo a colori per il riquadro «Meteo al via» del Diario (07/12/2026).
 * Dal codice WMO di Open-Meteo: sereno, poco nuvoloso, coperto, nebbia, pioviggine/pioggia, neve, temporale.
 * Di sera (dalle 18 alle 7) il sole diventa una luna. SVG puri, nessuna dipendenza; animazioni solo con motion-safe. */

import { useId } from 'react'

type WeatherKind = 'clear' | 'partly' | 'cloudy' | 'fog' | 'drizzle' | 'rain' | 'snow' | 'storm'

function weatherKind(code: number | null | undefined): WeatherKind | null {
  if (code === null || code === undefined) return null
  if (code <= 1) return 'clear'
  if (code === 2) return 'partly'
  if (code === 3) return 'cloudy'
  if (code === 45 || code === 48) return 'fog'
  if (code >= 51 && code <= 57) return 'drizzle'
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return 'rain'
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow'
  if (code >= 95) return 'storm'
  return 'cloudy'
}

/** sera dalle 18 alle 7, ora italiana (il backend manda l'ora in UTC; per l'Europa la differenza e' di 1-2 ore) */
function isNight(at: string | null | undefined): boolean {
  if (!at) return false
  const d = new Date(at)
  if (Number.isNaN(d.getTime())) return false
  const h = Number(new Intl.DateTimeFormat('it-IT', { hour: '2-digit', hour12: false, timeZone: 'Europe/Rome' }).format(d))
  return h >= 18 || h < 7
}

export function WeatherIcon({ code, at, fallback, size = 40 }: { code: number | null | undefined; at?: string | null; fallback?: string; size?: number }) {
  const night = isNight(at)
  const uid = useId().replace(/:/g, '')
  const kind = weatherKind(code)
  if (!kind) return fallback ? <span>{fallback}</span> : null
  const id = (s: string) => `${s}-${uid}`
  const sunOrMoon = (cx: number, cy: number, r: number) =>
    night ? (
      <g>
        <mask id={id(`cut${cx}`)}>
          <rect x="0" y="0" width="48" height="48" fill="white" />
          <circle cx={cx + r * 0.55} cy={cy - r * 0.4} r={r * 0.85} fill="black" />
        </mask>
        <circle cx={cx} cy={cy} r={r} fill={`url(#${id('moon')})`} mask={`url(#${id(`cut${cx}`)})`} />
      </g>
    ) : (
      <g className="origin-center motion-safe:animate-[spin_24s_linear_infinite]" style={{ transformBox: 'fill-box' }}>
        {Array.from({ length: 8 }, (_, i) => {
          const a = (i * Math.PI) / 4
          return (
            <line
              key={i}
              x1={cx + Math.cos(a) * (r + 3)}
              y1={cy + Math.sin(a) * (r + 3)}
              x2={cx + Math.cos(a) * (r + 7)}
              y2={cy + Math.sin(a) * (r + 7)}
              stroke="#FDB813"
              strokeWidth={2.4}
              strokeLinecap="round"
            />
          )
        })}
        <circle cx={cx} cy={cy} r={r} fill={`url(#${id('sun')})`} />
      </g>
    )
  const cloud = (dx: number, dy: number, s: number, fill: string) => (
    <path
      transform={`translate(${dx} ${dy}) scale(${s})`}
      d="M 12 30 h 26 a 9 9 0 0 0 0 -18 a 12 12 0 0 0 -23 -2 a 8 8 0 0 0 -3 20 z"
      fill={fill}
      stroke="#94A3B8"
      strokeOpacity={0.55}
      strokeWidth={0.9}
    />
  )
  const drops = (n: number, color: string) => (
    <g>
      {Array.from({ length: n }, (_, i) => (
        <path
          key={i}
          d={`M ${17 + i * 8} 36 q -2 4 0 6 q 2 -2 0 -6 z`}
          fill={color}
          stroke={color}
          strokeWidth={1.6}
          strokeLinejoin="round"
          className="motion-safe:animate-pulse"
          style={{ animationDelay: `${i * 0.3}s` }}
        />
      ))}
    </g>
  )
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" role="img" aria-hidden className="shrink-0 drop-shadow-sm">
      <defs>
        <radialGradient id={id('sun')} cx="40%" cy="35%" r="70%">
          <stop offset="0%" stopColor="#FFE45C" />
          <stop offset="100%" stopColor="#FF9F1C" />
        </radialGradient>
        <linearGradient id={id('moon')} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFF4C2" />
          <stop offset="100%" stopColor="#E9C46A" />
        </linearGradient>
        <linearGradient id={id('cloud')} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="100%" stopColor="#CBD5E1" />
        </linearGradient>
        <linearGradient id={id('dark')} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#94A3B8" />
          <stop offset="100%" stopColor="#64748B" />
        </linearGradient>
      </defs>
      {kind === 'clear' ? sunOrMoon(24, 24, night ? 14 : 12) : null}
      {kind === 'partly' ? (
        <>
          {sunOrMoon(17, 16, 8)}
          {cloud(4, 10, 0.95, `url(#${id('cloud')})`)}
        </>
      ) : null}
      {kind === 'cloudy' ? (
        <>
          {cloud(10, 2, 0.8, `url(#${id('dark')})`)}
          {cloud(0, 10, 1, `url(#${id('cloud')})`)}
        </>
      ) : null}
      {kind === 'fog' ? (
        <>
          {cloud(0, 2, 1, `url(#${id('cloud')})`)}
          {[36, 41].map((y, i) => (
            <line key={y} x1={8 + i * 4} y1={y} x2={40 - i * 2} y2={y} stroke="#A3B1C2" strokeWidth={2.6} strokeLinecap="round" />
          ))}
        </>
      ) : null}
      {kind === 'drizzle' || kind === 'rain' ? (
        <>
          {kind === 'drizzle' ? sunOrMoon(34, 12, 6) : null}
          {cloud(0, 2, 1, `url(#${id(kind === 'rain' ? 'dark' : 'cloud')})`)}
          {drops(kind === 'rain' ? 3 : 2, '#38BDF8')}
        </>
      ) : null}
      {kind === 'snow' ? (
        <>
          {cloud(0, 2, 1, `url(#${id('cloud')})`)}
          {[17, 25, 33].map((x, i) => (
            <g key={x} className="motion-safe:animate-pulse" style={{ animationDelay: `${i * 0.4}s` }}>
              <line x1={x - 3} y1={39} x2={x + 3} y2={39} stroke="#7DD3FC" strokeWidth={1.8} strokeLinecap="round" />
              <line x1={x} y1={36} x2={x} y2={42} stroke="#7DD3FC" strokeWidth={1.8} strokeLinecap="round" />
            </g>
          ))}
        </>
      ) : null}
      {kind === 'storm' ? (
        <>
          {cloud(0, 2, 1, `url(#${id('dark')})`)}
          <path d="M 25 31 l -5 8 h 5 l -3 8 l 9 -11 h -5 l 3 -5 z" fill="#FACC15" stroke="#EAB308" strokeWidth={0.8} strokeLinejoin="round" />
        </>
      ) : null}
    </svg>
  )
}
