import { useState } from 'react'
import { AdminHttpError } from '../../lib/api'
import { NEWS_ANSWERS, searchNews, type NewsInput, type NewsSearch, type PanelStatus } from '../../lib/analystJournalApi'
import { C, hhmm, q2 } from './diarioFormat'

/**
 * «Notizia dell'ultima ora?» (Parte B del prompt unico del 16/12/2026): una domanda obbligatoria al posto di
 * assenze, allenatore e motivazione, con il pulsante «Cerca notizie» e i tre riquadri A assenze, B formazioni,
 * C notizie dal web. Il tool propone una risposta; l'analista conferma o cambia con un clic.
 */
type Props = {
  todayFixtureId: number
  marketKey: string | null
  value: NewsInput
  onChange: (v: NewsInput) => void
}

const STATUS_TONE: Record<PanelStatus, string> = {
  dati_presenti: 'text-slate-500',
  nessun_dato: 'text-slate-500',
  non_coperto: 'text-slate-500',
  errore_fonte: 'text-amber-700',
}

export function NewsQuestion({ todayFixtureId, marketKey, value, onChange }: Props) {
  const [search, setSearch] = useState<NewsSearch | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [touched, setTouched] = useState(false)

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      const r = await searchNews(todayFixtureId, marketKey)
      setSearch(r)
      // la proposta si preseleziona solo se l'analista non ha ancora scelto: e' un suggerimento
      if (!touched) onChange({ answer: r.proposal.answer, text: r.proposal.text, search_id: r.search_id })
      else onChange({ ...value, search_id: r.search_id })
    } catch (e) {
      setError(e instanceof AdminHttpError ? e.message : 'Ricerca non riuscita: la giocata si salva lo stesso')
    } finally {
      setBusy(false)
    }
  }

  const pick = (answer: NewsInput['answer']) => {
    setTouched(true)
    const keepText = answer !== 'no' ? (answer === search?.proposal.answer && !value.text ? search.proposal.text : value.text) : ''
    onChange({ ...value, answer, text: keepText })
  }

  return (
    <section className="space-y-2 rounded-xl border border-slate-200 p-3" data-testid="notizia-ultima-ora">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="rounded-lg bg-brand px-3 py-1.5 text-[13px] font-semibold text-white hover:opacity-90 disabled:opacity-60"
        >
          {busy ? 'Cerco…' : search ? 'Cerca di nuovo' : 'Cerca notizie'}
        </button>
        {search ? (
          <span className="text-[12px] text-slate-500">
            clic alle {hhmm(search.at)}
            {search.quota != null ? ` · quota in quel momento ${q2(search.quota)}${search.quota_source === 'mattino' ? ' (del mattino)' : ' (Bet365)'}` : ''}
            {` · formazioni uscite: ${search.lineups_out ? 'sì' : 'no'}`}
          </span>
        ) : (
          <span className="text-[12px] text-slate-500">assenze, formazioni e titoli del web delle due squadre</span>
        )}
      </div>
      {error ? <p className="text-[13px] text-amber-700">{error}</p> : null}
      {search ? <Panels search={search} /> : null}

      <div>
        <p className="text-[13px] font-semibold text-slate-800">
          Notizia dell'ultima ora? <span className="font-normal text-slate-400">(obbligatoria)</span>
        </p>
        <div className="mt-1 grid grid-cols-2 gap-1.5 sm:flex sm:flex-wrap" role="group" aria-label="Notizia dell'ultima ora?">
          {NEWS_ANSWERS.map((a) => (
            <button
              key={a.key}
              type="button"
              aria-pressed={value.answer === a.key}
              onClick={() => pick(a.key)}
              className={`rounded-lg border px-3 py-1.5 text-[13px] font-medium ${
                value.answer === a.key ? 'border-brand bg-brand text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              {a.label}
            </button>
          ))}
        </div>
        {search ? (
          <p className="mt-1 text-[12px]" style={{ color: search.proposal.answer === 'no' ? C.even.text : C.cmd.text }}>
            Proposta del tool: «{search.proposal_label}»{search.proposal.text ? ` · motivo: ${search.proposal.text}` : ''}
            {touched && value.answer && value.answer !== search.proposal.answer ? ' · l\'hai cambiata' : ''}
          </p>
        ) : null}
        {value.answer && value.answer !== 'no' ? (
          <input
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
            placeholder="In una riga, es. «fuori il portiere titolare, gioca il secondo»"
            value={value.text}
            maxLength={300}
            onChange={(e) => onChange({ ...value, text: e.target.value })}
            aria-label="Testo della notizia"
          />
        ) : null}
      </div>
    </section>
  )
}

function Status({ status, label, extra }: { status: PanelStatus; label: string; extra?: string | null }) {
  return (
    <p className={`text-[12px] italic ${STATUS_TONE[status]}`}>
      stato: {label}
      {extra ? ` · ${extra}` : ''}
    </p>
  )
}

function Panels({ search }: { search: NewsSearch }) {
  const { A, B, C: W } = search
  return (
    <div className="grid gap-2 md:grid-cols-3">
      <div className="min-w-0 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
        <p className="text-[13px] font-semibold text-slate-800">A · Assenze</p>
        <Status status={A.status} label={A.status_label} extra={A.note ?? (A.status === 'dati_presenti' || A.status === 'nessun_dato' ? `letto alle ${hhmm(A.read_at)}` : null)} />
        {Object.entries(A.teams).map(([side, list]) =>
          list.length ? (
            <div key={side} className="mt-1 text-[13px] text-slate-700">
              <span className="font-medium">{side}:</span>{' '}
              {list.map((p, i) => (
                <span key={i}>
                  {i ? ' · ' : ''}
                  {p.name}
                  {p.role ? ` (${p.role})` : ''} {p.reason ?? p.kind ?? ''}
                  {p.habitual ? <b className="text-slate-900"> · abituale</b> : null}
                </span>
              ))}
            </div>
          ) : null,
        )}
        {A.status === 'nessun_dato' ? <p className="mt-1 text-[12px] text-slate-500">Il fornitore non segnala assenze: non vuol dire che non ce ne siano.</p> : null}
      </div>

      <div className="min-w-0 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
        <p className="text-[13px] font-semibold text-slate-800">B · Formazioni</p>
        <Status status={B.status} label={B.status_label} extra={B.note} />
        {Object.entries(B.teams).map(([side, t]) => (
          <div key={side} className="mt-1 text-[13px] text-slate-700">
            <span className="font-medium">{side}:</span>{' '}
            {B.lineups_out ? (t.missing_count ? `mancano ${t.missing_count} abituali` : 'nessun abituale fuori') : `portiere abituale ${t.keeper ?? '—'}`}
            {t.short_history ? <span className="text-slate-500"> · storico corto ({t.games} gare)</span> : null}
            {(t.missing ?? []).map((m) => (
              <span key={m.id} className="block pl-2" style={m.keeper ? { color: C.loss.text, fontWeight: 600 } : undefined}>
                {m.role} {m.name}
                {m.keeper ? ' · portiere abituale fuori' : ''}
              </span>
            ))}
            {t.keepers_alternate ? <span className="block pl-2 text-slate-500">portieri in alternanza</span> : null}
          </div>
        ))}
      </div>

      <div className="min-w-0 rounded-lg border border-slate-200 bg-slate-50 p-2.5">
        <p className="text-[13px] font-semibold text-slate-800">C · Notizie dal web</p>
        <Status status={W.status} label={W.status_label} extra="ultime 48 ore" />
        {Object.entries(W.teams).map(([side, t]) => (
          <div key={side} className="mt-1 text-[13px] text-slate-700">
            <span className="font-medium">{t.team ?? side}:</span>
            {t.error ? <span className="text-amber-700"> errore della fonte</span> : t.items.length ? null : <span className="text-slate-500"> nessun titolo</span>}
            {t.items.map((n) => (
              <a key={n.link} href={n.link} target="_blank" rel="noopener noreferrer" className="mt-0.5 block break-words pl-2 hover:underline">
                «{n.title}» <span className="text-[12px] text-slate-500">{n.source} · {hhmm(n.at)}</span>
              </a>
            ))}
          </div>
        ))}
        {W.duplicates ? <p className="mt-1 text-[12px] text-slate-500">({W.duplicates} titoli doppi tolti)</p> : null}
      </div>
    </div>
  )
}
