import { describe, expect, it } from 'vitest'
import { FALLBACK_ODDS, rng, simulate } from './progressionSim'

describe('simulazione delle progressioni (esempio)', () => {
  it('stesso seme, stessi numeri', () => {
    const a = simulate(FALLBACK_ODDS, { paths: 300 })
    const b = simulate(FALLBACK_ODDS, { paths: 300 })
    expect(a).toEqual(b)
  })

  it('generatore uniforme in [0, 1)', () => {
    const r = rng(1)
    for (let i = 0; i < 1000; i++) {
      const x = r()
      expect(x).toBeGreaterThanOrEqual(0)
      expect(x).toBeLessThan(1)
    }
  })

  it('più si punta, più si rischia; senza vantaggio la cassa scende', () => {
    const rows = simulate(FALLBACK_ODDS, { paths: 1500 })
    expect(rows.map((r) => r.pct)).toEqual([1, 2, 3, 4, 5])
    for (let i = 1; i < rows.length; i++) {
      expect(rows[i].ddTypical).toBeGreaterThan(rows[i - 1].ddTypical)
      expect(rows[i].stopShare).toBeGreaterThanOrEqual(rows[i - 1].stopShare)
    }
    // all'1% con ROI +4,5% su 200 giocate la cassa tipica sta intorno a +9%
    expect(rows[0].bankTypical).toBeGreaterThan(1050)
    expect(rows[0].bankTypical).toBeLessThan(1130)
    for (const r of rows) expect(r.noEdgeBank).toBeLessThan(1000)
  })
})
