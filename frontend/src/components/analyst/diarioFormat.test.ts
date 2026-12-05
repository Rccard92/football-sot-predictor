import { describe, expect, it } from 'vitest'
import { boxName, matchTypeTitle } from './diarioFormat'

describe('prompt K e M del 05/12/2026 sera', () => {
  it('K: due «Universidad de ...» si distinguono nella casella, i nomi corti restano', () => {
    expect(boxName('Universidad de Chile')).toBe('U. de Chile')
    expect(boxName('Universidad de Concepción')).toBe('U. de Concepción')
    expect(boxName('Deportes Iquique')).toBe('Dep. Iquique')
    expect(boxName('Nublense')).toBe('Nublense')
    expect(boxName(null)).toBe('?')
  })
  it('M: l’equilibrio aperto ha il suo testo al passaggio del mouse', () => {
    expect(matchTypeTitle('Equilibrio aperto', 'x')).toBe('quote 1 e 2 vicine, X alta: il book aspetta gol')
    expect(matchTypeTitle('Scala 1X', 'x')).toBe('x')
  })
})
