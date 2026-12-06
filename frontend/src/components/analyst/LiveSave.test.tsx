/** @vitest-environment jsdom */
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { LiveState, MatchTableRow } from '../../lib/analystJournalApi'
import { LiveBadge, LiveSaveButton } from './LiveSave'

/** Correzioni di Giovanni del 06/12/2026, punto 10: giocate live. */
const live: LiveState = {
  today_fixture_id: 7,
  max_minute: 80,
  can_save: true,
  reason: null,
  status: '2H',
  elapsed: 63,
  minute: 63,
  minute_label: "63'",
  score_home: 0,
  score_away: 0,
  fetched_at: '2099-11-24T19:05:00+00:00',
  signs: [
    { key: 'UNDER_2_5', label: 'Under 2.5', group: 'UNDER / OVER', savable: true, why_not: null, pre_value: 0.05 },
    { key: 'DRAW_PT', label: 'X PT', group: 'PRIMO TEMPO', savable: false, why_not: "Segno del primo tempo dopo il 45': non si salva", pre_value: null },
  ],
  sign: null,
}

const getLiveState = vi.fn((_id: number, key?: string | null, quota?: number | null) =>
  Promise.resolve<LiveState>(
    key
      ? {
          ...live,
          sign: {
            key,
            label: 'Under 2.5',
            q: quota ?? null,
            q_source: 'live',
            quota_cecchino: 2.2,
            value: null,
            pre_value: 0.05,
            state: quota != null && quota < 2 ? 'out' : 'playable',
            reasons: quota != null && quota < 2 ? [{ code: 'sotto_minimo', text: 'Sotto la quota minima 2,00' }] : [],
            notes: [],
            nd: 'R1, anomalia, valore e quota Under ≥ quota Cecchino × 1,15: n.d. in live',
            why_not: null,
          },
        }
      : live,
  ),
)

vi.mock('../../lib/analystJournalApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/analystJournalApi')>()),
  getLiveState: (id: number, key?: string | null, quota?: number | null) => getLiveState(id, key, quota),
  createEntry: vi.fn(() => Promise.resolve({ entry: { id: 9, market_label: 'Under 2.5', quota: 2.1, live: { is_live: true, minute: 63, minute_label: "63'", score_home: 0, score_away: 0, saved_at: '2099-11-24T19:05:10+00:00', check: 'ok' } } })),
}))
vi.mock('../../lib/progressionApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/progressionApi')>()),
  listProgressions: vi.fn(() => Promise.resolve({ mine: null, is_admin: false, rules: {} })),
}))

const row = {
  today_fixture_id: 7,
  kickoff: new Date(Date.now() - 70 * 60 * 1000).toISOString(),
  home_team: 'Juve Stabia',
  away_team: 'Catanzaro',
  league: 'Serie B',
  started: true,
} as unknown as MatchTableRow

describe('giocate live (punto 10)', () => {
  afterEach(cleanup)

  it('badge viola con minuto e risultato, «da verificare» accanto', () => {
    render(<LiveBadge live={{ is_live: true, minute: 63, minute_label: "63'", score_home: 0, score_away: 0, saved_at: null, check: 'da_verificare', check_reason: 'gol al 62' }} />)
    expect(screen.getByTestId('badge-live').textContent).toBe("LIVE 63' · 0-0")
    expect(screen.getByText('da verificare')).toBeTruthy()
  })

  it('pulsante fino all’80′, segno del PT non salvabile, fascia sulla quota live', async () => {
    render(<LiveSaveButton row={row} />)
    const btn = await screen.findByTestId('salva-giocata-live')
    expect(btn.textContent).toContain("+ Salva giocata live · 63' · 0-0")
    await userEvent.click(btn)
    const dialog = screen.getByRole('dialog', { name: 'Giocata live' })
    const option = within(dialog).getByRole('option', { name: /X PT/ }) as HTMLOptionElement
    expect(option.disabled).toBe(true)
    await userEvent.selectOptions(within(dialog).getByLabelText('Segno live'), 'UNDER_2_5')
    await userEvent.type(within(dialog).getByLabelText('Quota live Bet365'), '1,45')
    expect(await within(dialog).findByText('Sotto la quota minima 2,00')).toBeTruthy()
    expect(within(dialog).getByText(/n\.d\. in live/)).toBeTruthy()
    expect((within(dialog).getByTestId('conferma-giocata-live') as HTMLButtonElement).disabled).toBe(true)
    expect(within(dialog).getByText('Compra come eccezione')).toBeTruthy()
  })

  it('oltre l’80′ il pulsante non c’è', async () => {
    getLiveState.mockImplementationOnce(() => Promise.resolve({ ...live, can_save: false, reason: "Oltre l'80': la giocata live non si salva più" }))
    render(<LiveSaveButton row={row} />)
    expect((await screen.findByTestId('live-non-salvabile')).textContent).toContain("Oltre l'80'")
    expect(screen.queryByTestId('salva-giocata-live')).toBeNull()
  })
})
