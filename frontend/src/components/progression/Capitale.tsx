/** Fine mese e Registro del capitale (Word unico del 30/12/2026, punti 10 e 11). I conti li fa il server: qui si
 *  mostrano e l'amministratore sceglie. Nessun pagamento parte da qui: la divisione va poi approvata nel report. */

import { useCallback, useEffect, useState } from 'react'
import {
  chooseCapital,
  eur,
  getCapital,
  monthName,
  type CapitalAnalyst,
  type CapitalCard,
  type CapitalKind,
  type CapitalPreview,
  type CapitalRegister,
  type CapitalRow,
  type CapitalTotal,
  type CapitalYear,
} from '../../lib/progressionApi'
import { PaperTag, WarnList } from './Doppie'
import { btnGhost, btnPrimary, Card, Sheet } from './ui'

const errText = (e: unknown) => (e instanceof Error ? e.message : 'Errore')
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const n = (v: string | null | undefined) => Number(v ?? 0)
const tone = (v: string) => (n(v) > 0 ? 'text-brand' : n(v) < 0 ? 'text-loss' : 'text-ink')

/** Cosa succede premendo «Riporta a 1.000 €», riga per riga. */
export function previewLines(p: CapitalPreview): string[] {
  if (n(p.deposit) > 0) return [`Ricarica: ${eur(p.deposit)}`, `La cassa riparte da ${eur(p.new_bank)}`]
  if (n(p.withdrawal) > 0) {
    const out = [`Escono dalla cassa: ${eur(p.withdrawal)}`]
    if (n(p.recovered) > 0) out.push(`Prima si recuperano le ricariche dell’anno: ${eur(p.recovered)}`)
    if (n(p.admin_share) + n(p.analyst_share) + n(p.reserve_share) > 0)
      out.push(`Amministratori ${eur(p.admin_share)} · Analista ${eur(p.analyst_share)} · Riserva ricariche ${eur(p.reserve_share)}`)
    out.push(`La cassa riparte da ${eur(p.new_bank)}`)
    return out
  }
  return [`La cassa è già a ${eur(p.new_bank)}`]
}

/** I due pulsanti di fine mese. Si vedono solo quando c'è un mese da scegliere. */
export function MonthEndBox({ pid, name, card, isAdmin, onChanged }: { pid: number; name: string; card: CapitalCard; isAdmin: boolean; onChanged: () => void }) {
  const [ask, setAsk] = useState<CapitalKind | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const c = card.choice
  if (!c || !isAdmin) return <WarnList items={card.year.warnings} />
  const month = monthName(c.month, false)
  const run = async (kind: CapitalKind) => {
    setBusy(true)
    setMsg(null)
    try {
      await chooseCapital(pid, kind)
      setAsk(null)
      onChanged()
    } catch (e) {
      setMsg(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card className="p-4 sm:p-5">
      <h2 className="text-[16px] font-semibold text-ink">
        Fine di {month} · {name}
      </h2>
      <p className="mt-1 text-[14px] text-muted">
        {c.can_choose
          ? 'Scegli prima della prima giocata del mese nuovo. Se non scegli, la cassa continua com’è.'
          : c.open_plays
            ? `${cap(c.reason ?? '')}. I pulsanti si accendono quando si chiudono.`
            : `${c.reason ?? ''}.`}
      </p>
      {c.choice && c.decided ? <p className="mt-1 text-[14px] text-ink">Scelta fatta: {c.choice === 'riporta' ? 'Riporta a 1.000 €' : 'Continua con la cassa attuale'}</p> : null}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className={btnPrimary} disabled={!c.can_choose || !c.can_bring_back || busy} onClick={() => setAsk('riporta')}>
          Riporta a 1.000 €
        </button>
        <button type="button" className={btnGhost} disabled={!c.can_choose || busy} onClick={() => setAsk('continua')}>
          Continua con la cassa attuale
        </button>
      </div>
      {c.can_choose && c.reason ? <p className="mt-2 text-[13px] text-loss">{cap(c.reason)}</p> : null}
      <WarnList items={card.year.warnings} className="mt-3" />
      {ask ? (
        <Sheet
          title={ask === 'riporta' ? `Riporta a 1.000 € la cassa di ${name}?` : `Continua con la cassa attuale di ${name}?`}
          onClose={() => setAsk(null)}
          footer={
            <>
              <button type="button" className={`${btnPrimary} flex-1`} disabled={busy} onClick={() => void run(ask)}>
                Conferma
              </button>
              <button type="button" className={btnGhost} onClick={() => setAsk(null)}>
                Annulla
              </button>
            </>
          }
        >
          <ul className="mt-2 space-y-1 text-[14px] text-ink">
            {ask === 'riporta' && c.preview ? previewLines(c.preview).map((t) => <li key={t}>{t}</li>) : <li>Resta tutto nella cassa: nessuna ricarica e nessuna divisione.</li>}
          </ul>
          <p className="mt-2 text-[13px] text-muted">Il tool calcola e scrive il registro, non paga nessuno. Si può cambiare idea fino alla prima giocata del mese nuovo.</p>
          {msg ? <p className="mt-2 text-[14px] text-loss">{msg}</p> : null}
        </Sheet>
      ) : null}
    </Card>
  )
}

const COLS = ['Mese', 'Inizio', 'Risultato', 'Fine', 'Ricarica / Prelievo', 'Cassa nuovo mese', 'Capitale netto', 'Risultato totale']
const move = (r: { deposit: string; withdrawal: string }) => {
  const parts = [n(r.deposit) > 0 ? `+${eur(r.deposit)}` : null, n(r.withdrawal) > 0 ? `−${eur(r.withdrawal)}` : null].filter(Boolean)
  return parts.length ? parts.join(' / ') : '—'
}
const state = (r: CapitalRow) => (r.open ? 'in corso' : r.to_approve ? 'divisione da approvare' : r.choice === 'riporta' ? 'riportata a 1.000 €' : 'continua')
const split = (r: CapitalRow) =>
  n(r.withdrawal) > 0
    ? `Recupero ricariche ${eur(r.recovered)} · amministratori ${eur(r.admin_share)} · analista ${eur(r.analyst_share)} · riserva ${eur(r.reserve_share)}`
    : null

function Rows({ rows, total }: { rows: CapitalRow[]; total: CapitalTotal }) {
  return (
    <>
      <div className="hidden overflow-x-auto xl:block">
        <table className="w-full text-left text-[14px] tabular-nums [&_td]:whitespace-nowrap [&_th]:whitespace-nowrap">
          <thead>
            <tr className="border-y border-line text-[13px] text-muted">
              {COLS.map((c) => (
                <th key={c} scope="col" className="px-3 py-2 font-medium first:pl-5 last:pr-5">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.month} className="border-b border-line">
                <td className="px-3 py-2 pl-5">
                  {cap(monthName(r.month))}
                  <span className="block text-[13px] text-muted">{state(r)}</span>
                </td>
                <td className="px-3 py-2">{eur(r.start_bank)}</td>
                <td className={`px-3 py-2 ${tone(r.result)}`}>{eur(r.result, true)}</td>
                <td className="px-3 py-2">{eur(r.end_bank)}</td>
                <td className="px-3 py-2" title={split(r) ?? undefined}>
                  {move(r)}
                  {split(r) ? <span className="block max-w-[260px] !whitespace-normal text-[13px] text-muted">{split(r)}</span> : null}
                </td>
                <td className="px-3 py-2">{r.open ? '—' : eur(r.new_bank)}</td>
                <td className="px-3 py-2">{eur(r.net_capital)}</td>
                <td className={`px-3 py-2 pr-5 ${tone(r.total_result)}`}>{eur(r.total_result, true)}</td>
              </tr>
            ))}
            <tr className="font-semibold text-ink">
              <td className="px-3 py-2 pl-5">TOTALE</td>
              <td className="px-3 py-2" />
              <td className={`px-3 py-2 ${tone(total.total_result)}`}>{eur(total.total_result, true)}</td>
              <td className="px-3 py-2">{eur(total.bank)}</td>
              <td className="px-3 py-2">{move(total)}</td>
              <td className="px-3 py-2" />
              <td className="px-3 py-2">{eur(total.net_capital)}</td>
              <td className={`px-3 py-2 pr-5 ${tone(total.total_result)}`}>{eur(total.total_result, true)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-line border-t border-line tabular-nums xl:hidden">
        {rows.map((r) => (
          <li key={r.month} className="px-4 py-3 sm:px-5">
            <div className="flex items-baseline justify-between gap-2">
              <p className="text-[14px] font-semibold text-ink">{cap(monthName(r.month))}</p>
              <p className="text-[13px] text-muted">{state(r)}</p>
            </div>
            <p className="text-[14px] text-ink">
              {eur(r.start_bank)} → {eur(r.end_bank)} <span className={tone(r.result)}>({eur(r.result, true)})</span>
            </p>
            {move(r) !== '—' ? (
              <p className="text-[13px] text-ink">
                Ricarica / prelievo {move(r)} · nuovo mese {eur(r.new_bank)}
              </p>
            ) : null}
            {split(r) ? <p className="text-[13px] text-muted">{split(r)}</p> : null}
            <p className="text-[13px] text-muted">
              Capitale netto {eur(r.net_capital)} · risultato totale {eur(r.total_result, true)}
            </p>
          </li>
        ))}
        <li className="bg-surface-2 px-4 py-3 sm:px-5">
          <p className="text-[14px] font-semibold text-ink">TOTALE</p>
          <p className="text-[14px] text-ink">
            Cassa {eur(total.bank)} · risultato <span className={tone(total.total_result)}>{eur(total.total_result, true)}</span>
          </p>
          <p className="text-[13px] text-muted">
            Ricariche {eur(total.deposit)} · prelievi {eur(total.withdrawal)} · capitale netto {eur(total.net_capital)}
          </p>
        </li>
      </ul>
    </>
  )
}

function YearLine({ y }: { y: CapitalYear }) {
  return (
    <p className="px-4 py-3 text-[13px] text-muted sm:px-5">
      Ricariche {y.year}: {eur(y.deposited)}
      {y.cap ? ` su ${eur(y.cap)} (restano ${eur(y.left)})` : ' (il tetto di 600 € l’anno parte dal 1° gennaio 2027)'} · da recuperare {eur(y.to_recover)} · riserva per le ricariche {eur(y.reserve)}
    </p>
  )
}

function AnalystBlock({ a }: { a: CapitalAnalyst }) {
  return (
    <div className="border-t border-line first:border-t-0">
      <h3 className="px-4 pb-2 pt-4 text-[15px] font-semibold text-ink sm:px-5">{a.user_name ?? `Analista ${a.user_id}`}</h3>
      <Rows rows={a.rows} total={a.total} />
      <YearLine y={a.year} />
      <div className="px-4 pb-3 empty:hidden sm:px-5">
        <WarnList items={a.year.warnings} />
      </div>
      {a.paper ? (
        <details className="border-t border-line">
          <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-4 py-2 text-[14px] font-medium text-ink sm:px-5">
            <PaperTag /> Cassa di prova delle Segni: {eur(a.paper.total.bank)}
          </summary>
          <Rows rows={a.paper.rows} total={a.paper.total} />
        </details>
      ) : null}
    </div>
  )
}

/** Registro del capitale: una riga per mese e per analista, con il TOTALE. Solo amministratori. refresh: numero che
 *  cambia quando la vista sopra si ricarica. */
export function CapitalRegisterCard({ refresh }: { refresh?: unknown }) {
  const [data, setData] = useState<CapitalRegister | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => {
    getCapital().then(
      (d) => {
        setData(d)
        setError(null)
      },
      (e: unknown) => setError(errText(e)),
    )
  }, [])
  useEffect(() => load(), [load, refresh])
  return (
    <Card className="overflow-hidden">
      <div className="border-b border-line px-4 pb-3 pt-4 sm:px-5">
        <h2 className="text-[16px] font-semibold text-ink">Registro del capitale</h2>
        <p className="mt-1 text-[13px] text-muted">
          Quanto è entrato e uscito davvero, mese per mese. Capitale netto = 1.000 € più le ricariche meno i prelievi. Risultato totale = somma dei risultati dei mesi.
        </p>
      </div>
      {error ? <p className="px-4 py-3 text-[14px] text-loss sm:px-5">{error}</p> : null}
      {!data && !error ? <p className="px-4 py-3 text-[14px] text-muted sm:px-5">Carico…</p> : null}
      {data?.analysts.map((a) => <AnalystBlock key={a.progression_id} a={a} />)}
      {data && !data.analysts.length ? <p className="px-4 py-3 text-[14px] text-muted sm:px-5">Nessuna progressione aperta.</p> : null}
    </Card>
  )
}
