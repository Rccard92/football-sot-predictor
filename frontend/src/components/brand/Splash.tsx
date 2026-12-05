import { useEffect, useRef, useState } from 'react'
import { CecchinoMark } from './CecchinoMark'

/** Animazione di apertura "Aggancio" (scelta il 05/12/2026).
 *  L'anello si disegna, le tacche entrano, il punto rosso cerca e si blocca al centro con un impulso, poi il logo
 *  vola al suo posto nel menu (l'elemento con data-ck-dock) e la scritta CECCHINO compare lettera per lettera.
 *  Al massimo 2 secondi, una volta per sessione, si salta con un tocco o con Esc; con "meno movimento" non parte.
 *  La pagina si carica sotto: l'animazione non ferma mai i dati. */

const SEEN_KEY = 'cecchino-intro-seen'
export const INTRO_DONE_EVENT = 'cecchino-intro-done'
const START_SCALE = 2.6
const EASE = 'cubic-bezier(.2,.8,.2,1)'

function shouldPlay(): boolean {
  if (typeof window === 'undefined') return false
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return false
  try {
    if (sessionStorage.getItem(SEEN_KEY)) return false
  } catch {
    // senza sessionStorage si mostra una volta per caricamento
  }
  return typeof Element !== 'undefined' && typeof Element.prototype.animate === 'function'
}

/** il posto del logo visibile adesso: barra laterale su desktop, barra in alto su telefono */
function dockTarget(): DOMRect | null {
  for (const el of document.querySelectorAll<HTMLElement>('[data-ck-dock]')) {
    const r = el.getBoundingClientRect()
    if (r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0 && r.left < window.innerWidth) return r
  }
  return null
}

// deciso una sola volta al caricamento (StrictMode chiama due volte gli inizializzatori)
const PLAY_ON_LOAD = shouldPlay()

export function Splash() {
  const [playing, setPlaying] = useState(PLAY_ON_LOAD)
  const finishRef = useRef<() => void>(() => undefined)
  const wrapRef = useRef<HTMLDivElement>(null)
  const bgRef = useRef<HTMLDivElement>(null)
  const markRef = useRef<SVGSVGElement>(null)
  const doneRef = useRef(false)

  useEffect(() => {
    if (!playing) return
    try {
      sessionStorage.setItem(SEEN_KEY, '1')
    } catch {
      // senza sessionStorage si rivede a ogni caricamento
    }
    const root = document.documentElement
    root.classList.add('ck-intro')
    const anims: Animation[] = []

    const finish = () => {
      if (doneRef.current) return
      doneRef.current = true
      anims.forEach((a) => a.cancel())
      root.classList.remove('ck-intro')
      setPlaying(false)
      window.dispatchEvent(new Event(INTRO_DONE_EVENT))
    }
    finishRef.current = finish
    const run = (el: Element | null | undefined, kf: Keyframe[], o: KeyframeAnimationOptions) => {
      if (!el) return Promise.resolve()
      const a = el.animate(kf, { fill: 'both', easing: EASE, ...o })
      anims.push(a)
      return a.finished.then(
        () => undefined,
        () => undefined,
      )
    }

    const svg = markRef.current
    const q = (name: string) => svg?.querySelector(`[data-ck="${name}"]`)

    const sequence = async () => {
      void run(q('ring'), [{ strokeDasharray: '0 62.8' }, { strokeDasharray: '49 13.8' }], { duration: 600 })
      void run(q('tick-top'), [{ opacity: 0, transform: 'translateY(-5px)' }, { opacity: 1, transform: 'none' }], { duration: 300, delay: 350 })
      void run(q('tick-bottom'), [{ opacity: 0, transform: 'translateY(5px)' }, { opacity: 1, transform: 'none' }], { duration: 300, delay: 350 })
      // il punto cerca il bersaglio come in un mirino, poi si ferma al centro
      await run(
        q('dot'),
        [
          { opacity: 0, transform: 'translate(9px,-7px)' },
          { opacity: 1, transform: 'translate(9px,-7px)', offset: 0.12 },
          { transform: 'translate(-6px,4px)', offset: 0.45 },
          { transform: 'translate(4px,6px)', offset: 0.7 },
          { transform: 'translate(-1px,-1px)', offset: 0.88 },
          { opacity: 1, transform: 'translate(0px,0px)' },
        ],
        { duration: 800, delay: 300, easing: 'ease-in-out' },
      )
      if (doneRef.current) return
      void run(q('pulse'), [{ opacity: 0.9, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(5)' }], { duration: 450 })
      await run(q('dot'), [{ transform: 'scale(1.7)' }, { transform: 'scale(1)' }], { duration: 300 })
      if (doneRef.current) return
      const target = dockTarget()
      if (!target) return finish()
      const dx = target.left + target.width / 2 - window.innerWidth / 2
      const dy = target.top + target.height / 2 - window.innerHeight / 2
      const scale = target.width / 40
      void run(bgRef.current, [{ opacity: 1 }, { opacity: 0 }], { duration: 500, easing: 'ease' })
      await run(
        wrapRef.current,
        [{ transform: `translate(0px,0px) scale(${START_SCALE})` }, { transform: `translate(${dx}px,${dy}px) scale(${scale})` }],
        { duration: 550, easing: 'cubic-bezier(.65,0,.35,1)' },
      )
      finish()
    }
    void sequence()

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') finish()
    }
    window.addEventListener('keydown', onKey)
    const safety = window.setTimeout(finish, 3500)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.clearTimeout(safety)
      root.classList.remove('ck-intro')
      anims.forEach((a) => a.cancel())
    }
  }, [playing])

  if (!playing) return null
  return (
    <div
      className="fixed inset-0 z-[100] grid cursor-pointer place-items-center"
      aria-hidden="true"
      onClick={() => finishRef.current()}
    >
      <div ref={bgRef} className="absolute inset-0 bg-page" />
      <div ref={wrapRef} className="relative h-10 w-10" style={{ transform: `scale(${START_SCALE})` }}>
        <CecchinoMark ref={markRef} className="block h-10 w-10" />
      </div>
      <p className="absolute bottom-6 left-1/2 -translate-x-1/2 text-[12px] text-muted">Tocca per saltare</p>
    </div>
  )
}
