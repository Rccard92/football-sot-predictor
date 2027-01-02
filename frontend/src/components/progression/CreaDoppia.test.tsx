/** @vitest-environment jsdom */
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { comboDraft } from '../../lib/comboDraft'
import type { ComboCheck, ComboOption, ProgList } from '../../lib/progressionApi'
import * as api from '../../lib/progressionApi'
import { AddToComboButton, ComboHost } from './CreaDoppia'

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))
vi.mock('../../lib/progressionApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/progressionApi')>()),
  listProgressions: vi.fn(),
  getComboOptions: vi.fn(),
  checkCombo: vi.fn(),
  addCombo: vi.fn(),
}))

const option = (id: number, home: string, extra: Partial<ComboOption> = {}): ComboOption => ({
  entry_id: id,
  today_fixture_id: id * 10,
  match: `p|${id}`,
  home_team: home,
  away_team: 'Ospite',
  league_name: 'Serie B',
  kickoff: '2099-01-02T18:00:00+00:00',
  market_key: 'OVER_1_5',
  market_label: 'Over 1.5',
  quota: '1.40',
  bookmaker: 'Bet365',
  in_progression: false,
  ...extra,
})
const advice = (text: string) => ({ at: '', items: [{ key: 'too_sure', tone: 'yellow' as const, text }], probability: null })
const check = (warnings: ComboCheck['warnings']) =>
  ({
    ok: true,
    blocked: null,
    checks: [],
    legs: [
      { entry_id: 1, advice: advice('Modello troppo sicuro') },
      { entry_id: 2, advice: advice('Partita già giocata da Cristian') },
    ],
    quota: '1.96',
    quota_product: '1.96',
    stake: '18.86',
    bookmaker: 'Bet365',
    warnings,
  }) as unknown as ComboCheck

const prog = (id: number, name: string) => ({ id, user_id: id, user_name: name, status: 'attiva' })
const admin = { is_admin: true, mine: null, admin: { progressions: [prog(1, 'Giovanni'), prog(2, 'Cristian')] } } as unknown as ProgList

const host = (extra: React.ReactNode = null) =>
  render(
    <MemoryRouter initialEntries={['/progressioni']}>
      {extra}
      <ComboHost />
    </MemoryRouter>,
  )

beforeEach(() => {
  vi.mocked(api.listProgressions).mockResolvedValue(admin)
  vi.mocked(api.getComboOptions).mockResolvedValue({ progression_id: 2, blocked: null, options: [option(1, 'Roma'), option(2, 'Lazio'), option(3, 'Napoli', { in_progression: true })] })
})
afterEach(() => {
  cleanup()
  comboDraft.clear()
  vi.clearAllMocks()
})

describe('Crea doppia', () => {
  it("l'amministratore sceglie analista e due gambe, legge consigli e avviso della terza aperta, e salva", async () => {
    vi.mocked(api.checkCombo).mockResolvedValue(check([{ key: 'open_combos', tone: 'yellow', text: 'Hai già 2 doppie aperte' }, { key: 'margin', tone: 'yellow', text: 'Margine doppio' }]))
    vi.mocked(api.addCombo).mockResolvedValue({ added: { ...check([]), row_id: 9 } })
    comboDraft.openSheet(2)
    host()
    expect(((await screen.findByLabelText('Analista')) as HTMLSelectElement).value).toBe('2')
    const user = userEvent.setup()
    await user.selectOptions(await screen.findByLabelText('Gamba 1'), '1')
    const second = screen.getByLabelText('Gamba 2')
    expect((within(second).getByRole('option', { name: /Roma/ }) as HTMLOptionElement).disabled).toBe(true) // gare diverse
    await user.selectOptions(second, '2')
    expect(await screen.findByText('Hai già 2 doppie aperte')).toBeTruthy()
    expect(screen.getByText('Margine doppio')).toBeTruthy()
    expect(screen.getByText('Modello troppo sicuro')).toBeTruthy()
    expect(screen.getByText('Partita già giocata da Cristian')).toBeTruthy()
    const save = screen.getByRole('button', { name: 'Salva doppia' }) as HTMLButtonElement
    expect(save.disabled).toBe(false)
    await user.click(save)
    await waitFor(() => expect(api.addCombo).toHaveBeenCalledWith(2, [1, 2], null, 'Bet365'))
    await waitFor(() => expect(screen.queryByText('Gamba 1')).toBeNull())
    expect(comboDraft.get().saved).toBeGreaterThan(0)
  })

  it('«Aggiungi a doppia» usa la giocata già salvata su quella gara e apre la finestra', async () => {
    host(<AddToComboButton todayFixtureId={20} canSave />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Aggiungi a doppia' }))
    await waitFor(() => expect(comboDraft.get().open).toBe(true))
    expect(comboDraft.get().legs.map((l) => l.entryId)).toEqual([2])
  })

  it('una gamba non più usabile viene tolta dalla scelta', async () => {
    comboDraft.add({ progressionId: 2, entryId: 99, game: 'Vecchia – Gara', sign: '1 a 1,50' })
    comboDraft.openSheet()
    host()
    await waitFor(() => expect(comboDraft.get().legs).toEqual([]))
  })
})
