import { useEffect, useState } from 'react'
import { CecchinoMark } from './CecchinoMark'
import { INTRO_DONE_EVENT } from './Splash'
import { Wordmark } from './Wordmark'

/** Logo in alto a sinistra: simbolo (posto d'aggancio dell'animazione) e, se c'e' spazio, la scritta CECCHINO.
 *  Finita l'animazione di apertura la scritta compare lettera per lettera. */
export function BrandLockup({ compact = false, size = 'md' }: { compact?: boolean; size?: 'sm' | 'md' }) {
  const [typing, setTyping] = useState(false)

  useEffect(() => {
    let t = 0
    const onDone = () => {
      setTyping(true)
      t = window.setTimeout(() => setTyping(false), 1200)
    }
    window.addEventListener(INTRO_DONE_EVENT, onDone)
    return () => {
      window.removeEventListener(INTRO_DONE_EVENT, onDone)
      window.clearTimeout(t)
    }
  }, [])

  const markSize = size === 'sm' ? 'h-8 w-8' : 'h-9 w-9'
  return (
    <span className="flex items-center gap-2.5" aria-label="Cecchino" role="img">
      <span data-ck-dock className={`block shrink-0 ${markSize}`}>
        <CecchinoMark className={`block ${markSize}`} />
      </span>
      {!compact ? <Wordmark typing={typing} className={size === 'sm' ? 'h-[15px] w-auto' : 'h-[17px] w-auto'} /> : null}
    </span>
  )
}
