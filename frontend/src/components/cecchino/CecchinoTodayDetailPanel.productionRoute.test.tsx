/** @vitest-environment jsdom */
import { describe, expect, it, afterEach, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { CecchinoTodayDetailPanel } from './CecchinoTodayDetailPanel'
import type { CecchinoTodayDetailResponse } from '../../lib/cecchinoTodayApi'

const fetchV5 = vi.fn()
vi.mock('../../lib/cecchinoV5Api', () => ({
  fetchV5TodayFixture: (id: number) => fetchV5(id),
}))

function baseDetail(overrides: Partial<CecchinoTodayDetailResponse> = {}): CecchinoTodayDetailResponse {
  return {
    status: 'ok',
    id: 1,
    today_fixture_id: 1,
    provider_fixture_id: 100,
    scan_date: '2026-12-05',
    home_team_name: 'Home',
    away_team_name: 'Away',
    ...overrides,
  } as CecchinoTodayDetailResponse
}

describe('CecchinoTodayDetailPanel dal 05/12/2026: solo V5', () => {
  afterEach(() => {
    cleanup()
    fetchV5.mockReset()
  })

  it('niente tab dei motori congelati, carica solo la V5', () => {
    fetchV5.mockReturnValue(new Promise(() => undefined))
    render(
      <MemoryRouter>
        <CecchinoTodayDetailPanel detail={baseDetail()} />
      </MemoryRouter>,
    )
    expect(screen.queryByRole('tablist', { name: 'Motore di analisi' })).toBeNull()
    expect(document.body.textContent).not.toContain('Indice di Acquistabilità V3.6')
    expect(fetchV5).toHaveBeenCalledWith(1)
  })
})
