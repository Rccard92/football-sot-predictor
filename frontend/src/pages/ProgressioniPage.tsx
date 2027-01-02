/** Progressioni (Prompt P di Giovanni, rivisto il 05/12/2026 con le 11 schermate): la mia cassa (P1), il report del
 *  mese (P3) e la vista amministratori (P4). Stesse carte e colori della Dashboard (Campo/Notte). I conti li fa il
 *  server; qui si fanno solo la simulazione d'esempio (lib/progressionSim.ts) e i due mesi d'esempio del report.
 *  Indirizzi: /progressioni, /progressioni/:id, /progressioni/:id/mesi; la stessa pagina si apre anche dentro la
 *  scheda «Progressioni» del Diario. */

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import {
  approveMonth,
  approvePct,
  dayShort,
  eur,
  getMonthRows,
  getMonths,
  getProgression,
  listProgressions,
  monthName,
  monthsExportUrl,
  nextMonthName,
  openProgression,
  quotaText,
  refreshLive,
  requestPct,
  rowTitle,
  saveProgRules,
  setComboStake,
  setPct,
  setProgressionStatus,
  setProgStake,
  thousands,
  type AdminOverview,
  type ProgDetail,
  type ProgLeg,
  type ProgList,
  type ProgMonth,
  type ProgRow,
  type ProgRules,
  type ProgSummary,
} from '../lib/progressionApi'
import { RISK_NO_EDGE, RISK_WITH_EDGE, T, comma, type RiskNumbers, type RiskRow } from '../components/progression/progressionTexts'
import { LiveAnnulledText, LiveBadgeText } from '../components/analyst/LiveSave'
import { Bar, btnDanger, btnGhost, btnOutline, btnPrimary, Card, cardTitle, OutcomeBadge, Sheet, Stat, StatusBadge } from '../components/progression/ui'
import { CapitalRegisterCard, MonthEndBox } from '../components/progression/Capitale'
import { clvPct, DoppieBox, PaperTag, WarnList } from '../components/progression/Doppie'
import { ComboHost } from '../components/progression/CreaDoppia'
import { comboDraft, useComboSaved } from '../lib/comboDraft'
import { LowQuotaTag, SegniSection, segniMiniText, SegniTag } from '../components/progression/SegniPanel'
import type { Quota145Row } from '../lib/progressionApi'

const n = (v: string | number | null | undefined) => (v === null || v === undefined || v === '' ? 0 : Number(v))
const errText = (e: unknown) => (e instanceof Error ? e.message : 'Errore')
const pctText = (v: string | number | null | undefined) => (v === null || v === undefined ? '—' : `${String(v).replace('.', ',')}%`)
const pct1 = (x: number) => `${(x * 100).toLocaleString('it-IT', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}%`
const signedPct = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x).toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`
const clvShort = (c: { plays: number; mean_pct: number | null } | undefined) => (!c || c.mean_pct === null ? 'n.d.' : signedPct(c.mean_pct))
const clvLong = (c: { plays: number; mean_pct: number | null } | undefined) =>
  !c || c.mean_pct === null ? `CLV non ancora letto (${c?.plays ?? 0} giocate)` : `CLV ${signedPct(c.mean_pct)} su ${c.plays} giocate`
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const euro0 = (x: number) => `${thousands(String(Math.round(x)))} €`
const REFRESH_MS = 60_000
const hourOf = (x: Date) => x.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' })
const boughtAt = (iso: string) => `comprata ${new Date(iso).toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit', timeZone: 'Europe/Rome' })} alle ${hourOf(new Date(iso))}`
const ghostTone = (tone: string) => btnGhost.replace('text-ink', tone)

function Loading({ text = 'Carico…' }: { text?: string }) {
  return <p className="py-10 text-center text-[14px] text-muted">{text}</p>
}

function ErrorBox({ text }: { text: string }) {
  return <p className="rounded-2xl bg-loss-bg px-4 py-3 text-[14px] text-loss">{text}</p>
}

function PageHead({ kicker, title, sub, right }: { kicker: string; title: string; sub?: string; right?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <p className={cardTitle}>{kicker}</p>
        <h1 className="mt-1 text-[22px] font-semibold leading-tight text-ink sm:text-[26px]">{title}</h1>
        {sub ? <p className="mt-1 text-[14px] text-muted">{sub}</p> : null}
      </div>
      {right ? <div className="flex flex-wrap items-center gap-2">{right}</div> : null}
    </header>
  )
}

/* --------------------------------------------------------------------------------------------------- */
/* Pagina e smistamento                                                                                 */
/* --------------------------------------------------------------------------------------------------- */

export function ProgressioniPage() {
  const { id } = useParams()
  const { pathname } = useLocation()
  const pid = id ? Number(id) : null
  return (
    <div className="ck-enter mx-auto w-full max-w-[1240px] space-y-4 sm:space-y-5">
      {pid && pathname.replace(/\/+$/, '').endsWith('/mesi') ? <MonthsView id={pid} /> : pid ? <DetailView id={pid} /> : <ProgressioniHome />}
      <ComboHost />
    </div>
  )
}

/** /progressioni e scheda del Diario: la propria progressione (P1) e, per gli amministratori, la vista di tutti (P4). */
export function ProgressioniHome({ onGoGiocate }: { embedded?: boolean; onGoGiocate?: () => void }) {
  const [data, setData] = useState<ProgList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => {
    listProgressions().then(
      (d) => {
        setData(d)
        setError(null)
      },
      (e: unknown) => setError(errText(e)),
    )
  }, [])
  const comboSaved = useComboSaved()
  useEffect(() => load(), [load, comboSaved])

  if (error) return <ErrorBox text={error} />
  if (!data) return <Loading />
  const mine = data.mine && data.mine.status !== 'chiusa' ? data.mine : null
  return (
    <div className="space-y-6 sm:space-y-8">
      {data.is_admin && data.admin ? <AdminPanel ov={data.admin} onChanged={load} /> : null}
      {mine ? <DetailView id={mine.id} onGoGiocate={onGoGiocate} /> : null}
      {!mine && !data.is_admin ? (
        <Card className="p-5">
          <p className="text-[14px] font-semibold text-ink">Nessuna progressione aperta</p>
          <p className="mt-1 text-[14px] text-muted">La progressione la apre l’amministratore con la cassa iniziale. Finché non c’è, le giocate restano solo nel Diario.</p>
        </Card>
      ) : null}
      {/* 20/12/2026 (cassa unica): i riquadri Segni dell'analista stanno sotto la sua progressione; qui tutti gli
          analisti per l'amministratore, o le Segni di chi non ha una progressione aperta */}
      {data.is_admin || !mine ? (
        <SegniSection
          doppie={(data.admin?.progressions ?? [])
            .filter((p) => p.doppie && p.status !== 'chiusa')
            .map((p) => ({ userId: p.user_id, name: p.user_name, box: <DoppieBox d={p.doppie!} onCreate={p.status === 'attiva' ? () => comboDraft.openSheet(p.id) : undefined} /> }))}
        />
      ) : null}
    </div>
  )
}

/* --------------------------------------------------------------------------------------------------- */
/* P1 — la mia cassa                                                                                    */
/* --------------------------------------------------------------------------------------------------- */

/** Numeri del riquadro del rischio sotto il menù, dalla tabella dei rischi del CF (06/12/2026, punto 6). */
function riskNumbers(pct: number): RiskNumbers | null {
  const row = RISK_WITH_EDGE.find((r) => r.pct === pct)
  const first = RISK_WITH_EDGE[0]
  const prev = RISK_WITH_EDGE.find((r) => r.pct === pct - 1)
  if (!row || !first) return null
  return {
    dd: pct1(row.dd / 100),
    dd1: pct1(first.dd / 100),
    stop: String(row.stop),
    gainVsPrev: prev ? signedPct((row.bank / prev.bank - 1) * 100) : '',
  }
}

function DetailView({ id, onGoGiocate }: { id: number; onGoGiocate?: () => void }) {
  const [d, setD] = useState<ProgDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [readAt, setReadAt] = useState<Date | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const load = useCallback(
    () =>
      getProgression(id).then(
        (x) => {
          setD(x)
          setReadAt(new Date())
          setError(null)
        },
        // se la cassa è già a video un errore di rete non la cancella: si riprova al giro dopo
        (e: unknown) => setError(errText(e)),
      ),
    [id],
  )
  // 12/12/2026: cassa in tempo reale. Prima la cassa salvata (subito), poi il controllo delle partite se serve; si
  // ripete ogni minuto solo con la pagina in vista. È il server a decidere se chiamare il fornitore (ogni 2 minuti).
  useEffect(() => {
    const open = { page: true }
    const check = () => refreshLive().then((r) => r.checked, () => false)
    const loadThenCheck = async () => {
      await load()
      if (open.page && (await check()) && open.page) await load()
    }
    void loadThenCheck()
    const tick = window.setInterval(() => {
      if (document.visibilityState === 'visible') void check().then(() => (open.page ? load() : undefined))
    }, REFRESH_MS)
    const onVisible = () => {
      if (document.visibilityState === 'visible') void loadThenCheck()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      open.page = false
      window.clearInterval(tick)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [load])
  // doppia appena salvata: cassa, riquadro e registro si rileggono
  const comboSaved = useComboSaved()
  useEffect(() => {
    if (comboSaved) void load()
  }, [comboSaved, load])
  const refreshNow = async () => {
    setRefreshing(true)
    setNote(null)
    try {
      const r = await refreshLive(true)
      setNote(r.reason ? cap(r.reason) : null)
    } catch (e) {
      setNote(errText(e))
    }
    await load()
    setRefreshing(false)
  }
  const [choice, setChoice] = useState<number | null>(null)

  if (error && !d) return <ErrorBox text={error} />
  if (!d) return <Loading />
  const p = d.progression
  const name = p.user_name ?? 'analista'
  const profit = n(p.month_profit)
  const shown = choice ?? (p.pct_next !== null ? Number(p.pct_next) : Number(p.pct))
  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHead
        kicker={T.kicker(monthName(p.month))}
        title={T.title(name)}
        sub={T.method}
        right={
          <>
            {/* 02/01/2027: le due azioni in alto, per l'analista; l'amministratore crea le doppie per lui */}
            {p.status === 'attiva' && d.is_owner ? (
              onGoGiocate ? (
                <button type="button" className={btnOutline} onClick={onGoGiocate}>
                  {T.put}
                </button>
              ) : (
                <Link to="/diario-analisi?scheda=giocate" className={btnOutline}>
                  {T.put}
                </Link>
              )
            ) : null}
            {p.status === 'attiva' && (d.is_owner || d.can_admin) ? (
              <button type="button" className={btnPrimary} onClick={() => comboDraft.openSheet(p.id)}>
                {T.comboCreate}
              </button>
            ) : null}
            <StatusBadge status={p.status} />
            <Link to={`/progressioni/${p.id}/mesi`} className={btnGhost}>
              {d.last_month ? T.lastReport(monthName(d.last_month.month, false)) : 'Report del mese'}
            </Link>
          </>
        }
      />

      {p.status === 'stop' ? (
        <p className="rounded-2xl bg-loss-bg px-4 py-3 text-[14px] text-loss">
          Stop del mese: la cassa è scesa a {eur(p.bank_now)}, sotto {eur(p.stop_level)}. Niente nuove giocate in progressione fino al 1° {nextMonthName(p.month)}.
        </p>
      ) : p.status === 'pausa' ? (
        <p className="rounded-2xl bg-warn-bg px-4 py-3 text-[14px] text-warn">Progressione in pausa per decisione dell’amministratore: niente nuove giocate.</p>
      ) : p.stop_worst_blocked ? (
        <p role="status" className="rounded-2xl bg-warn-bg px-4 py-3 text-[14px] text-warn">
          {T.worstStop(eur(p.bank_available), eur(p.stop_level))}
        </p>
      ) : null}

      {/* 30/12/2026: consiglio sul calo (punto 11), scelta di fine mese e avvisi delle ricariche (punto 10) */}
      {p.calo_advice ? <WarnList items={[{ key: 'calo', tone: 'yellow', text: p.calo_advice }]} /> : null}
      {p.capital ? <MonthEndBox pid={p.id} name={name} card={p.capital} isAdmin={d.can_admin} onChanged={() => void load()} /> : null}

      {p.bank_available !== undefined ? (
        <section aria-label="Cassa in tempo reale" className="space-y-2">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat className="col-span-2 sm:col-span-1" label={T.available} value={eur(p.bank_available)} sub={T.availableSub(eur(p.bank_now), eur(p.exposure))} tone="text-brand" />
            <Stat label={T.inPlay} value={eur(p.exposure)} sub={T.inPlaySub(p.plays_open)} />
            <Stat label={T.ifAllWon} value={eur(p.bank_if_all_won)} sub={T.ifAllWonSub} />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 px-1">
            <p className="min-w-0 text-[13px] text-muted" aria-live="polite">
              {readAt ? T.readAt(hourOf(readAt)) : ''}
              {d.refresh?.last_check ? ` · ${T.lastCheck(hourOf(new Date(d.refresh.last_check)))}` : ''}
              {d.refresh?.in_play ? `. ${T.refreshRule(Math.round(d.refresh.every_seconds / 60))}` : ''}
              {note ? <span className="block text-ink">{note}.</span> : null}
              {error ? <span className="block text-loss">{error}</span> : null}
            </p>
            <button type="button" className={btnGhost} disabled={refreshing} onClick={() => void refreshNow()}>
              {refreshing ? T.refreshing : T.refreshNow}
            </button>
          </div>
        </section>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={T.bankNow} value={eur(p.bank_now)} sub={T.bankNowSub(eur(p.month_start_bank))} />
        {p.next_stake_formula ? (
          <Stat
            label={T.nextStakeAt(String(p.pct).replace('.', ','))}
            value={eur(p.next_stake)}
            sub={T.nextStakeRef(eur(p.reference_bank), eur(p.calo_peak), pctText(p.calo_pct))}
            tone="text-brand"
          >
            <p className="mt-1 text-[13px] text-ink">{p.next_stake_formula}</p>
            {p.next_stake_examples?.length ? (
              <p className="text-[13px] text-muted">{T.nextStakeExamples(p.next_stake_examples.map((x) => ({ quota: x.quota, stake: eur(x.stake) })))}</p>
            ) : null}
          </Stat>
        ) : (
          <Stat label={T.nextStake(String(p.pct).replace('.', ','))} value={eur(p.next_stake)} sub={T.nextStakeSub(eur(p.bank_morning))} tone="text-brand" />
        )}
        <Stat label={T.monthProfit} value={eur(p.month_profit, true)} tone={profit > 0 ? 'text-brand' : profit < 0 ? 'text-loss' : 'text-ink'} sub={T.monthProfitSub(p.plays_closed, p.plays_open)}>
          {p.month_profit_pct !== null ? (
            <p className={`text-[13px] font-semibold ${profit > 0 ? 'text-brand' : profit < 0 ? 'text-loss' : 'text-muted'}`}>
              {profit > 0 ? 'In utile' : profit < 0 ? 'In perdita' : 'Pari'} · {signedPct(n(p.month_profit_pct))}
            </p>
          ) : null}
        </Stat>
        <Stat label={T.stopDistance} value={eur(p.stop_distance)} sub={T.stopDistanceSub(eur(p.stop_level))}>
          <div className="mt-2">
            <Bar value={p.stop_bar} tone={p.stop_bar < 0.25 ? 'bg-loss' : p.stop_bar < 0.5 ? 'bg-warn' : 'bg-brand'} label={T.stopDistance} />
          </div>
        </Stat>
      </div>

      {/* 20/12/2026 (cassa unica, Modifica 4): sotto la progressione i due riquadri Segni X e Segni X PT, sempre visibili */}
      {/* 30/12/2026 (punto 9) e 02/01/2027: insieme a loro il riquadro fisso «Doppie» */}
      <SegniSection
        userId={p.user_id}
        doppie={
          p.doppie
            ? [
                {
                  userId: p.user_id,
                  name: p.user_name,
                  box: <DoppieBox d={p.doppie} onCreate={p.status === 'attiva' && (d.is_owner || d.can_admin) ? () => comboDraft.openSheet(p.id) : undefined} />,
                },
              ]
            : []
        }
      />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
        <PctMenu d={d} choice={shown} onChoice={setChoice} onChanged={() => { setChoice(null); void load() }} />
        <RiskCard inUse={Number(p.pct)} />
      </div>

      <BankChart d={d} />

      {p.quota_145?.length ? <Quota145Card rows={p.quota_145} /> : null}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 pb-2 pt-4 sm:px-5">
          <h2 className="text-[16px] font-semibold text-ink">Giocate in progressione</h2>
          {d.is_owner && p.status === 'attiva' ? (
            onGoGiocate ? (
              <button type="button" className={btnPrimary} onClick={onGoGiocate}>
                {T.addFromGiocate}
              </button>
            ) : (
              <Link to="/diario-analisi?scheda=giocate" className={btnPrimary}>
                {T.addFromGiocate}
              </Link>
            )
          ) : null}
        </div>
        <RowsTable rows={d.rows} canAdmin={d.can_admin} pid={p.id} onChanged={() => void load()} />
        <p className="border-t border-line px-4 py-3 text-[13px] text-muted sm:px-5">{T.tableNote}</p>
      </Card>

      <RulesCard rules={d.rules} />
    </div>
  )
}

/** Capitolo 2 del 16/12/2026: le giocate del mese sotto 1,45 e da 1,45 in su (numero, vinte, unità, euro). */
function Quota145Card({ rows }: { rows: Quota145Row[] }) {
  return (
    <Card className="p-4">
      <p className="text-[14px] font-semibold text-ink">Giocate del mese per quota</p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {rows.map((r) => (
          <div key={r.band} className="rounded-2xl bg-surface-2 p-3">
            <p className={`text-[13px] font-semibold ${r.band === 'sotto' ? 'text-loss' : 'text-muted'}`}>{r.label}</p>
            <p className="mt-1 text-[14px] text-ink">
              {r.entries} giocate · {r.won} vinte su {r.settled} chiuse
            </p>
            <p className="text-[14px] tabular-nums text-ink">
              {Number(r.profit_units) > 0 ? '+' : ''}
              {String(r.profit_units).replace('.', ',')} unità · {eur(r.profit, true)}
            </p>
          </div>
        ))}
      </div>
    </Card>
  )
}

function PctMenu({
  d,
  choice,
  onChoice,
  onChanged,
}: {
  d: ProgDetail
  choice: number
  onChoice: (pct: number) => void
  onChanged: () => void
}) {
  const p = d.progression
  const current = Number(p.pct)
  const requested = p.pct_next !== null ? Number(p.pct_next) : null
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const canAsk = d.is_owner || d.can_admin
  const changed = choice !== (requested ?? current)
  const locked = d.menu.filter((o) => !o.enabled)

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setMsg(null)
    try {
      await fn()
      onChanged()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(false)
    }
  }

  const risk = T.risk(choice, p.user_name ?? 'analista', clvLong(d.clv), riskNumbers(choice))
  const riskTone = choice <= 1 ? 'bg-win-bg text-win' : choice === 2 ? 'bg-surface-2 text-ink' : 'bg-warn-bg text-warn'
  return (
    <Card className="p-4 sm:p-5">
      <h2 className="text-[16px] font-semibold text-ink">Percentuale di cassa per giocata</h2>
      <label htmlFor={`pct-${p.id}`} className="mt-1 block text-[13px] text-muted">
        {T.menuLabel}
      </label>
      <select
        id={`pct-${p.id}`}
        value={choice}
        disabled={!canAsk || busy}
        onChange={(e) => onChoice(Number(e.target.value))}
        className="mt-2 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] font-semibold text-ink focus:outline-none focus:ring-2 focus:ring-brand disabled:opacity-70 sm:text-[14px]"
      >
        {d.menu.map((o) => (
          <option key={o.pct} value={o.pct} disabled={!o.enabled}>
            {/* 06/12/2026 (punto 5): 1% e 2% selezionabili; 3-5% grigi con il motivo */}
            {o.enabled ? o.label.replace(' — ', ' · ') : `${o.label.replace(' — ', ' · ')} — bloccato finché il CLV non è positivo su almeno ${d.rules.clv_min_plays} giocate`}
          </option>
        ))}
      </select>
      {locked.length ? (
        <p className="mt-2 text-[13px] text-muted">
          {locked.map((o) => `${o.pct}%`).join(', ')}: {locked[0].reason}.
        </p>
      ) : null}
      {risk ? <p className={`mt-3 rounded-2xl px-3 py-2.5 text-[14px] ${riskTone}`}>{risk}</p> : null}
      {choice > 1 && choice < 5 ? <p className="mt-1 text-[13px] text-muted">{T.riskSource}</p> : null}
      {choice !== current ? (
        <p className="mt-3 rounded-2xl bg-warn-bg px-3 py-2.5 text-[14px] text-warn">
          {T.preview(String(current), String(choice), d.can_admin)}
        </p>
      ) : null}
      {requested !== null ? (
        <p className="mt-3 text-[13px] text-ink">
          Richiesto il {requested}% · <b className="text-warn">da approvare</b>
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2">
        {d.can_admin && choice !== current && choice !== requested ? (
          <button type="button" className={btnPrimary} disabled={busy} onClick={() => void run(() => setPct(p.id, choice))}>
            Passa al {choice}% dalla prossima giocata
          </button>
        ) : !d.can_admin && canAsk && changed && choice !== current ? (
          <button type="button" className={btnPrimary} disabled={busy} onClick={() => void run(() => requestPct(p.id, choice))}>
            Chiedi il {choice}%
          </button>
        ) : null}
        {d.can_admin && requested !== null && !p.pct_next_approved ? (
          <button type="button" className={btnOutline} disabled={busy} onClick={() => void run(() => approvePct(p.id))}>
            Approva il {requested}% (amministratore)
          </button>
        ) : null}
      </div>
      {msg ? <p className="mt-2 text-[14px] text-loss">{msg}</p> : null}
    </Card>
  )
}

/** Tabella dei rischi (correzioni del 06/12/2026, punto 6): cifre della simulazione del CF, niente «esempio»;
 *  la riga della percentuale in uso in grassetto. Sostituisce «Cosa può succedere in 4 mesi» (risposta 4 del CF). */
function RiskCard({ inUse }: { inUse: number }) {
  const blocks: [string, RiskRow[], boolean][] = [
    [T.riskEdge, RISK_WITH_EDGE, false],
    [T.riskNoEdge, RISK_NO_EDGE, true],
  ]
  return (
    <Card className="p-4 sm:p-5">
      <h2 className="text-[16px] font-semibold text-ink">{T.riskTitle}</h2>
      {blocks.map(([title, rows, noEdge]) => (
        <div key={title} className="mt-3">
          <h3 className={`text-[14px] font-semibold ${noEdge ? 'text-loss' : 'text-ink'}`}>{title}</h3>
          <div className="mt-1 hidden overflow-x-auto sm:block">
            <table className="w-full text-left text-[14px] [&_td]:whitespace-nowrap [&_th]:whitespace-nowrap tabular-nums">
              <thead>
                <tr className="border-b border-line text-[13px] text-muted">
                  {T.riskCols.map((c) => (
                    <th key={c} scope="col" className="px-2 py-2 font-medium first:pl-0">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.pct} className={`border-b border-line last:border-0 ${r.pct === inUse ? 'bg-brand-tint font-semibold' : ''}`}>
                    <td className="px-2 py-2 first:pl-2">{r.pct}%</td>
                    <td className="px-2 py-2">{euro0(r.bank)}</td>
                    <td className="px-2 py-2">{pct1(r.dd / 100)}</td>
                    <td className="px-2 py-2">{pct1(r.dd95 / 100)}</td>
                    <td className="px-2 py-2">{pct1(r.stop / 100)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="mt-1 divide-y divide-line sm:hidden">
            {rows.map((r) => (
              <li key={r.pct} className={`py-2 text-[13px] ${r.pct === inUse ? 'rounded-xl bg-brand-tint px-2 font-semibold' : ''}`}>
                <p className="text-[14px] text-ink">
                  {r.pct}% · cassa tipica {euro0(r.bank)}
                </p>
                <p className="text-muted">
                  Calo tipico {pct1(r.dd / 100)} · 1 volta su 20 {pct1(r.dd95 / 100)} · stop {pct1(r.stop / 100)}
                </p>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="mt-2 text-[13px] text-muted">{T.riskFoot(inUse)}</p>
      <p className="mt-1 text-[13px] text-ink">{T.riskQuotaNote}</p>
    </Card>
  )
}

/** Andamento della cassa a fine giornata, con la linea tratteggiata dello stop. */
function BankChart({ d }: { d: ProgDetail }) {
  const p = d.progression
  const start = n(p.month_start_bank)
  const stop = n(p.stop_level)
  const pts = useMemo(() => [{ day: p.month, bank: start }, ...d.chart.map((c) => ({ day: c.day, bank: n(c.bank) }))], [d.chart, p.month, start])
  const W = 600
  const H = 200
  const padL = 8
  const padR = 8
  const padT = 14
  const padB = 8
  const vals = [...pts.map((x) => x.bank), stop, start]
  let lo = Math.min(...vals)
  let hi = Math.max(...vals)
  const span = hi - lo || 1
  lo -= span * 0.08
  hi += span * 0.08
  const daysInMonth = new Date(Number(p.month.slice(0, 4)), Number(p.month.slice(5, 7)), 0).getDate()
  const x = (iso: string) => padL + ((Number(iso.slice(8, 10)) - 1) / Math.max(1, daysInMonth - 1)) * (W - padL - padR)
  const y = (v: number) => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB)
  const path = pts.map((pt, i) => `${i ? 'L' : 'M'}${x(pt.day).toFixed(1)},${y(pt.bank).toFixed(1)}`).join(' ')
  const last = pts[pts.length - 1]
  const desc = `Cassa da ${eur(start)} a ${eur(last.bank)}; stop a ${eur(stop)}.`
  return (
    <Card className="p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[16px] font-semibold text-ink">{T.chartTitle(monthName(p.month, false))}</h2>
        <p className="text-[13px] text-muted">{T.chartLegend}</p>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 h-auto w-full" role="img" aria-label={desc}>
        <line x1={padL} x2={W - padR} y1={y(stop)} y2={y(stop)} stroke="var(--color-red-600)" strokeWidth={1.5} strokeDasharray="6 5" />
        <path d={path} fill="none" stroke="var(--c-brand)" strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />
        {pts.map((pt) => (
          <circle key={pt.day + pt.bank} cx={x(pt.day)} cy={y(pt.bank)} r={3} fill="var(--c-brand)" />
        ))}
      </svg>
      {/* giorni fuori dal disegno: dentro l'SVG il testo si rimpicciolisce con lo schermo (9 px a 375) */}
      <div className="mt-1 flex justify-between text-[13px] text-muted" aria-hidden="true">
        <span>1</span>
        <span>{daysInMonth}</span>
      </div>
      <p className="mt-2 text-[13px] text-muted">{desc}</p>
    </Card>
  )
}

// 07/12/2026: dalla più recente alla più vecchia, così in alto ci sono le ultime e quelle in corso
function newestFirst(rows: ProgRow[]): ProgRow[] {
  const key = (r: ProgRow) => r.kickoff ?? `${r.day}T23:59:59`
  return [...rows].sort((a, b) => (key(a) < key(b) ? 1 : key(a) > key(b) ? -1 : b.row_id - a.row_id))
}

/** «1,054» dal coefficiente esatto (3 decimali, senza zeri in coda), come nel Registro. */
const coefText = (v: string | null | undefined) => (v ? String(Number(Number(v).toFixed(3))).replace('.', ',') : '')
const calcShort = (r: ProgRow) => (r.stake_coef_quota && r.stake_coef_calo ? `coeff. ${coefText(r.stake_coef_quota)} · calo ${Number(r.stake_coef_calo) === 1 ? '1' : comma(r.stake_coef_calo)}` : null)

function RowsTable({ rows: raw, canAdmin = false, pid, onChanged }: { rows: ProgRow[]; canAdmin?: boolean; pid?: number; onChanged?: () => void }) {
  const rows = newestFirst(raw)
  const [edit, setEdit] = useState<ProgRow | null>(null)
  if (!rows.length) return <p className="px-4 py-6 text-center text-[14px] text-muted sm:px-5">Ancora nessuna giocata in progressione questo mese.</p>
  const canEdit = (r: ProgRow) => canAdmin && pid !== undefined && r.state === 'in_corso'
  const editBtn = (r: ProgRow) =>
    canEdit(r) ? (
      <button type="button" className="mt-0.5 block text-[13px] font-medium text-brand underline-offset-2 hover:underline" onClick={() => setEdit(r)}>
        {T.changeStake}
      </button>
    ) : null
  return (
    <>
      {edit && pid !== undefined ? (
        <StakeSheet
          pid={pid}
          row={edit}
          onClose={() => setEdit(null)}
          onSaved={() => {
            setEdit(null)
            onChanged?.()
          }}
        />
      ) : null}
      <div className="hidden overflow-x-auto xl:block">
        <table className="w-full text-left text-[14px] [&_td]:whitespace-nowrap [&_th]:whitespace-nowrap">
          <thead>
            <tr className="border-y border-line text-[13px] text-muted">
              {T.tableCols.map((c) => (
                <th key={c} scope="col" className="px-3 py-2 font-medium first:pl-5 last:pr-5">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.row_id} className="border-b border-line last:border-0">
                <td className="px-3 py-2 pl-5 tabular-nums">{dayShort(r.day)}</td>
                <td className="min-w-[200px] !whitespace-normal px-3 py-2">
                  {r.legs?.length ? <LegList legs={r.legs} /> : rowTitle(r)}
                  {r.added_at ? <span className="block text-[12px] text-muted">{boughtAt(r.added_at)}</span> : null}
                  {r.is_exception ? <ExceptionTag reason={r.exception_reason} /> : null}
                  <ComboExtras r={r} />
                </td>
                <td className="px-3 py-2">
                  {r.legs?.length ? <ComboTag /> : comma(r.market_label)}
                  {r.live_badge ? (
                    <span className="mt-1 block">
                      <LiveBadgeText text={r.live_badge} />
                    </span>
                  ) : null}
                  <LiveAnnulledText text={r.live_annulled} />
                  <LiveAnnulledText text={r.late_note} />
                  <LiveAnnulledText text={r.out_of_rule} />
                </td>
                <td className="px-3 py-2 tabular-nums">
                  {quotaText(r.quota)}
                  {r.low_quota ? (
                    <span className="mt-0.5 block">
                      <LowQuotaTag />
                    </span>
                  ) : null}
                  {r.paying_quota ? <span className="block text-[12px] text-warn">{T.comboPaying(quotaText(r.paying_quota))}</span> : null}
                </td>
                <td className="px-3 py-2 tabular-nums">{eur(r.bank_morning)}</td>
                <td className="px-3 py-2 tabular-nums">
                  <span className="font-semibold">{eur(r.stake)}</span>
                  {calcShort(r) ? <span className="block text-[12px] text-muted" title={r.stake_formula ?? undefined}>{calcShort(r)}</span> : null}
                  {r.stake_note ? <span className="block text-[12px] text-warn" title={T.stakeNote(r.stake_note)}>cambiato dall’amministratore</span> : null}
                  {editBtn(r)}
                </td>
                <td className="px-3 py-2">
                  <OutcomeBadge state={r.state} />
                  {r.live_note ? <span className="mt-1 block text-[12px] text-muted">{r.live_note}</span> : null}
                </td>
                <td className={`px-3 py-2 tabular-nums ${n(r.profit) > 0 ? 'text-brand' : n(r.profit) < 0 ? 'text-loss' : ''}`}>{r.profit === null ? '—' : eur(r.profit, true)}</td>
                <td className="px-3 py-2 pr-5 tabular-nums">{eur(r.bank_after)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-line border-t border-line xl:hidden">
        {rows.map((r) => (
          <li key={r.row_id} className="px-4 py-3 sm:px-5">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                {r.legs?.length ? (
                  <>
                    <p className="text-[13px] text-muted">
                      <ComboTag /> {dayShort(r.day)} · quota {quotaText(r.quota)}
                      {r.paying_quota ? <span className="text-warn"> ({T.comboPaying(quotaText(r.paying_quota))})</span> : null}
                      {r.low_quota ? <> <LowQuotaTag /></> : null}
                    </p>
                    <div className="mt-1 text-[14px] text-ink">
                      <LegList legs={r.legs} />
                    </div>
                  </>
                ) : (
                  <>
                    <p className="text-[14px] font-semibold text-ink">{rowTitle(r)}</p>
                    <p className="text-[13px] text-muted">
                      {dayShort(r.day)} · {comma(r.market_label)} a {quotaText(r.quota)}
                      {r.low_quota ? <> <LowQuotaTag /></> : null}
                    </p>
                  </>
                )}
                {r.added_at ? <p className="text-[12px] text-muted">{boughtAt(r.added_at)}</p> : null}
                {r.live_badge ? <LiveBadgeText text={r.live_badge} /> : null}
                <LiveAnnulledText text={r.live_annulled} />
                <LiveAnnulledText text={r.late_note} />
                <LiveAnnulledText text={r.out_of_rule} />
                {r.is_exception ? <ExceptionTag reason={r.exception_reason} /> : null}
                <ComboExtras r={r} />
                {r.live_note ? <p className="text-[12px] text-muted">{r.live_note}</p> : null}
              </div>
              <OutcomeBadge state={r.state} />
            </div>
            <dl className="mt-2 grid grid-cols-3 gap-2 text-[13px]">
              <div>
                <dt className="text-muted">Puntata</dt>
                <dd className="font-semibold tabular-nums text-ink">{eur(r.stake)}</dd>
              </div>
              <div>
                <dt className="text-muted">Utile</dt>
                <dd className={`font-semibold tabular-nums ${n(r.profit) > 0 ? 'text-brand' : n(r.profit) < 0 ? 'text-loss' : 'text-ink'}`}>{r.profit === null ? '—' : eur(r.profit, true)}</dd>
              </div>
              <div>
                <dt className="text-muted">Cassa dopo</dt>
                <dd className="font-semibold tabular-nums text-ink">{eur(r.bank_after)}</dd>
              </div>
            </dl>
            <p className="mt-1 text-[13px] text-muted">
              {T.savedBank} {eur(r.bank_morning)}
              {r.stake_formula ? ` · ${r.stake_formula}` : ''}
            </p>
            {r.stake_note ? <p className="text-[13px] text-warn">{T.stakeNote(r.stake_note)}</p> : null}
            {editBtn(r)}
          </li>
        ))}
      </ul>
    </>
  )
}

const LEG_MARK: Record<string, { mark: string; tone: string; text: string }> = {
  vinta: { mark: '✓', tone: 'bg-win-bg text-win', text: 'vinta' },
  persa: { mark: '✕', tone: 'bg-loss-bg text-loss', text: 'persa' },
  nulla: { mark: '–', tone: 'bg-surface-2 text-muted', text: 'nulla, vale 1' },
  in_corso: { mark: '·', tone: 'bg-brand-tint text-brand', text: 'in corso' },
}

function ComboTag() {
  return <span className="inline-flex rounded-full bg-brand-tint px-2 py-0.5 text-[12px] font-bold text-brand">{T.combo}</span>
}

/** Doppia: CLV sulla chiusura delle due gare e «sulla carta» con il motivo (30/12/2026). */
function ComboExtras({ r }: { r: ProgRow }) {
  if (r.kind !== 'doppia') return null
  return (
    <span className="mt-0.5 flex flex-wrap items-center gap-2 text-[12px] text-muted">
      {r.paper ? <PaperTag text="Sulla carta" /> : null}
      {r.paper && r.paper_reason ? <span>{r.paper_reason}: non tocca la cassa</span> : null}
      {r.bookmaker ? <span>{r.bookmaker}</span> : null}
      {r.clv != null ? <span>CLV {clvPct(r.clv)}</span> : null}
    </span>
  )
}

/** Le due gare della doppia (12/12/2026), con l'esito di ognuna. */
function LegList({ legs }: { legs: ProgLeg[] }) {
  return (
    <ul className="space-y-1">
      {legs.map((l) => {
        const m = LEG_MARK[l.state] ?? LEG_MARK.in_corso
        return (
          <li key={l.entry_id} className="flex items-start gap-2">
            <span aria-hidden className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[12px] font-bold ${m.tone}`}>
              {m.mark}
            </span>
            <span className="min-w-0">
              <span className="font-medium">
                {l.home_team} – {l.away_team}
                {l.result_ft ? ` ${l.result_ft}` : ''}
              </span>
              <span className="sr-only"> ({m.text})</span>
              <span className="block text-[13px] text-muted">
                {comma(l.market_label)} a {quotaText(l.quota)}
              </span>
            </span>
          </li>
        )
      })}
    </ul>
  )
}

/** Lo stake è calcolato e bloccato (07/12/2026, punto 3): lo cambia solo l'amministratore, con il motivo nel Registro. */
function StakeSheet({ pid, row, onClose, onSaved }: { pid: number; row: ProgRow; onClose: () => void; onSaved: () => void }) {
  const [stake, setStake] = useState(String(Number(row.stake).toFixed(2)).replace('.', ','))
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const ok = Number(stake.replace(',', '.')) > 0 && reason.trim().length >= 5
  const save = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const value = stake.replace(',', '.')
      if (row.kind === 'doppia') await setComboStake(pid, row.row_id, value, reason.trim())
      else await setProgStake(pid, row.entry_id, value, reason.trim())
      onSaved()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Sheet
      title={`${T.changeStake}: ${rowTitle(row)}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={btnGhost} onClick={onClose}>
            {T.cancel}
          </button>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!ok || busy} onClick={() => void save()}>
            Salva lo stake
          </button>
        </>
      }
    >
      <p className="mt-1 text-[14px] text-muted">
        {comma(row.market_label)} a {quotaText(row.quota)} · calcolato {eur(row.stake)}
        {row.stake_formula ? ` (${row.stake_formula})` : ''}
      </p>
      <label className="mt-3 block">
        <span className="text-[13px] font-medium text-muted">Nuovo stake (€)</span>
        <input
          inputMode="decimal"
          value={stake}
          onChange={(e) => setStake(e.target.value)}
          className="mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] tabular-nums text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
        />
      </label>
      <label className="mt-3 block">
        <span className="text-[13px] font-medium text-muted">Motivo (obbligatorio, va nel Registro)</span>
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={2}
          className="mt-1 w-full rounded-xl border border-line bg-surface px-3 py-2 text-[16px] text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
        />
      </label>
      {msg ? <p className="mt-2 text-[14px] text-loss">{msg}</p> : null}
    </Sheet>
  )
}

/** Etichetta «eccezione» con il motivo in un tooltip (07/12/2026): il testo lungo allargava le colonne.
 * Posizione fissa: la tabella scorre in orizzontale e taglierebbe un tooltip assoluto. Tocco = apre/chiude. */
function ExceptionTag({ reason }: { reason: string | null }) {
  const ref = useRef<HTMLButtonElement>(null)
  const [pos, setPos] = useState<{ left: number; top: number; width: number } | null>(null)
  const show = () => {
    const el = ref.current
    if (!el || !reason) return
    const r = el.getBoundingClientRect()
    const width = Math.min(288, window.innerWidth - 16)
    setPos({ left: Math.max(8, Math.min(r.left, window.innerWidth - width - 8)), top: r.bottom + 6, width })
  }
  const hide = () => setPos(null)
  useEffect(() => {
    if (!pos) return
    window.addEventListener('scroll', hide, true)
    return () => window.removeEventListener('scroll', hide, true)
  }, [pos])
  return (
    <span className="mt-1 block">
      <button
        ref={ref}
        type="button"
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onClick={() => (pos ? hide() : show())}
        aria-label={reason ? `Eccezione: ${reason}` : 'Eccezione'}
        className="inline-flex items-center gap-1 rounded-full bg-warn-bg px-2 py-0.5 text-[13px] font-medium text-warn focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-warn"
      >
        eccezione
        {reason ? (
          <span aria-hidden className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-current text-[10px] font-semibold">
            i
          </span>
        ) : null}
      </button>
      {pos && reason ? (
        <span
          role="tooltip"
          style={{ left: pos.left, top: pos.top, width: pos.width }}
          className="fixed z-50 whitespace-normal rounded-xl border border-line bg-surface px-3 py-2 text-[13px] leading-snug text-ink shadow-lg"
        >
          {reason}
        </span>
      ) : null}
    </span>
  )
}

function RulesCard({ rules }: { rules: ProgRules }) {
  return (
    <Card className="p-4 sm:p-5">
      <h2 className="text-[16px] font-semibold text-ink">{T.rulesTitle}</h2>
      <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-[14px] text-ink">
        {T.rules.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ol>
      {rules.exposure_cap_pct !== '10' || rules.stop_pct !== '20' || rules.admin_pct !== '30' || (rules.day_cap_pct ?? '12') !== '12' ? (
        <p className="mt-2 text-[13px] text-muted">
          Valori in uso: esposizione {rules.exposure_cap_pct}% · tetto del giorno {rules.day_cap_pct ?? '12'}% · stop −{rules.stop_pct}% · {rules.admin_pct}/{rules.reinvest_pct}/{rules.analyst_pct}.
        </p>
      ) : null}
    </Card>
  )
}

/* --------------------------------------------------------------------------------------------------- */
/* P3 — chiusura del mese, esempi e storico                                                              */
/* --------------------------------------------------------------------------------------------------- */

const r2 = (x: number) => Math.round((x + Number.EPSILON) * 100) / 100

/** Stesso conto del server (capital.bring_back) con «Riporta a 1.000 €», per i due mesi d'esempio del report. */
function exampleClose(start: number, end: number, toRecover: number, rules: ProgRules): ProgMonth {
  const over = Math.max(0, r2(end - 1000))
  const dist = r2(over - Math.min(over, toRecover))
  const admin = r2((dist * n(rules.admin_pct)) / 100)
  const analyst = r2((dist * n(rules.analyst_pct)) / 100)
  const f = (x: number) => x.toFixed(2)
  return {
    id: null,
    month: '',
    pct: '1',
    plays: 0,
    won: 0,
    start_bank: f(start),
    end_bank: f(end),
    hwm_before: f(1000),
    distributable: f(dist),
    admin_share: f(admin),
    reinvest: f(r2(dist - admin - analyst)),
    analyst_share: f(analyst),
    next_bank: f(1000),
    hwm_after: f(1000),
    to_recover: f(toRecover),
    max_drawdown_pct: null,
    status: 'aperto',
    status_label: 'Esempio',
    approved_by: null,
    approved_at: null,
  }
}

type Tab = { key: string; label: string; month: ProgMonth; kind: 'real' | 'open' | 'example' }

function MonthsView({ id }: { id: number }) {
  const [data, setData] = useState<Awaited<ReturnType<typeof getMonths>> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const load = useCallback(() => {
    getMonths(id).then(
      (x) => {
        setData(x)
        setError(null)
      },
      (e: unknown) => setError(errText(e)),
    )
  }, [id])
  useEffect(() => load(), [load])

  const tabs = useMemo<Tab[]>(() => {
    if (!data) return []
    const closed = data.months.filter((m) => m.status !== 'aperto')
    const open = data.months.find((m) => m.status === 'aperto')
    const out: Tab[] = closed.map((m) => ({ key: m.month, label: T.real(cap(monthName(m.month, false))), month: m, kind: 'real' }))
    if (open && !closed.length) out.push({ key: open.month, label: T.open(cap(monthName(open.month, false))), month: open, kind: 'open' })
    // esempi con cifre inventate, etichetta «esempio»: ricarica di 50, poi 100 sopra (50 di recupero, 50 da dividere)
    out.push({ key: 'loss', label: T.exampleLoss, month: exampleClose(1000, 950, 0, data.rules), kind: 'example' })
    out.push({ key: 'after', label: T.exampleAfterLoss, month: exampleClose(1000, 1100, 50, data.rules), kind: 'example' })
    return out
  }, [data])

  if (error) return <ErrorBox text={error} />
  if (!data) return <Loading />
  const p = data.progression
  const name = p.user_name ?? 'analista'
  const tab = tabs.find((t) => t.key === sel) ?? tabs.find((t) => t.kind !== 'example') ?? tabs[0]
  const pending = data.months.find((m) => m.status === 'da_approvare' && m.id !== null)
  const lastClosed = [...data.months].reverse().find((m) => m.status !== 'aperto')

  const approve = async () => {
    if (!pending?.id) return
    setBusy(true)
    setMsg(null)
    try {
      await approveMonth(pending.id)
      load()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4 sm:space-y-5">
      <div className="print:hidden">
        <Link to={`/progressioni/${p.id}`} className="inline-flex min-h-11 items-center text-[14px] font-semibold text-brand hover:underline">
          ← {T.title(name)}
        </Link>
      </div>
      <PageHead kicker={T.reportKicker(name)} title={T.reportTitle} sub={T.reportSub(data.rules.admin_pct, data.rules.reinvest_pct, data.rules.analyst_pct)} />
      <div className="flex flex-wrap gap-2 print:hidden" role="tablist" aria-label="Mese">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={t.key === tab?.key}
            onClick={() => setSel(t.key)}
            className={`min-h-11 rounded-full border px-4 text-[14px] font-semibold ${t.key === tab?.key ? 'border-cta bg-cta text-cta-ink' : 'border-line bg-surface text-ink hover:bg-surface-2'}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab ? <MonthReport progressionId={p.id} tab={tab} rules={data.rules} /> : null}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 pb-2 pt-4 sm:px-5">
          <h2 className="text-[16px] font-semibold text-ink">{T.historyTitle}</h2>
          <div className="flex flex-wrap gap-2 print:hidden">
            <a href={monthsExportUrl(p.id)} className={btnGhost} download>
              {T.downloadExcel}
            </a>
            <button type="button" className={btnGhost} onClick={() => window.print()}>
              {T.downloadPdf}
            </button>
            {data.can_admin && pending ? (
              <button type="button" className={btnPrimary} disabled={busy} onClick={() => void approve()}>
                {T.approveClose}
              </button>
            ) : null}
          </div>
        </div>
        {msg ? <p className="px-4 pb-2 text-[14px] text-loss sm:px-5">{msg}</p> : null}
        <HistoryTable months={data.months} />
        {lastClosed ? (
          <p className="border-t border-line px-4 py-3 text-[13px] text-muted sm:px-5">
            {T.historyNote(cap(monthName(lastClosed.month, false)), lastClosed.plays, name, lastClosed.pct, Boolean(lastClosed.rebuilt))}
            {lastClosed.what_if ? ` ${T.whatIf(lastClosed.what_if.pct, eur(lastClosed.what_if.end_bank))}` : ''}
          </p>
        ) : null}
      </Card>
    </div>
  )
}

function MonthReport({ progressionId, tab, rules }: { progressionId: number; tab: Tab; rules: ProgRules }) {
  const m = tab.month
  const [rows, setRows] = useState<ProgRow[] | null>(null)
  const [showRows, setShowRows] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  useEffect(() => {
    setRows(null)
    setShowRows(false)
  }, [tab.key])
  const start = n(m.start_bank)
  const end = n(m.end_bank)
  const dist = n(m.distributable)
  const next = n(m.next_bank)
  const result = r2(end - start)

  // 30/12/2026 (punto 10): a fine mese non si divide niente da solo; si divide solo con «Riporta a 1.000 €»
  const taken = r2(end - next)
  let phrase: string
  if (dist > 0) phrase = r2(taken - dist) > 0 ? T.splitAfterRecover(eur(r2(taken - dist)), eur(dist)) : T.splitPhrase(eur(dist))
  else if (result < 0) phrase = T.lossPhrase(eur(-result))
  else phrase = T.noSplitPhrase(eur(result))
  const restartNote = tab.kind === 'open' ? T.restartOpen : next > end ? T.restartDeposit(eur(r2(next - end))) : taken > 0 ? T.restartBack : T.restartContinue

  const toggleRows = () => {
    setShowRows((v) => !v)
    if (!rows && m.month) getMonthRows(progressionId, m.month).then((r) => setRows(r.rows), (e: unknown) => setMsg(errText(e)))
  }

  const shares = [
    { key: 'a', label: T.adminShare, sub: T.adminSub, pct: rules.admin_pct, value: m.admin_share, tone: 'bg-ink' },
    { key: 'r', label: T.reinvest, sub: T.reinvestSub, pct: rules.reinvest_pct, value: m.reinvest, tone: 'bg-brand' },
    { key: 'n', label: T.analystShare, sub: T.analystSub, pct: rules.analyst_pct, value: m.analyst_share, tone: 'bg-warn' },
  ]
  return (
    <div className="space-y-4 sm:space-y-5">
      {tab.kind === 'example' ? (
        <p className="rounded-2xl bg-warn-bg px-4 py-2.5 text-[14px] text-warn">
          <b className="uppercase tracking-wide">Esempio</b> · {T.exampleNote}
        </p>
      ) : tab.kind === 'open' ? (
        <p className="rounded-2xl bg-brand-tint px-4 py-2.5 text-[14px] text-brand">Mese in corso: valori provvisori, la chiusura arriva il 1° del mese dopo.</p>
      ) : (
        <p className="text-[14px] text-muted">
          {cap(monthName(m.month))} · {m.pct}% · {m.plays} giocate, {m.won} vinte ·{' '}
          <b className={m.status === 'approvata' ? 'text-brand' : 'text-warn'}>
            {m.status === 'approvata' ? `approvata${m.approved_by ? ` da ${m.approved_by}` : ''}` : 'da approvare'}
          </b>
        </p>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={T.monthStart} value={eur(m.start_bank)} />
        <Stat label={T.monthEnd} value={eur(m.end_bank)} />
        <Stat label={T.monthResult} value={eur(result, true)} tone={result > 0 ? 'text-brand' : result < 0 ? 'text-loss' : 'text-ink'} />
        <section className={`rounded-3xl border-2 bg-surface p-4 shadow-card ${dist > 0 ? 'border-brand' : 'border-line'}`}>
          <p className="text-[13px] font-medium text-muted">{T.distributable}</p>
          <p className={`mt-1 text-[22px] font-semibold leading-tight tabular-nums ${dist > 0 ? 'text-brand' : 'text-ink'}`}>{eur(m.distributable, dist > 0)}</p>
        </section>
      </div>

      <Card className="p-4 sm:p-5">
        <h2 className="text-[16px] font-semibold text-ink">{T.split}</h2>
        <p className="mt-1 text-[14px] text-ink">{phrase}</p>
        {dist > 0 ? (
          <>
            <div className="mt-3 flex h-3 w-full overflow-hidden rounded-full bg-surface-2" aria-hidden>
              {shares.map((s) => (
                <div key={s.key} className={s.tone} style={{ width: `${n(s.pct)}%` }} />
              ))}
            </div>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
              {shares.map((s) => (
                <div key={s.key} className="rounded-2xl border border-line p-3">
                  <p className="flex items-center gap-2 text-[13px] font-medium text-muted">
                    <span className={`inline-block h-2.5 w-2.5 rounded-sm ${s.tone}`} aria-hidden />
                    {s.pct}% {s.label}
                  </p>
                  <p className="mt-1 text-[20px] font-semibold tabular-nums text-ink">{eur(s.value)}</p>
                  <p className="text-[13px] text-muted">{s.sub}</p>
                </div>
              ))}
            </div>
          </>
        ) : null}
        <div className="mt-3 flex flex-wrap items-end justify-between gap-2 rounded-2xl bg-surface-2 p-3">
          <div>
            <p className="text-[13px] font-medium text-muted">{T.restart} il mese dopo</p>
            <p className="text-[22px] font-semibold tabular-nums text-ink">{eur(m.next_bank)}</p>
          </div>
          <p className="max-w-md text-[13px] text-muted sm:text-right">{restartNote}</p>
        </div>
      </Card>

      <section className="rounded-3xl border border-warn bg-warn-bg p-4 sm:p-5">
        <h2 className="text-[16px] font-semibold text-warn">{T.whyTitle}</h2>
        {T.why.map((t) => (
          <p key={t} className="mt-1 text-[14px] text-ink">
            {t}
          </p>
        ))}
      </section>

      {tab.kind !== 'example' && m.plays > 0 ? (
        <div className="print:hidden">
          <button type="button" className={btnGhost} onClick={toggleRows} aria-expanded={showRows}>
            {showRows ? 'Nascondi le giocate del mese' : `Vedi le ${m.plays} giocate del mese`}
          </button>
          {msg ? <p className="mt-2 text-[14px] text-loss">{msg}</p> : null}
          {showRows ? <Card className="mt-3 overflow-hidden">{rows ? <RowsTable rows={rows} /> : <Loading />}</Card> : null}
        </div>
      ) : null}
    </div>
  )
}

function HistoryTable({ months }: { months: ProgMonth[] }) {
  if (!months.length) return null
  const cells = (m: ProgMonth) => {
    const open = m.status === 'aperto'
    return [
      cap(monthName(m.month)),
      `${m.pct}%`,
      String(m.plays),
      String(m.won),
      eur(m.start_bank),
      open ? 'in corso' : eur(m.end_bank),
      m.max_drawdown_pct === null ? '—' : pctText(m.max_drawdown_pct),
      open ? '—' : eur(m.admin_share),
      open ? '—' : eur(m.reinvest),
      open ? '—' : eur(m.analyst_share),
      open ? 'Aperto' : m.status_label,
    ]
  }
  const tone = (m: ProgMonth) => (m.status === 'aperto' ? 'bg-brand-tint text-brand' : m.status === 'approvata' ? 'bg-win-bg text-win' : 'bg-warn-bg text-warn')
  return (
    <>
      <div className="hidden overflow-x-auto xl:block">
        <table className="w-full text-left text-[14px] [&_td]:whitespace-nowrap [&_th]:whitespace-nowrap">
          <thead>
            <tr className="border-y border-line text-[13px] text-muted">
              {T.historyCols.map((c) => (
                <th key={c} scope="col" className="px-3 py-2 font-medium first:pl-5 last:pr-5">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {months.map((m) => {
              const c = cells(m)
              return (
                <tr key={m.month} className="border-b border-line tabular-nums last:border-0">
                  {c.slice(0, 10).map((v, i) => (
                    <td key={i} className="px-3 py-2 first:pl-5">
                      {v}
                    </td>
                  ))}
                  <td className="px-3 py-2 pr-5">
                    <span className={`inline-flex rounded-full px-2 py-0.5 text-[13px] font-semibold ${tone(m)}`}>{c[10]}</span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-line border-t border-line xl:hidden">
        {months.map((m) => {
          const c = cells(m)
          return (
            <li key={m.month} className="px-4 py-3 sm:px-5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[14px] font-semibold text-ink">
                  {c[0]} · {c[1]}
                </p>
                <span className={`inline-flex rounded-full px-2 py-0.5 text-[13px] font-semibold ${tone(m)}`}>{c[10]}</span>
              </div>
              <p className="text-[13px] text-muted">
                {c[2]} giocate, {c[3]} vinte · calo max {c[6]}
              </p>
              <p className="text-[13px] tabular-nums text-ink">
                {c[4]} → {c[5]}
              </p>
              {m.status !== 'aperto' ? (
                <p className="text-[13px] tabular-nums text-muted">
                  Amministratori {c[7]} · Reinvestito {c[8]} · Analista {c[9]}
                </p>
              ) : null}
            </li>
          )
        })}
      </ul>
    </>
  )
}

/* --------------------------------------------------------------------------------------------------- */
/* P4 — vista amministratori                                                                             */
/* --------------------------------------------------------------------------------------------------- */

type AdminSheet = { kind: 'open'; userId: number; name: string } | { kind: 'close'; prog: ProgSummary } | null

function when(iso: string): string {
  const d = new Date(iso)
  if (Date.now() - d.getTime() < 120_000) return 'adesso'
  return d.toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).replace(',', '')
}

/** «Tutte le casse», 20/12/2026: sotto ogni analista lo stato delle sue due progressioni Segni. */
function SegniMiniLines({ p }: { p: ProgSummary }) {
  if (!p.segni) return null
  return (
    <span className="mt-1 block space-y-0.5 whitespace-normal text-[13px] font-normal text-muted">
      {[p.segni.X, p.segni.XPT].map((m) => (
        <span key={m.kind} className="flex flex-wrap items-center gap-x-1.5">
          <SegniTag label={m.label} />
          <span>{segniMiniText(m)}</span>
        </span>
      ))}
    </span>
  )
}

function AdminPanel({ ov, onChanged }: { ov: AdminOverview; onChanged: () => void }) {
  const [busy, setBusy] = useState<number | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [sheet, setSheet] = useState<AdminSheet>(null)
  const [editRules, setEditRules] = useState(false)
  const c = ov.cards
  const today = new Date().toLocaleDateString('it-IT', { month: 'long', year: 'numeric', timeZone: 'Europe/Rome' })
  const sharesSub = c.shares_month ? `${cap(monthName(c.shares_month, false))}, ${(c.shares_status ?? '').toLowerCase()}` : 'Nessun mese chiuso'

  const act = async (id: number, fn: () => Promise<unknown>) => {
    setBusy(id)
    setMsg(null)
    try {
      await fn()
      onChanged()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(null)
    }
  }

  const pendingBtn = c.pending_closes.length ? (
    c.pending_closes.length === 1 ? (
      <Link to={`/progressioni/${c.pending_closes[0].progression_id}/mesi`} className={btnPrimary}>
        {T.pendingCloses(1)}
      </Link>
    ) : (
      <a href="#chiusure" className={btnPrimary}>
        {T.pendingCloses(c.pending_closes.length)}
      </a>
    )
  ) : null

  const r = ov.rules
  // 30/12/2026 (punto 10): analisti con il mese ancora da scegliere, il resto degli avvisi sta sulla loro pagina
  const toChoose = ov.progressions.filter((p) => p.status !== 'chiusa' && p.capital && (p.capital.choice || p.capital.year.warnings.length))
  return (
    <div className="space-y-4 sm:space-y-5">
      <PageHead kicker={T.adminKicker(today)} title={T.adminTitle} sub={T.adminPageSub} right={
        <>
          {ov.progressions.some((p) => p.status === 'attiva') ? (
            <button type="button" className={btnPrimary} onClick={() => comboDraft.openSheet()}>
              {T.comboCreate}
            </button>
          ) : null}
          {pendingBtn}
        </>
      } />

      {toChoose.map((p) => (
        <MonthEndBox key={p.id} pid={p.id} name={p.user_name ?? `#${p.user_id}`} card={p.capital!} isAdmin onChanged={onChanged} />
      ))}

      {c.pending_closes.length > 1 ? (
        <ul id="chiusure" className="flex flex-wrap gap-2">
          {c.pending_closes.map((pc) => {
            const who = ov.progressions.find((x) => x.id === pc.progression_id)?.user_name ?? `#${pc.progression_id}`
            return (
              <li key={pc.id}>
                <Link to={`/progressioni/${pc.progression_id}/mesi`} className={btnOutline}>
                  {who} · {monthName(pc.month)}
                </Link>
              </li>
            )
          })}
        </ul>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={T.totalBank} value={eur(c.total_bank)} sub={T.totalBankSub(c.active_count)} />
        <Stat label={T.adminQuota} value={eur(c.admin_share)} sub={sharesSub} />
        <Stat label={T.analystComp} value={eur(c.analyst_share)} sub={sharesSub} />
        <Stat label={T.openExposure} value={eur(c.exposure)} sub={T.openExposureSub(String(c.exposure_pct).replace('.', ','), String(ov.rules.exposure_cap_pct).replace('.', ','))} />
      </div>

      <Card className="overflow-hidden">
        <h2 className="px-4 pb-2 pt-4 text-[16px] font-semibold text-ink sm:px-5">{T.analystsTitle}</h2>
        <div className="hidden overflow-x-auto xl:block">
          <table className="w-full text-left text-[14px] [&_td]:whitespace-nowrap [&_th]:whitespace-nowrap">
            <thead>
              <tr className="border-y border-line text-[13px] text-muted">
                {T.analystCols.map((h) => (
                  <th key={h} scope="col" className="px-2 py-2 font-medium first:pl-5 last:pr-5">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ov.progressions.map((p) => (
                <tr key={p.id} className="border-b border-line last:border-0">
                  <td className="px-2 py-2 pl-5 font-semibold text-ink">
                    {p.user_name ?? `#${p.user_id}`}
                    <SegniMiniLines p={p} />
                  </td>
                  <td className="px-2 py-2">
                    <StatusBadge status={p.status} short />
                  </td>
                  <td className="px-2 py-2 tabular-nums">
                    {p.pct}%{p.pct_next ? <span className="block text-[13px] text-muted">→ {p.pct_next}% {p.pct_next_approved ? 'approvato' : 'da approvare'}</span> : null}
                  </td>
                  <td className="px-2 py-2 tabular-nums">{eur(p.bank_now)}</td>
                  <td className={`px-2 py-2 tabular-nums ${n(p.month_profit) > 0 ? 'text-brand' : n(p.month_profit) < 0 ? 'text-loss' : ''}`}>
                    {n(p.month_profit) === 0 && !p.plays_closed ? '—' : `${eur(p.month_profit, true)} (${signedPct(n(p.month_profit_pct))})`}
                  </td>
                  <td className="px-2 py-2 tabular-nums">{p.plays_closed ? pctText(p.max_drawdown_pct) : '—'}</td>
                  <td className="px-2 py-2 tabular-nums">
                    {p.calo_pct !== undefined ? pctText(p.calo_pct) : '—'}
                    {p.stake_coef_calo ? <span className="block text-[13px] text-muted">stake × {Number(p.stake_coef_calo) === 1 ? '1' : comma(p.stake_coef_calo)}</span> : null}
                  </td>
                  <td className="px-2 py-2 tabular-nums">
                    {p.plays_closed} ({p.plays_won}){p.plays_open ? ` · ${p.plays_open} in corso` : ''}
                  </td>
                  <td className={`px-2 py-2 tabular-nums ${(p.clv?.mean_pct ?? 0) < 0 ? 'text-loss' : ''}`} title={clvLong(p.clv)}>
                    {clvShort(p.clv)}
                    <span className="block text-[13px] text-muted">{p.clv?.plays ?? 0} giocate</span>
                  </td>
                  <td className="px-2 py-2 pr-5">
                    <AdminActions p={p} busy={busy === p.id} act={act} onClose={() => setSheet({ kind: 'close', prog: p })} />
                  </td>
                </tr>
              ))}
              {ov.without.map((u) => (
                <tr key={`w${u.user_id}`} className="border-b border-line last:border-0">
                  <td className="px-2 py-2 pl-5 font-semibold text-ink">{u.user_name ?? `#${u.user_id}`}</td>
                  <td className="px-2 py-2">
                    <span className="inline-flex rounded-full bg-surface-2 px-2.5 py-1 text-[13px] font-semibold text-muted">{T.notActive}</span>
                  </td>
                  <td className="px-2 py-2">—</td>
                  <td className="px-2 py-2">—</td>
                  <td className="px-2 py-2">—</td>
                  <td className="px-2 py-2">—</td>
                  <td className="px-2 py-2">—</td>
                  <td className="px-2 py-2 tabular-nums">{T.inGiocate(u.plays ?? 0, u.won ?? 0)}</td>
                  <td className="px-2 py-2 tabular-nums" title={clvLong(u.clv)}>
                    {clvShort(u.clv)}
                    <span className="block text-[13px] text-muted">{u.clv?.plays ?? 0} giocate</span>
                  </td>
                  <td className="px-2 py-2 pr-5">
                    <button type="button" className={`${btnOutline} min-h-11 text-[13px]`} onClick={() => setSheet({ kind: 'open', userId: u.user_id, name: u.user_name ?? `#${u.user_id}` })}>
                      {T.activateWith(eur(r.initial_bank).replace(',00', ''))}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="divide-y divide-line border-t border-line xl:hidden">
          {ov.progressions.map((p) => (
            <li key={p.id} className="space-y-2 px-4 py-3 sm:px-5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[14px] font-semibold text-ink">{p.user_name ?? `#${p.user_id}`}</p>
                <StatusBadge status={p.status} />
              </div>
              <SegniMiniLines p={p} />
              <dl className="grid grid-cols-3 gap-2 text-[13px]">
                <div>
                  <dt className="text-muted">Cassa</dt>
                  <dd className="font-semibold tabular-nums text-ink">{eur(p.bank_now)}</dd>
                </div>
                <div>
                  <dt className="text-muted">Mese</dt>
                  <dd className={`font-semibold tabular-nums ${n(p.month_profit) > 0 ? 'text-brand' : n(p.month_profit) < 0 ? 'text-loss' : 'text-ink'}`}>{eur(p.month_profit, true)}</dd>
                </div>
                <div>
                  <dt className="text-muted">CLV</dt>
                  <dd className={`font-semibold tabular-nums ${(p.clv?.mean_pct ?? 0) < 0 ? 'text-loss' : 'text-ink'}`}>{clvShort(p.clv)}</dd>
                </div>
              </dl>
              <p className="text-[13px] text-muted">
                {pctText(p.pct)}{p.pct_next ? ` → ${pctText(p.pct_next)} ${p.pct_next_approved ? 'approvato' : 'da approvare'}` : ''} · calo max {pctText(p.max_drawdown_pct)}
                {p.calo_pct !== undefined ? ` · calo attuale ${pctText(p.calo_pct)}` : ''} · {p.plays_closed} ({p.plays_won})
                {p.plays_open ? ` · ${p.plays_open} in corso` : ''} · {clvLong(p.clv)}
              </p>
              <AdminActions p={p} busy={busy === p.id} act={act} onClose={() => setSheet({ kind: 'close', prog: p })} />
            </li>
          ))}
          {ov.without.map((u) => (
            <li key={`w${u.user_id}`} className="space-y-2 px-4 py-3 sm:px-5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[14px] font-semibold text-ink">{u.user_name ?? `#${u.user_id}`}</p>
                <span className="inline-flex rounded-full bg-surface-2 px-2.5 py-1 text-[13px] font-semibold text-muted">{T.notActive}</span>
              </div>
              <p className="text-[13px] text-muted">
                {T.inGiocate(u.plays ?? 0, u.won ?? 0)} · {clvLong(u.clv)}
              </p>
              <button type="button" className={btnOutline} onClick={() => setSheet({ kind: 'open', userId: u.user_id, name: u.user_name ?? `#${u.user_id}` })}>
                {T.activateWith(eur(r.initial_bank).replace(',00', ''))}
              </button>
            </li>
          ))}
          {!ov.progressions.length && !ov.without.length ? <li className="px-4 py-3 text-[14px] text-muted">Nessun analista con giocate nel Diario.</li> : null}
        </ul>
        <p className="border-t border-line px-4 py-3 text-[13px] text-muted sm:px-5">{T.clvNote}</p>
      </Card>
      {msg ? <p className="text-[14px] text-loss">{msg}</p> : null}

      <CapitalRegisterCard refresh={ov} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-4 sm:p-5">
          <h2 className="text-[16px] font-semibold text-ink">{T.adminRules}</h2>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-[14px] text-ink">
            {T.adminRulesList({
              initial: eur(r.initial_bank),
              cap: r.clv_cap_pct,
              minPlays: r.clv_min_plays,
              exp: r.exposure_cap_pct,
              day: r.day_cap_pct ?? '12',
              stop: r.stop_pct,
              a: r.admin_pct,
              re: r.reinvest_pct,
              an: r.analyst_pct,
            }).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          <button type="button" className={`${btnGhost} mt-3`} aria-expanded={editRules} onClick={() => setEditRules((v) => !v)}>
            {editRules ? 'Chiudi la modifica' : T.editRules}
          </button>
          {editRules ? <RulesEditor rules={r} onSaved={onChanged} /> : null}
        </Card>
        <Card className="p-4 sm:p-5">
          <h2 className="text-[16px] font-semibold text-ink">{T.logTitle}</h2>
          {ov.log.length ? (
            <ul className="mt-2 max-h-[420px] space-y-2 overflow-y-auto pr-1">
              {ov.log.map((l, i) => (
                <li key={`${l.at}-${i}`} className="grid grid-cols-[88px_minmax(0,1fr)] gap-2 text-[14px]">
                  <span className="text-[13px] tabular-nums text-muted">{when(l.at)}</span>
                  <span className="text-ink">
                    {l.segni_label ? (
                      <>
                        <SegniTag label={l.segni_label} />{' '}
                      </>
                    ) : null}
                    {l.detail}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-[14px] text-muted">Ancora nessuna modifica.</p>
          )}
        </Card>
      </div>

      {sheet?.kind === 'open' ? (
        <OpenSheet
          userId={sheet.userId}
          name={sheet.name}
          rules={r}
          onClose={() => setSheet(null)}
          onDone={() => {
            setSheet(null)
            onChanged()
          }}
        />
      ) : null}
      {sheet?.kind === 'close' ? (
        <Sheet
          title={T.closeProg}
          onClose={() => setSheet(null)}
          footer={
            <>
              <button
                type="button"
                className={`${btnDanger} flex-1`}
                disabled={busy !== null}
                onClick={() => {
                  const id = sheet.prog.id
                  setSheet(null)
                  void act(id, () => setProgressionStatus(id, 'close'))
                }}
              >
                {T.closeProg}
              </button>
              <button type="button" className={btnGhost} onClick={() => setSheet(null)}>
                {T.cancel}
              </button>
            </>
          }
        >
          <p className="mt-2 text-[14px] text-ink">
            La progressione di {sheet.prog.user_name ?? 'questo analista'} si chiude con la cassa a {eur(sheet.prog.bank_now)}. Resta nello storico in sola lettura; per
            ripartire se ne apre una nuova.
          </p>
        </Sheet>
      ) : null}
    </div>
  )
}

function AdminActions({ p, busy, act, onClose }: { p: ProgSummary; busy: boolean; act: (id: number, fn: () => Promise<unknown>) => Promise<void>; onClose: () => void }) {
  const small = 'min-h-11 px-3 text-[13px]'
  return (
    <div className="flex flex-wrap gap-2">
      <Link to={`/progressioni/${p.id}`} className={`${btnGhost} ${small}`}>
        {T.openBtn}
      </Link>
      {p.status === 'attiva' || p.status === 'stop' ? (
        <button type="button" className={`${ghostTone('text-warn')} ${small} border-warn`} disabled={busy} onClick={() => void act(p.id, () => setProgressionStatus(p.id, 'pause'))}>
          {T.pause}
        </button>
      ) : null}
      {p.status === 'pausa' ? (
        <button type="button" className={`${ghostTone('text-brand')} ${small} border-brand`} disabled={busy} onClick={() => void act(p.id, () => setProgressionStatus(p.id, 'resume'))}>
          {T.resume}
        </button>
      ) : null}
      {p.pct_next && !p.pct_next_approved ? (
        <button type="button" className={`${btnOutline} ${small}`} disabled={busy} onClick={() => void act(p.id, () => approvePct(p.id))}>
          Approva {p.pct_next}%
        </button>
      ) : null}
      <button type="button" className={`${ghostTone('text-loss')} ${small} border-loss`} disabled={busy} onClick={onClose}>
        Chiudi
      </button>
    </div>
  )
}

function OpenSheet({ userId, name, rules, onClose, onDone }: { userId: number; name: string; rules: ProgRules; onClose: () => void; onDone: () => void }) {
  const [bank, setBank] = useState(String(rules.initial_bank).replace('.', ','))
  const [pct, setPct] = useState(Number(rules.default_pct) || 1)
  const [from, setFrom] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const value = Number(bank.replace(/\./g, '').replace(',', '.'))
  const ok = Number.isFinite(value) && value > 0
  // mesi passati da cui ricostruire (fino a 3 indietro): «Novembre (reale)» nasce cosi'
  const pastMonths = useMemo(() => {
    const now = new Date()
    const out: string[] = []
    for (let k = 1; k <= 3; k++) {
      const d = new Date(now.getFullYear(), now.getMonth() - k, 1)
      out.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`)
    }
    return out
  }, [])
  const submit = async () => {
    setBusy(true)
    setMsg(null)
    try {
      await openProgression(userId, value.toFixed(2), pct, from || null)
      onDone()
    } catch (e) {
      setMsg(errText(e))
      setBusy(false)
    }
  }
  const pcts = [1, 2, 3, 4, 5].filter((x) => x <= Number(rules.max_pct))
  const field = 'mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]'
  return (
    <Sheet
      title={`Attiva la progressione di ${name}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!ok || busy} onClick={() => void submit()}>
            {T.activateWith(ok ? eur(value) : '—')}
          </button>
          <button type="button" className={btnGhost} onClick={onClose}>
            {T.cancel}
          </button>
        </>
      }
    >
      <label className="mt-3 block text-[13px] font-medium text-ink" htmlFor="prog-open-bank">
        Cassa iniziale (€)
      </label>
      <input id="prog-open-bank" inputMode="decimal" value={bank} onChange={(e) => setBank(e.target.value)} className={field} />
      <label className="mt-3 block text-[13px] font-medium text-ink" htmlFor="prog-open-pct">
        Percentuale di partenza
      </label>
      <select id="prog-open-pct" value={pct} onChange={(e) => setPct(Number(e.target.value))} className={field}>
        {pcts.map((x) => (
          <option key={x} value={x}>
            {x}%{x === 1 ? ' · consigliato' : ''}
          </option>
        ))}
      </select>
      <label className="mt-3 block text-[13px] font-medium text-ink" htmlFor="prog-open-from">
        Parte da
      </label>
      <select id="prog-open-from" value={from} onChange={(e) => setFrom(e.target.value)} className={field}>
        <option value="">Oggi: solo le giocate messe in progressione da qui in avanti</option>
        {pastMonths.map((m) => (
          <option key={m} value={m}>
            1° {monthName(m)}: ricostruisce le giocate già chiuse
          </option>
        ))}
      </select>
      <p className="mt-2 text-[13px] text-muted">
        {from
          ? `Il Diario rifà i mesi da ${monthName(from)} con tutte le giocate chiuse di ${name}, all’${pct}% della cassa del mattino e con lo stop del mese. Ogni mese finito si chiude «da approvare». Il mese in corso parte vuoto.`
          : 'La progressione parte da oggi: il mese in corso usa questa cassa come inizio mese e come massimo raggiunto.'}
      </p>
      {msg ? <p className="mt-2 text-[14px] text-loss">{msg}</p> : null}
    </Sheet>
  )
}

const RULE_FIELDS: { key: keyof ProgRules; label: string; suffix: string }[] = [
  { key: 'initial_bank', label: 'Cassa iniziale proposta', suffix: '€' },
  { key: 'default_pct', label: 'Percentuale di partenza', suffix: '%' },
  { key: 'max_pct', label: 'Percentuale massima del menù', suffix: '%' },
  { key: 'exposure_cap_pct', label: 'Esposizione massima (da 10 a 20, normali + Segni)', suffix: '%' },
  { key: 'day_cap_pct', label: 'Tetto del giorno', suffix: '%' },
  { key: 'stop_pct', label: 'Stop del mese', suffix: '%' },
  { key: 'admin_pct', label: 'Quota amministratori', suffix: '%' },
  { key: 'reinvest_pct', label: 'Riserva per le ricariche', suffix: '%' },
  { key: 'analyst_pct', label: 'Quota analista', suffix: '%' },
  { key: 'clv_cap_pct', label: 'Tetto con CLV non positivo', suffix: '%' },
  { key: 'clv_min_plays', label: 'Giocate con CLV per sbloccare', suffix: '' },
]

function RulesEditor({ rules, onSaved }: { rules: ProgRules; onSaved: () => void }) {
  const [form, setForm] = useState<Record<string, string>>(() => Object.fromEntries(RULE_FIELDS.map((f) => [f.key, String(rules[f.key])])))
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  useEffect(() => setForm(Object.fromEntries(RULE_FIELDS.map((f) => [f.key, String(rules[f.key])]))), [rules])
  const num = (k: string) => Number(String(form[k] ?? '').replace(',', '.'))
  const sum = num('admin_pct') + num('reinvest_pct') + num('analyst_pct')
  const expOk = num('exposure_cap_pct') >= 10 && num('exposure_cap_pct') <= 20 // Giovanni 20/12: il server rifiuta il resto
  const dirty = RULE_FIELDS.some((f) => String(rules[f.key]) !== form[f.key])
  const save = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const payload: Record<string, string | number> = {}
      for (const f of RULE_FIELDS) payload[f.key] = f.key === 'clv_min_plays' ? Math.round(num(f.key)) : String(form[f.key]).replace(',', '.')
      await saveProgRules(payload as Partial<ProgRules>)
      setMsg({ ok: true, text: 'Regole salvate. Valgono dalle prossime giocate e dalla prossima chiusura.' })
      onSaved()
    } catch (e) {
      setMsg({ ok: false, text: errText(e) })
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="mt-3 border-t border-line pt-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {RULE_FIELDS.map((f) => (
          <label key={f.key} className="block">
            <span className="text-[13px] font-medium text-muted">{f.label}</span>
            <span className="mt-1 flex items-center gap-2">
              <input
                inputMode="decimal"
                value={form[f.key] ?? ''}
                onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value }))}
                className="min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] tabular-nums text-ink focus:outline-none focus:ring-2 focus:ring-brand sm:text-[14px]"
              />
              {f.suffix ? <span className="text-[14px] text-muted">{f.suffix}</span> : null}
            </span>
          </label>
        ))}
      </div>
      <p className={`mt-3 text-[13px] ${sum === 100 ? 'text-muted' : 'text-loss'}`}>
        Ripartizione: {form.admin_pct}% + {form.reinvest_pct}% + {form.analyst_pct}% = {sum}%{sum === 100 ? '' : ' (deve fare 100%)'}
      </p>
      {!expOk ? <p className="mt-1 text-[13px] text-loss">L'esposizione massima va da 10% a 20%.</p> : null}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className={btnPrimary} disabled={!dirty || busy || sum !== 100 || !expOk} onClick={() => void save()}>
          Salva le regole
        </button>
        {msg ? <span className={`text-[14px] ${msg.ok ? 'text-brand' : 'text-loss'}`}>{msg.text}</span> : null}
      </div>
    </div>
  )
}
