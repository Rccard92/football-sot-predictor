/** @vitest-environment jsdom */
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PlayCheck } from '../../lib/analystJournalApi'
import { AddToJournalButton } from './AddToJournalButton'

vi.mock('../../contexts/AuthContext', () => ({
  useOptionalAuth: () => ({ me: { id: 1 }, canSee: () => true }),
}))

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

const previewSegni = vi.fn((p: { marketKey: string; quota: number }) =>
  Promise.resolve({
    segni: {
      kind: p.marketKey === 'DRAW' ? 'X' : 'XPT',
      title: p.marketKey === 'DRAW' ? 'Progressione Segni X' : 'Progressione Segni X PT',
      dest: p.quota >= 3 ? 'segni' : 'carta',
      reason: p.quota >= 3 ? null : 'quota sotto il minimo della progressione Segni (quota minima 3,00)',
      progression_id: null,
      stake: p.quota >= 3 ? '4.00' : null,
      mode: p.quota >= 3 ? 'reale' : null,
      opened: true,
      needs_cap_reason: false,
    },
  }),
)
vi.mock('../../lib/segniApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/segniApi')>()),
  previewSegni: (p: { marketKey: string; quota: number }) => previewSegni(p),
}))

const createEntry = vi.fn((input: unknown) => Promise.resolve({ entry: { ...(input as object), id: 99 } }))
const savePaperPlay = vi.fn(() => Promise.resolve({ saved: true }))
const uploadEntryPhoto = vi.fn(() => Promise.resolve({ photo: {} }))
let check: PlayCheck = { match_type: null, quota_cecchino: null, warnings: [], checklist_warning: null, rule: null }

vi.mock('../../lib/analystJournalApi', async (orig) => ({
  ...(await orig<typeof import('../../lib/analystJournalApi')>()),
  getJournalMeta: vi.fn(() => Promise.resolve({ checklist: [], markets: [], can_write: true, user_id: 1, is_admin: false })),
  getFixtureInfo: vi.fn(() =>
    Promise.resolve({
      fixture: {
        today_fixture_id: 7,
        match_date: '2026-11-09',
        kickoff: '2099-11-09T19:00:00+00:00',
        started: false,
        league_name: 'Serie Z',
        country_name: 'Italia',
        home_team: 'Casa FC',
        away_team: 'Ospite FC',
        odds_checked_at: '2026-11-08T05:22:00+00:00',
      },
      markets: [
        { key: 'UNDER_2_5', label: 'Under 2.5', group: 'Under', quota_book: 1.85, prob_cecchino: 0.55 },
        { key: 'DRAW', label: 'X', group: '1X2', quota_book: 3.2, prob_cecchino: 0.3 },
      ],
      hints: {},
      my_entries: [],
    }),
  ),
  listCycles: vi.fn(() => Promise.resolve({ cycles: [] })),
  checkPlay: vi.fn(() => Promise.resolve(check)),
  getAdvice: (...a: unknown[]) => getAdvice(...(a as [])),
  createEntry: (input: unknown) => createEntry(input),
  savePaperPlay: (...a: unknown[]) => savePaperPlay(...(a as [])),
  uploadEntryPhoto: (...a: unknown[]) => uploadEntryPhoto(...(a as [])),
  searchNews: (...a: unknown[]) => searchNews(...(a as [])),
}))

/** «Consigli del tool» (30/12/2026, punto 12) */
const getAdvice = vi.fn(() =>
  Promise.resolve({
    advice: {
      at: '2026-12-30T10:00:00+00:00',
      items: [
        { key: 'low_quota', tone: 'red', text: 'SOTTO 1,45: la puntata è quella di quota 1,45, non di più.' },
        { key: 'day_count', tone: 'yellow', text: '5ª giocata di oggi, tetto 5: solo un avviso' },
      ],
      probability: { tool_pct: 78, band: '75-79', pct: 71.2, n: 1240, from: '2026-09-21', to: '2026-12-29' },
    },
  }),
)

let searchFailed = false
const searchNews = vi.fn(() =>
  Promise.resolve({
    failed: searchFailed,
    search_id: 5,
    version: 'notizia v1',
    at: '2026-12-18T19:02:00+00:00',
    market_key: 'UNDER_2_5',
    quota: 1.9,
    quota_source: 'bet365',
    bookmaker: 'Bet365',
    lineups_out: true,
    proposal: { answer: 'formazione_sorpresa', text: 'Casa: manca 1 titolare abituale (portiere Sommi)' },
    proposal_label: 'Formazione a sorpresa',
    A: { status: 'non_coperto', status_label: 'campionato non coperto', note: null, read_at: '2026-12-18T19:02:00+00:00', teams: { Casa: [], Ospiti: [] } },
    B: {
      status: 'dati_presenti',
      status_label: 'dati presenti',
      note: null,
      lineups_out: true,
      teams: {
        Casa: { name: 'Casa FC', games: 10, short_history: false, keeper: 'Sommi', keepers_alternate: false, missing_count: 1, keeper_missing: true, missing: [{ id: 1, name: 'Sommi', pos: 'G', role: 'portiere', keeper: true }] },
        Ospiti: { name: 'Ospite FC', games: 10, short_history: false, keeper: null, keepers_alternate: true, missing_count: 0, keeper_missing: false, missing: [] },
      },
    },
    C: { status: 'errore_fonte', status_label: 'errore della fonte', duplicates: 0, teams: { Casa: { items: [], duplicates: 0, error: true }, Ospiti: { items: [], duplicates: 0, error: true } } },
  }),
)

/** «Notizia dell'ultima ora?» (16/12/2026): risponde «No» (dal 20/12 dopo la ricerca, che parte da sola) */
async function fillAnswers() {
  await screen.findByText(/Proposta del tool/)
  await userEvent.click(screen.getByRole('group', { name: "Notizia dell'ultima ora?" }).querySelector('button')!)
}

describe('Prima di salvare (capitolato del 24/11/2026)', () => {
  afterEach(() => {
    cleanup()
    createEntry.mockClear()
    savePaperPlay.mockClear()
    searchNews.mockClear()
    previewSegni.mockClear()
    searchFailed = false
    window.localStorage.clear()
    check = { match_type: null, quota_cecchino: null, warnings: [], checklist_warning: null, rule: null }
  })

  it('notizia e «cosa potrebbe smentire» facoltative: consigli del tool sopra il pulsante, si salva lo stesso', async () => {
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="UNDER_2_5" quota={1.4} />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    await screen.findByText(/Casa FC – Ospite FC/)
    await userEvent.type(screen.getByPlaceholderText('es. 1,85'), '1,40')
    await userEvent.type(screen.getByPlaceholderText('es. Bet365'), 'Sisal')
    const box = await screen.findByTestId('consigli-del-tool')
    expect(box.textContent).toContain('SOTTO 1,45')
    expect(box.textContent).toContain('5ª giocata di oggi')
    expect(box.textContent).toContain('probabilità corretta 71,2% (1.240 casi dal 21/09 al 29/12)')
    const save = screen.getByRole('button', { name: 'Salva nel diario' })
    expect(box.compareDocumentPosition(save) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    await userEvent.click(save)
    expect(createEntry).toHaveBeenCalledTimes(1)
    expect(createEntry.mock.calls[0][0]).toMatchObject({ quota: 1.4, exception: false })
    expect((createEntry.mock.calls[0][0] as { risk_note?: string }).risk_note).toBeUndefined()
  })

  it('quota presa e bookmaker obbligatori, notizia e «cosa potrebbe smentire» si salvano se scritte', async () => {
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="UNDER_2_5" quota={1.85} />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    await screen.findByText(/Casa FC – Ospite FC/)
    const quota = screen.getByPlaceholderText('es. 1,85') as HTMLInputElement
    expect(quota.value).toBe('')
    expect(screen.getByText(/Quota del tool/).textContent).toContain('1,85')
    expect(screen.getByText(/Quote lette/).textContent).toContain('più di 12 ore')
    // la vecchia checklist di 16 voci non c'e' piu'
    expect(screen.queryByText(/Scheda pronostico/)).toBeNull()

    const save = () => userEvent.click(screen.getByRole('button', { name: 'Salva nel diario' }))
    await save()
    expect(await screen.findByText('Scrivi la quota presa')).toBeTruthy()
    await userEvent.type(quota, '1,92')
    await save()
    expect(await screen.findByText('Scrivi il bookmaker della quota presa')).toBeTruthy()
    await userEvent.type(screen.getByPlaceholderText('es. Bet365'), 'Sisal')
    await fillAnswers()
    expect(createEntry).not.toHaveBeenCalled()

    await userEvent.type(screen.getByPlaceholderText(/Il Catanzaro ha giocato/), 'Se la casa segna presto la gara si apre')
    await save()
    expect(createEntry).toHaveBeenCalledTimes(1)
    expect(createEntry.mock.calls[0][0]).toMatchObject({
      market_key: 'UNDER_2_5',
      quota: 1.92,
      bookmaker: 'Sisal',
      news: { answer: 'no', text: '' },
      risk_note: 'Se la casa segna presto la gara si apre',
      exception: false,
    })
    expect(window.localStorage.getItem('diario-ultimo-bookmaker')).toBe('Sisal')
  })

  it('Cerca notizie: tre riquadri, proposta preselezionata con il motivo, poi l\'analista la cambia', async () => {
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="UNDER_2_5" quota={1.85} />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    await screen.findByText(/Casa FC – Ospite FC/)
    // le tre domande di prima non ci sono piu'
    expect(screen.queryByRole('group', { name: 'Cambio allenatore o crisi' })).toBeNull()
    // 20/12/2026: la ricerca parte da sola all'apertura; «Cerca di nuovo» solo se non è riuscita
    expect(await screen.findByText(/campionato non coperto/)).toBeTruthy()
    expect(searchNews).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('button', { name: 'Cerca di nuovo' })).toBeNull()
    expect(screen.getByText(/portieri in alternanza/)).toBeTruthy()
    expect(screen.getAllByText(/errore della fonte/).length).toBeGreaterThan(0)
    expect(screen.getByText(/Proposta del tool: «Formazione a sorpresa»/).textContent).toContain('portiere Sommi')
    const pressed = screen.getByRole('button', { name: 'Formazione a sorpresa' })
    expect(pressed.getAttribute('aria-pressed')).toBe('true')
    expect((screen.getByLabelText('Testo della notizia') as HTMLInputElement).value).toBe('Casa: manca 1 titolare abituale (portiere Sommi)')
    await userEvent.click(screen.getByRole('button', { name: 'No' }))
    expect(screen.getByText(/l'hai cambiata/)).toBeTruthy()
    await userEvent.type(screen.getByPlaceholderText('es. 1,85'), '1,92')
    await userEvent.type(screen.getByPlaceholderText('es. Bet365'), 'Bet365')
    await userEvent.type(screen.getByPlaceholderText(/Il Catanzaro ha giocato/), 'Se la casa segna presto la gara si apre')
    await userEvent.click(screen.getByRole('button', { name: 'Salva nel diario' }))
    expect(createEntry.mock.calls[0][0]).toMatchObject({ news: { answer: 'no', text: '', search_id: 5 } })
  })

  it('segno bloccato: si salva sulla carta e si registra solo come eccezione con il motivo (modifiche 4 e 11)', async () => {
    check = {
      match_type: null,
      quota_cecchino: 2.26,
      warnings: [],
      checklist_warning: null,
      rule: null,
      sign: {
        key: 'UNDER_2_5',
        label: 'Under 2.5',
        group: 'UNDER / OVER',
        q: 1.8,
        q_at: '2099-11-09T05:00:00+00:00',
        q_source: 'morning',
        morning: 1.8,
        change: null,
        prob_book: 0.53,
        quota_cecchino: 2.26,
        prob_cecchino: 0.44,
        value: -0.2,
        state: 'blocked',
        reasons: [{ code: 'r1', rule: 'R1', text: 'R1 · book 15% sotto il Cecchino', short: 'R1' }],
        notes: [],
      },
      quota_gap: { pct: 0.06, text: 'La quota presa è diversa da quella del tool di 6%: controlla' },
      alerts: [{ code: 'p27', text: '⚠ P27 · favorita senza nulla da giocarsi' }],
    }
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="UNDER_2_5" />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    expect(await screen.findByText('Bloccato: si compra solo come eccezione')).toBeTruthy()
    expect(screen.getByText('R1 · book 15% sotto il Cecchino')).toBeTruthy()
    expect(savePaperPlay).toHaveBeenCalledWith(7, 'UNDER_2_5')
    // promemoria della modifica 17 sotto «Motivazione particolare»
    expect(screen.getByText('⚠ P27 · favorita senza nulla da giocarsi')).toBeTruthy()
    expect(screen.getByText(/diversa da quella del tool di 6%/)).toBeTruthy()

    await userEvent.type(screen.getByPlaceholderText('es. 1,85'), '1,90')
    await userEvent.type(screen.getByPlaceholderText('es. Bet365'), 'Bet365')
    await fillAnswers()
    await userEvent.type(screen.getByPlaceholderText(/Il Catanzaro ha giocato/), 'Se il pressing alto non regge al ritmo')
    const register = screen.getByRole('button', { name: 'Salva eccezione' })
    await userEvent.click(register)
    expect(await screen.findByText(/Scrivi il motivo dell'eccezione/)).toBeTruthy()
    await userEvent.type(screen.getByPlaceholderText(/formazione ufficiale con 3 attaccanti/), 'formazione ufficiale uscita dopo le 6')
    await userEvent.click(register)
    expect(createEntry).toHaveBeenCalledTimes(1)
    expect(createEntry.mock.calls[0][0]).toMatchObject({ exception: true, exception_reason: 'formazione ufficiale uscita dopo le 6' })
  })
})

describe('X e X PT (20/12/2026)', () => {
  afterEach(() => {
    cleanup()
    createEntry.mockClear()
    searchNews.mockClear()
    previewSegni.mockClear()
    searchFailed = false
  })

  it('la ricerca non riuscita mostra «Cerca di nuovo» e le risposte si danno lo stesso', async () => {
    searchFailed = true
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="UNDER_2_5" quota={1.85} />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    const again = await screen.findByRole('button', { name: 'Cerca di nuovo' })
    expect((screen.getByRole('button', { name: 'No' }) as HTMLButtonElement).disabled).toBe(false)
    await userEvent.click(again)
    expect(searchNews).toHaveBeenCalledTimes(2)
  })

  it('la X entra da sola nella progressione Segni: niente «Metti in progressione», niente puntata da scrivere', async () => {
    render(<AddToJournalButton todayFixtureId={7} source="tabella" marketKey="DRAW" quota={3.2} />)
    await userEvent.click(screen.getByTestId('add-to-journal'))
    await screen.findByText(/Casa FC – Ospite FC/)
    expect(screen.queryByTestId('metti-in-progressione')).toBeNull()
    expect(screen.getByTestId('segni-pick').textContent).toContain('Scrivi la quota presa')
    await userEvent.type(screen.getByPlaceholderText('es. 1,85'), '2,90')
    expect(await screen.findByText(/Resta sulla carta, fuori da tutte le progressioni: quota sotto il minimo/)).toBeTruthy()
    await userEvent.clear(screen.getByPlaceholderText('es. 1,85'))
    await userEvent.type(screen.getByPlaceholderText('es. 1,85'), '3,20')
    expect(await screen.findByText(/Entra da sola nella Progressione Segni X: puntata 4,00 € con soldi veri/)).toBeTruthy()
    expect(screen.getByText(/si apre adesso/)).toBeTruthy()
    expect(screen.queryByText('Puntata (€)')).toBeNull()
    await userEvent.type(screen.getByPlaceholderText('es. Bet365'), 'Bet365')
    await fillAnswers()
    await userEvent.type(screen.getByPlaceholderText(/Il Catanzaro ha giocato/), 'Se la casa segna presto la gara si apre')
    await userEvent.click(screen.getByRole('button', { name: 'Salva nel diario' }))
    expect(createEntry).toHaveBeenCalledTimes(1)
    expect(createEntry.mock.calls[0][0]).toMatchObject({ market_key: 'DRAW', quota: 3.2, stake: null, cycle_id: null })
  })
})
