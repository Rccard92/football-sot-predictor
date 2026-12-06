/** «Registra a posteriori» (06/12/2026, caso di Giovanni, Kayserispor – Bodrum): solo amministratori.
 *  Una giocata presa davvero sul book ma salvata quando la gara era già iniziata. Motivo e foto della ricevuta
 *  obbligatori; conta nella progressione dell'analista (i soldi sono stati puntati) ma resta fuori dal Report e dalle
 *  statistiche, CLV n.d. Il blocco del Diario a gara iniziata resta per tutti gli altri. */
import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  createLateEntry,
  getJournalMeta,
  listAnalysts,
  type JournalMeta,
  type MatchTableRow,
} from '../../lib/analystJournalApi'
import { signLabel } from './diarioFormat'

const BOOKS = ['Bet365', 'Sisal', 'Snai', 'Eurobet', 'Goldbet', 'Lottomatica', 'Planetwin365', 'Betfair', 'William Hill', 'Unibet', 'Pinnacle']
const MIN_REASON = 15
const input = 'mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-[14px]'
const label = 'text-[13px] font-medium text-slate-600'

let metaOnce: Promise<JournalMeta | null> | null = null
function loadMeta(): Promise<JournalMeta | null> {
  if (!metaOnce) metaOnce = getJournalMeta().catch(() => null)
  return metaOnce
}

export function LateSaveButton({ row }: { row: MatchTableRow }) {
  const [meta, setMeta] = useState<JournalMeta | null>(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    let alive = true
    void loadMeta().then((m) => {
      if (alive) setMeta(m)
    })
    return () => {
      alive = false
    }
  }, [])
  if (!meta?.is_admin) return null
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-[13px] font-medium text-slate-700"
        data-testid="registra-a-posteriori"
        title="Solo amministratori: giocata presa davvero ma salvata a gara iniziata"
      >
        Registra a posteriori
      </button>
      {open ? createPortal(<LateSaveDialog row={row} meta={meta} onClose={() => setOpen(false)} />, document.body) : null}
    </>
  )
}

function LateSaveDialog({ row, meta, onClose }: { row: MatchTableRow; meta: JournalMeta; onClose: () => void }) {
  const [analysts, setAnalysts] = useState<{ id: number; name: string }[]>([])
  const [userId, setUserId] = useState('')
  const [key, setKey] = useState('')
  const [quota, setQuota] = useState('')
  const [book, setBook] = useState('Bet365')
  const [placedAt, setPlacedAt] = useState('')
  const [reason, setReason] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [progression, setProgression] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<{ progression: boolean } | null>(null)
  useEffect(() => {
    listAnalysts().then((r) => setAnalysts(r.analysts), () => undefined)
  }, [])
  const groups = new Map<string, JournalMeta['markets']>()
  for (const m of meta.markets) groups.set(m.group, [...(groups.get(m.group) ?? []), m])
  const reasonOk = reason.trim().length >= MIN_REASON
  const ready = !!userId && !!key && !!quota.trim() && !!book.trim() && reasonOk && !!file && !busy

  const save = async () => {
    if (!ready || !file) return
    setBusy(true)
    setError(null)
    try {
      const r = await createLateEntry({
        user_id: Number(userId),
        today_fixture_id: row.today_fixture_id,
        market_key: key,
        quota: quota.trim(),
        bookmaker: book.trim(),
        reason: reason.trim(),
        placed_at: placedAt,
        progression,
        file,
      })
      setDone({ progression: r.progression })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Non salvata')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-[75] flex items-start justify-center overflow-y-auto bg-slate-900/50 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Registra a posteriori"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="w-full max-w-xl space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-900">Registra a posteriori</h2>
            <p className="text-sm text-slate-600">
              {row.home_team} – {row.away_team}
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-300 px-3 py-1.5 text-[13px] font-medium text-slate-700">
            Chiudi
          </button>
        </div>
        <p className="rounded-lg bg-slate-100 px-3 py-2 text-[13px] text-slate-700">
          Solo per una giocata presa davvero sul book ma non salvata prima del calcio d’inizio. Conta nella progressione, resta fuori dal Report e dalle statistiche; CLV n.d.
        </p>
        {done ? (
          <div className="space-y-2" data-testid="a-posteriori-salvata">
            <p className="text-[14px] font-semibold text-emerald-700">Registrata a posteriori.</p>
            <p className="text-[13px] text-slate-600">{done.progression ? 'È nella progressione dell’analista.' : 'Non è in progressione.'}</p>
          </div>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className={label}>Analista</span>
                <select className={input} value={userId} onChange={(e) => setUserId(e.target.value)} aria-label="Analista">
                  <option value="">Scegli l’analista</option>
                  {analysts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className={label}>Segno</span>
                <select className={input} value={key} onChange={(e) => setKey(e.target.value)} aria-label="Segno">
                  <option value="">Scegli il segno</option>
                  {[...groups.entries()].map(([g, list]) => (
                    <optgroup key={g} label={g}>
                      {list.map((m) => (
                        <option key={m.key} value={m.key}>
                          {signLabel(m.label)}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className={label}>Quota presa</span>
                <input className={input} inputMode="decimal" placeholder="es. 1,30" value={quota} onChange={(e) => setQuota(e.target.value)} aria-label="Quota presa" />
              </label>
              <label className="block">
                <span className={label}>Bookmaker</span>
                <input className={input} list="a-posteriori-book" value={book} onChange={(e) => setBook(e.target.value)} maxLength={40} aria-label="Bookmaker" />
                <datalist id="a-posteriori-book">
                  {BOOKS.map((b) => (
                    <option key={b} value={b} />
                  ))}
                </datalist>
              </label>
              <label className="block">
                <span className={label}>Ora della giocata (facoltativa)</span>
                <input className={input} type="time" value={placedAt} onChange={(e) => setPlacedAt(e.target.value)} aria-label="Ora della giocata" />
              </label>
              <label className="block">
                <span className={label}>Foto della ricevuta</span>
                <input
                  className="mt-1 block w-full text-[13px]"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  aria-label="Foto della ricevuta"
                />
              </label>
            </div>
            <label className="block">
              <span className={label}>Motivo (almeno {MIN_REASON} caratteri)</span>
              <textarea className={input} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} aria-label="Motivo" placeholder="es. gara partita mentre ricaricava il conto" />
            </label>
            <label className="flex items-center gap-2 text-[14px] text-slate-700">
              <input type="checkbox" checked={progression} onChange={(e) => setProgression(e.target.checked)} />
              Metti in progressione
            </label>
            {error ? <p className="rounded-lg bg-red-50 px-3 py-2 text-[13px] text-red-700">{error}</p> : null}
            <button
              type="button"
              disabled={!ready}
              onClick={() => void save()}
              className="rounded-lg bg-slate-900 px-4 py-2 text-[14px] font-semibold text-white disabled:opacity-40"
              data-testid="conferma-a-posteriori"
            >
              {busy ? 'Salvo…' : 'Registra a posteriori'}
            </button>
          </>
        )}
      </div>
    </div>
  )
}
