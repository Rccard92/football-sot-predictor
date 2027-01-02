/** Doppia in preparazione (Giovanni, 01/01/2027): le gambe scelte restano mentre si passa da Tabella a Giocate a
 *  Progressioni, così la seconda gara si può cercare con calma. Una sola doppia alla volta, di un solo analista. */

import { useSyncExternalStore } from 'react'

export type ComboLeg = { progressionId: number; entryId: number; game: string; sign: string }
type Draft = {
  legs: ComboLeg[]
  /** finestra «Crea doppia» aperta */
  open: boolean
  /** progressione scelta quando non c'è ancora una gamba */
  progressionId: number | null
  /** aumenta a ogni doppia salvata: le pagine si ricaricano */
  saved: number
}

const KEY = 'diario-doppia-in-preparazione'
const MAX_LEGS = 2

function stored(): ComboLeg[] {
  try {
    const raw: unknown = JSON.parse(window.sessionStorage.getItem(KEY) ?? '[]')
    return Array.isArray(raw) ? (raw as ComboLeg[]).filter((l) => l && Number(l.entryId) > 0 && Number(l.progressionId) > 0).slice(0, MAX_LEGS) : []
  } catch {
    return []
  }
}

let state: Draft = { legs: stored(), open: false, progressionId: null, saved: 0 }
const listeners = new Set<() => void>()

function set(next: Partial<Draft>) {
  state = { ...state, ...next }
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(state.legs))
  } catch {
    // senza memoria del browser la doppia resta solo finché la pagina è aperta
  }
  listeners.forEach((l) => l())
}

export const comboDraft = {
  get: () => state,
  /** Aggiunge una gamba. Se le gambe già scelte sono di un altro analista si riparte da questa. */
  add(leg: ComboLeg) {
    const same = state.legs.filter((l) => l.progressionId === leg.progressionId && l.entryId !== leg.entryId)
    set({ legs: [...same.slice(0, MAX_LEGS - 1), leg], progressionId: leg.progressionId })
  },
  remove: (entryId: number) => set({ legs: state.legs.filter((l) => l.entryId !== entryId) }),
  /** La finestra scrive tutte e due le scelte insieme. */
  setLegs: (legs: ComboLeg[]) => set({ legs: legs.slice(0, MAX_LEGS) }),
  clear: () => set({ legs: [], open: false, progressionId: null }),
  openSheet: (progressionId?: number | null) => {
    const keep = progressionId == null || state.legs.every((l) => l.progressionId === progressionId)
    set({ open: true, legs: keep ? state.legs : [], progressionId: progressionId ?? state.legs[0]?.progressionId ?? state.progressionId })
  },
  closeSheet: () => set({ open: false }),
  done: () => set({ legs: [], open: false, progressionId: null, saved: state.saved + 1 }),
}

const subscribe = (fn: () => void) => {
  listeners.add(fn)
  return () => void listeners.delete(fn)
}

export const useComboDraft = () => useSyncExternalStore(subscribe, comboDraft.get, comboDraft.get)
/** Numero che cambia a ogni doppia salvata. */
export const useComboSaved = () => useSyncExternalStore(subscribe, () => state.saved, () => 0)
