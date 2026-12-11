import { describe, expect, it } from 'vitest'

import { quotaVerdict } from './v5QuotaVerdict'

describe('quotaVerdict', () => {
  it('segue gli esempi della richiesta (minima 1,50, stima 70%)', () => {
    expect(quotaVerdict(1.15, 1.5, 0.7)?.kind).toBe('no')
    expect(quotaVerdict(1.6, 1.5, 0.7)?.kind).toBe('si')
    expect(quotaVerdict(2.8, 1.5, 0.7)?.kind).toBe('alta')
  })

  it('Udinese over 5,5 a 2,25 con stima 64%: spia', () => {
    const v = quotaVerdict(2.25, 1.63, 0.6447)
    expect(v?.kind).toBe('alta')
    expect(v?.implied).toBeCloseTo(0.444, 3)
  })

  it('la quota minima esatta conviene', () => {
    expect(quotaVerdict(1.5, 1.5, 0.7)?.kind).toBe('si')
  })

  it('senza dati non dice niente', () => {
    expect(quotaVerdict(1.6, null, 0.7)).toBeNull()
    expect(quotaVerdict(1.6, 1.5, null)).toBeNull()
    expect(quotaVerdict(Number.NaN, 1.5, 0.7)).toBeNull()
    expect(quotaVerdict(1, 1.5, 0.7)).toBeNull()
  })
})
