import { useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { useOptionalAuth } from '../../contexts/AuthContext'
import { AdminHttpError } from '../../lib/api'
import {
  checkPlay,
  createEntry,
  formatEuro,
  getCycle,
  getFixtureInfo,
  listCycles,
  savePaperPlay,
  uploadEntryPhoto,
  type Cycle,
  type FixtureInfo,
  type JournalSource,
  type NewsInput,
  type PlayCheck,
  type ToolSnapshot,
} from '../../lib/analystJournalApi'
import { addEntry, eur, listProgressions, stakePreview, type ProgSummary, type StakePreview } from '../../lib/progressionApi'
import { previewSegni, type SegniPlacement } from '../../lib/segniApi'
import { C, hhmm, q2, quoteSourceText, signLabel } from './diarioFormat'
import { DataCheckBox } from './DiarioScheda'
import { NewsQuestion } from './NewsQuestion'
import { OddsAge } from './OddsAge'

const JOURNAL_TAB = 'diario-analisi'
/** bookmaker piu' usati (si puo' scrivere anche un altro) */
const BOOKMAKERS = ['Bet365', 'Sisal', 'Snai', 'Eurobet', 'Goldbet', 'Lottomatica', 'Planetwin365', 'Betfair', 'William Hill', 'Unibet', 'Pinnacle']
const LAST_BOOK_KEY = 'diario-ultimo-bookmaker'
// 16/12/2026 (Parte B): le tre domande (assenze, allenatore, motivazione) escono dal modulo; resta
// «Notizia dell'ultima ora?» (NewsQuestion). Le risposte vecchie restano nelle giocate e nell'export.
const NEWS_TEXT_MIN = 3
const RISK_MIN = 15
const EXCEPTION_MIN = 15
const MAX_PHOTOS = 5
const MAX_PHOTO_BYTES = 5 * 1024 * 1024
const CAPTION_MIN = 5
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']

function lastBookmaker(): string {
  try {
    return window.localStorage.getItem(LAST_BOOK_KEY) ?? ''
  } catch {
    return ''
  }
}

function rememberBookmaker(name: string) {
  try {
    window.localStorage.setItem(LAST_BOOK_KEY, name)
  } catch {
    // niente: e' solo una comodita'
  }
}
const inputClass = 'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none'

type Props = {
  todayFixtureId: number
  source: JournalSource
  marketKey?: string | null
  quota?: number | null
  tool?: ToolSnapshot
  className?: string
  compact?: boolean
}

/** "Aggiungi al diario": visibile a chi ha la scheda Diario analisi (analisti e amministratori, anche con l'accesso di emergenza). */
export function AddToJournalButton({ todayFixtureId, source, marketKey, quota, tool, className, compact }: Props) {
  const auth = useOptionalAuth()
  const [open, setOpen] = useState(false)
  if (!auth?.me || !auth.canSee(JOURNAL_TAB)) return null
  return (
    <>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation()
          setOpen(true)
        }}
        data-testid="add-to-journal"
        className={
          className ??
          `inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 font-semibold text-indigo-800 hover:bg-indigo-100 ${
            compact ? 'px-2.5 py-1.5 text-[13px]' : 'px-3 py-2 text-sm'
          }`
        }
      >
        + Aggiungi al diario
      </button>
      {open ? <JournalDialog todayFixtureId={todayFixtureId} source={source} marketKey={marketKey ?? null} quota={quota ?? null} tool={tool} onClose={() => setOpen(false)} /> : null}
    </>
  )
}

type StagedPhoto = { file: File; caption: string; preview: string }

/** «Prima di salvare» (capitolato del 24/11/2026, modifiche 4, 8 e 18): segno, quota presa, bookmaker, progressione,
 *  puntata; tre domande obbligatorie; «Cosa potrebbe smentire questa giocata?»; foto facoltative. Un segno bloccato
 *  (o fuori fascia) si salva solo come eccezione, con il motivo scritto. */
export function JournalDialog({
  todayFixtureId,
  source,
  marketKey,
  quota,
  tool,
  onClose,
}: {
  todayFixtureId: number
  source: JournalSource
  marketKey: string | null
  quota?: number | null
  tool?: ToolSnapshot
  onClose: () => void
}) {
  const openedAt = useRef(0)
  const papered = useRef<Set<string>>(new Set())
  const [info, setInfo] = useState<FixtureInfo | null>(null)
  const [cycles, setCycles] = useState<Cycle[]>([])
  // 07/12/2026: la giocata entra subito nella progressione di chi la salva (pannello Progressioni)
  const [prog, setProg] = useState<ProgSummary | null>(null)
  const [inProg, setInProg] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [market, setMarket] = useState(marketKey ?? '')
  // quota presa (09/11/2026): la scrive l'analista, non si riempie con la quota del tool
  const [quotaText, setQuotaText] = useState('')
  const [bookmaker, setBookmaker] = useState(lastBookmaker)
  const [cycleId, setCycleId] = useState<number | null>(null)
  const [stakeText, setStakeText] = useState('')
  const [suggestion, setSuggestion] = useState<Cycle['suggestion'] | null>(null)
  const [news, setNews] = useState<NewsInput>({ answer: '', text: '' })
  const [risk, setRisk] = useState('')
  const [exceptionReason, setExceptionReason] = useState('')
  const [photos, setPhotos] = useState<StagedPhoto[]>([])
  const [photoError, setPhotoError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // ritocchi del 17/12/2026 (ritocco 3): conferma con un clic «Ho controllato i dati», mai un blocco
  const [askData, setAskData] = useState(false)
  const [check, setCheck] = useState<PlayCheck | null>(null)

  useEffect(() => {
    openedAt.current = Date.now()
    Promise.all([getFixtureInfo(todayFixtureId, marketKey ?? undefined), listCycles({ status: 'aperta' })]).then(
      ([f, c]) => {
        setInfo(f)
        setCycles(c.cycles)
        if (c.cycles.length === 1) setCycleId(c.cycles[0].id)
      },
      (e: unknown) => setError(e instanceof AdminHttpError ? e.message : 'Dati della partita non disponibili'),
    )
  }, [todayFixtureId, marketKey])

  useEffect(() => {
    listProgressions().then(
      (r) => setProg(r.mine && r.mine.status === 'attiva' ? r.mine : null),
      () => setProg(null),
    )
  }, [])

  // le anteprime si liberano solo alla chiusura (prima resterebbero vuote quelle ancora mostrate)
  const previews = useRef<string[]>([])
  useEffect(() => {
    previews.current = photos.map((p) => p.preview)
  }, [photos])
  useEffect(() => () => previews.current.forEach((u) => URL.revokeObjectURL(u)), [])

  const marketRow = useMemo(() => info?.markets.find((m) => m.key === market) ?? null, [info, market])
  const quotaValue = Number(quotaText.replace(',', '.'))

  useEffect(() => {
    if (!cycleId || !(quotaValue > 1)) return
    let alive = true
    const t = window.setTimeout(() => {
      getCycle(cycleId, quotaValue).then(
        (r) => alive && setSuggestion(r.cycle.suggestion ?? null),
        () => alive && setSuggestion(null),
      )
    }, 300)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [cycleId, quotaValue])

  // 07/12/2026: lo stake della progressione segue la quota presa e il calo; lo calcola il server (stesso calcolo
  // del salvataggio in progressione), così la puntata del Diario è quella della progressione
  const [previewRaw, setPreview] = useState<StakePreview | null>(null)
  const progId = prog?.id ?? null
  // vale solo per la quota scritta adesso (la risposta di una quota vecchia non si usa)
  const preview = inProg && previewRaw && quotaValue > 1 && previewRaw.quota === quotaValue.toFixed(2) ? previewRaw : null
  useEffect(() => {
    if (!inProg || progId === null || !(quotaValue > 1)) return
    let alive = true
    const t = window.setTimeout(() => {
      stakePreview(progId, quotaValue).then(
        (r) => alive && setPreview(r),
        () => alive && setPreview(null),
      )
    }, 300)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [inProg, progId, quotaValue])

  // stato del segno su Q, quota presa diversa dal tool, avvisi della testata
  useEffect(() => {
    if (!market) return
    let alive = true
    const t = window.setTimeout(() => {
      checkPlay({ today_fixture_id: todayFixtureId, market_key: market, quota: quotaValue > 1 ? quotaValue : null }).then(
        (r) => alive && setCheck(r),
        () => alive && setCheck(null),
      )
    }, 300)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [todayFixtureId, market, quotaValue])

  const shown = market ? check : null
  const sign = shown?.sign ?? null
  const exception = sign?.state === 'blocked' || sign?.state === 'out'

  // 20/12/2026: la X e la X PT entrano da sole nella progressione Segni (mai in quella del mese); la puntata la
  // fissa il tool. Anteprima dal server: dove va, con quale puntata, o perché resta sulla carta.
  const segniPlay = market === 'DRAW' || market === 'DRAW_PT'
  const [segniPv, setSegniPv] = useState<SegniPlacement | null>(null)
  const [capText, setCapText] = useState('')
  useEffect(() => {
    setSegniPv(null)
    if (!segniPlay || !(quotaValue > 1)) return
    let alive = true
    const t = window.setTimeout(() => {
      previewSegni({ todayFixtureId, marketKey: market, quota: quotaValue, exception, exceptionReason, capReason: capText }).then(
        (r) => alive && setSegniPv(r.segni),
        () => alive && setSegniPv(null),
      )
    }, 300)
    return () => {
      alive = false
      window.clearTimeout(t)
    }
  }, [segniPlay, todayFixtureId, market, quotaValue, exception, exceptionReason, capText])

  // un segno bloccato scelto si salva sulla carta (modifica 11): se poi diventa un'eccezione resta collegato
  useEffect(() => {
    if (sign?.state !== 'blocked' || !market || papered.current.has(market)) return
    papered.current.add(market)
    void savePaperPlay(todayFixtureId, market).catch(() => undefined)
  }, [sign?.state, market, todayFixtureId])

  const addPhotos = (files: FileList | null) => {
    setPhotoError(null)
    if (!files) return
    const next = [...photos]
    for (const f of Array.from(files)) {
      if (next.length >= MAX_PHOTOS) {
        setPhotoError(`Al massimo ${MAX_PHOTOS} foto per giocata`)
        break
      }
      if (!PHOTO_TYPES.includes(f.type)) {
        setPhotoError('Formato non ammesso: solo JPG, PNG o WEBP')
        continue
      }
      if (f.size > MAX_PHOTO_BYTES) {
        setPhotoError('Foto troppo grande: massimo 5 MB')
        continue
      }
      next.push({ file: f, caption: '', preview: URL.createObjectURL(f) })
    }
    setPhotos(next)
  }

  const save = async (dataConfirmed = false) => {
    if (!market) return setError('Scegli il pronostico')
    if (!(quotaValue > 1)) return setError('Scrivi la quota presa')
    if (!bookmaker.trim()) return setError('Scrivi il bookmaker della quota presa')
    const monthProg = inProg && prog && !segniPlay
    if (monthProg && !preview) return setError('Sto calcolando lo stake della progressione: riprova tra un attimo')
    const stake = segniPlay ? null : monthProg && preview ? Number(preview.stake) : stakeText ? Number(stakeText.replace(',', '.')) : null
    if (stake !== null && !(stake > 0)) return setError('Puntata non valida')
    if (!news.answer) return setError("Rispondi alla domanda «Notizia dell'ultima ora?»")
    if (news.answer !== 'no' && news.text.trim().length < NEWS_TEXT_MIN) return setError('Scrivi in una riga qual è la notizia')
    if (risk.trim().length < RISK_MIN) return setError(`Scrivi cosa potrebbe smentire questa giocata (almeno ${RISK_MIN} caratteri)`)
    if (exception && exceptionReason.trim().length < EXCEPTION_MIN) return setError(`Scrivi il motivo dell'eccezione: senza motivo non si salva (almeno ${EXCEPTION_MIN} caratteri)`)
    if (photos.some((p) => p.caption.trim().length < CAPTION_MIN)) return setError(`Ogni foto ha bisogno della didascalia (almeno ${CAPTION_MIN} caratteri)`)
    if (info?.data_verify?.flag && !dataConfirmed) {
      setError(null)
      return setAskData(true)
    }
    setAskData(false)
    const minutes = Math.max(1, Math.round((Date.now() - openedAt.current) / 60000))
    setBusy(true)
    setError(null)
    try {
      const { entry, segni } = await createEntry({
        today_fixture_id: todayFixtureId,
        market_key: market,
        quota: quotaValue,
        bookmaker: bookmaker.trim(),
        source,
        stake,
        stake_suggested: !segniPlay && cycleId && suggestion?.stake ? suggestion.stake : null,
        cycle_id: segniPlay ? null : cycleId,
        tool: { ...tool, quota_tool: quota ?? undefined },
        news: { ...news, text: news.text.trim() },
        risk_note: risk.trim(),
        exception,
        exception_reason: exception ? exceptionReason.trim() : undefined,
        minutes_spent: minutes,
        data_checked: Boolean(info?.data_verify?.flag && dataConfirmed),
        cap_reason: segniPlay && capText.trim() ? capText.trim() : undefined,
      })
      rememberBookmaker(bookmaker.trim())
      let progMsg: string | null = null
      if (monthProg && prog) {
        try {
          await addEntry(prog.id, entry.id)
          progMsg = 'in progressione'
        } catch (e) {
          toast.error(`Salvata nel Diario ma non messa in progressione: ${e instanceof AdminHttpError ? e.message : 'errore'}`)
        }
      }
      let failed = 0
      for (const p of photos) {
        try {
          await uploadEntryPhoto(entry.id, p.file, p.caption.trim())
        } catch {
          failed += 1
        }
      }
      if (failed) toast.error(`Giocata salvata, ma ${failed} foto non sono state caricate: riprova dalla giocata`)
      const segniMsg = segni
        ? segni.dest === 'segni'
          ? ` e messa nella ${segni.title}${segni.stake ? ` (${eur(segni.stake)}${segni.mode === 'carta' ? ', sulla carta' : ''})` : ''}`
          : ` sulla carta: ${segni.reason ?? ''}`
        : ''
      toast.success((exception ? 'Eccezione registrata' : 'Aggiunta al diario') + (progMsg ? ' e messa in progressione' : '') + segniMsg)
      onClose()
    } catch (e) {
      setError(e instanceof AdminHttpError ? e.message : 'Salvataggio non riuscito')
    } finally {
      setBusy(false)
    }
  }

  const fx = info?.fixture
  const already = info?.my_entries ?? []
  const groups = useMemo(() => {
    const out = new Map<string, NonNullable<FixtureInfo['markets']>>()
    for (const m of info?.markets ?? []) out.set(m.group, [...(out.get(m.group) ?? []), m])
    return [...out.entries()]
  }, [info])
  const motivationAlerts = (shown?.alerts ?? []).filter((a) => a.code !== 'ravvicinata')

  return (
    <div
      className="fixed inset-0 z-[65] flex items-start justify-center overflow-y-auto bg-slate-900/50 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="Prima di salvare"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="w-full max-w-2xl space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">{exception ? `Compra come ${sign?.coverage ? 'copertura' : 'eccezione'} · ${signLabel(sign?.label ?? '')} a ${q2(sign?.q ?? null)}` : 'Prima di salvare'}</h2>
            {fx ? (
              <p className="text-sm text-slate-600">
                {fx.home_team} – {fx.away_team} · {fx.league_name}
                {fx.kickoff ? ` · ${new Date(fx.kickoff).toLocaleString('it-IT', { timeZone: 'Europe/Rome', dateStyle: 'short', timeStyle: 'short' })}` : ''}
              </p>
            ) : (
              <p className="text-sm text-slate-500">Carico la partita…</p>
            )}
          </div>
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-200 px-2.5 py-1 text-sm text-slate-600 hover:bg-slate-50">
            Chiudi
          </button>
        </div>

        <DataCheckBox check={info?.data_verify} />
        {fx?.started ? <p className="text-sm text-rose-700">La partita è già iniziata: non si può più aggiungere.</p> : null}
        {already.length ? (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-[13px] text-amber-800">
            Già nel tuo diario per questa partita: {already.map((e) => `${e.market_label} @ ${e.quota}`).join(', ')}
          </p>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Segno</span>
            <select className={inputClass} value={market} onChange={(e) => setMarket(e.target.value)}>
              <option value="">Scegli…</option>
              {groups.map(([group, items]) => (
                <optgroup key={group} label={group}>
                  {items.map((m) => (
                    <option key={m.key} value={m.key}>
                      {signLabel(m.label)}
                      {m.quota_book ? ` · ${q2(m.quota_book)}` : ''}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-2">
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Quota presa *</span>
              <input className={inputClass} inputMode="decimal" placeholder="es. 1,85" value={quotaText} onChange={(e) => setQuotaText(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-slate-600">Bookmaker *</span>
              <input className={inputClass} list="diario-bookmakers" placeholder="es. Bet365" value={bookmaker} onChange={(e) => setBookmaker(e.target.value)} maxLength={40} />
              <datalist id="diario-bookmakers">
                {BOOKMAKERS.map((b) => (
                  <option key={b} value={b} />
                ))}
              </datalist>
            </label>
            <div className="col-span-2">
              {sign?.q ? (
                <span className="block text-[13px] text-slate-500">
                  Quota del tool <b className="tabular-nums text-slate-700">{q2(sign.q)}</b> ({quoteSourceText(sign.q_source)} delle {hhmm(sign.q_at)}, salvata a parte)
                </span>
              ) : marketRow?.quota_book || quota ? (
                <span className="block text-[13px] text-slate-500">
                  Quota del tool <b className="tabular-nums text-slate-700">{q2(marketRow?.quota_book ?? quota)}</b> (salvata a parte per il confronto)
                </span>
              ) : null}
              <OddsAge iso={fx?.odds_checked_at} />
              {shown?.quota_gap ? (
                <span className="mt-1 block rounded-md px-2 py-1 text-[13px]" style={{ color: C.warn.text, background: C.warn.bg }} role="status">
                  {shown.quota_gap.text}
                </span>
              ) : null}
            </div>
          </div>
          {segniPlay ? (
            <SegniPick pv={segniPv} quotaOk={quotaValue > 1} capText={capText} onCap={setCapText} />
          ) : (
            <ProgressionPick prog={prog} stake={preview?.stake ?? null} on={inProg} onChange={(v) => {
              setInProg(v)
              if (v) setCycleId(null)
            }} />
          )}
          {cycles.length && !segniPlay ? (
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Metodo di cassa (vecchio)</span>
            <select className={inputClass} value={cycleId ?? ''} onChange={(e) => setCycleId(e.target.value ? Number(e.target.value) : null)}>
              <option value="">Nessuna</option>
              {cycles.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} · {c.method_label} · cassa {formatEuro(c.state.bankroll)}
                </option>
              ))}
            </select>
          </label>
          ) : null}
          {segniPlay ? null : (
          <label className="block">
            <span className="text-[13px] font-medium text-slate-600">Puntata (€)</span>
            {inProg && prog ? (
              <span className={`${inputClass} block bg-slate-50 font-semibold text-slate-900`}>{preview ? eur(preview.stake) : quotaValue > 1 ? 'Calcolo…' : 'Scrivi la quota presa'}</span>
            ) : (
              <input className={inputClass} inputMode="decimal" value={stakeText} onChange={(e) => setStakeText(e.target.value)} />
            )}
            {inProg && prog ? (
              <span className="mt-1 block text-[13px] text-slate-500">
                Fissata dalla progressione secondo la quota{preview ? `: ${preview.stake_formula} (cassa disponibile ${eur(preview.reference_bank)})` : ''}.
              </span>
            ) : null}
            {cycleId && suggestion ? (
              <span className="mt-1 block text-[13px] text-slate-600">
                {suggestion.stake ? (
                  <>
                    Il metodo dice <strong>{formatEuro(suggestion.stake)}</strong>{' '}
                    <button type="button" className="font-semibold text-indigo-700 underline" onClick={() => setStakeText(String(suggestion.stake))}>
                      usa
                    </button>
                  </>
                ) : (
                  suggestion.reason
                )}
                {suggestion.warning ? <span className="block text-amber-700">{suggestion.warning}</span> : null}
                {suggestion.note ? <span className="block text-slate-500">{suggestion.note}</span> : null}
              </span>
            ) : null}
          </label>
          )}
        </div>

        {shown ? <SignStateBox check={shown} reason={exceptionReason} onReason={setExceptionReason} /> : null}

        <NewsQuestion todayFixtureId={todayFixtureId} marketKey={market || null} value={news} onChange={setNews} />

        <section className="space-y-2 rounded-xl border border-slate-200 p-3">
          <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">Prima di salvare</p>
          {motivationAlerts.length ? (
            <div className="space-y-0.5">
              {motivationAlerts.map((x) => (
                <p key={x.code} className="rounded-md px-2 py-0.5 text-[12px]" style={{ color: C.warn.text, background: C.warn.bg }}>
                  {x.text}
                </p>
              ))}
            </div>
          ) : null}
          <label className="block">
            <span className="text-[13px] font-semibold text-slate-800">Cosa potrebbe smentire questa giocata?</span>{' '}
            <span className="text-[12px] text-slate-400">(obbligatorio, una frase)</span>
            <textarea
              className={`${inputClass} min-h-[64px]`}
              placeholder="es. «Il Catanzaro ha giocato 4 gare su 5 contro avversarie più forti: il pari può essere meno probabile di quanto dice la forma»"
              value={risk}
              onChange={(e) => setRisk(e.target.value)}
            />
          </label>
          <div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 px-3 py-1.5 text-[13px] font-medium text-slate-700 hover:bg-slate-50">
              Allega foto (facoltativo)
              <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" onChange={(e) => addPhotos(e.target.files)} />
            </label>
            <p className="mt-1 text-[12px] text-slate-400">Niente foto con nomi, saldo o dati del conto: ritaglia prima di caricare.</p>
            {photoError ? <p className="mt-1 text-[13px] text-rose-700">{photoError}</p> : null}
            {photos.length ? (
              <div className="mt-2 space-y-2">
                {photos.map((p, i) => (
                  <div key={p.preview} className="flex items-center gap-2">
                    <img src={p.preview} alt="" className="h-12 w-12 rounded object-cover" />
                    <input
                      className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
                      placeholder="didascalia (es. formazione ufficiale)"
                      value={p.caption}
                      maxLength={200}
                      onChange={(e) => setPhotos((xs) => xs.map((x, j) => (j === i ? { ...x, caption: e.target.value } : x)))}
                    />
                    <button type="button" className="text-[13px] text-slate-500 underline" onClick={() => {
                        URL.revokeObjectURL(p.preview)
                        setPhotos((xs) => xs.filter((_, j) => j !== i))
                      }}
                    >
                      togli
                    </button>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </section>

        {(shown?.advice ?? []).map((t) => (
          <p key={t} className="rounded-xl px-3 py-2 text-[13px]" style={{ color: C.warn.text, background: C.warn.bg }} role="status">
            {t}. È solo un consiglio: la giocata resta normale.
          </p>
        ))}
        {error ? <p className="text-sm text-rose-700">{error}</p> : null}
        {askData ? (
          <section className="rounded-xl border-2 border-slate-800 p-3" role="alertdialog" aria-label="Questa gara ha dati da verificare" data-testid="conferma-dati">
            <p className="text-[14px] font-semibold text-slate-900">
              Salva giocata · {signLabel(info?.markets.find((m) => m.key === market)?.label ?? market)} a {quotaValue > 1 ? q2(quotaValue) : 'n.d.'}
            </p>
            <p className="mt-1 text-[13px] text-slate-700">Questa gara ha dati da verificare: {(info?.data_verify?.reasons ?? []).join(' · ')}.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={() => void save(true)} disabled={busy} className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
                {busy ? 'Salvo…' : 'Ho controllato i dati'}
              </button>
              <button type="button" onClick={() => setAskData(false)} disabled={busy} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                Annulla
              </button>
            </div>
          </section>
        ) : null}
        <div className={`flex justify-end gap-2 ${askData ? 'hidden' : ''}`}>
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50" disabled={busy}>
            Annulla
          </button>
          <button
            type="button"
            onClick={() => void save()}
            disabled={busy || !info || fx?.started}
            className={`rounded-lg px-4 py-2 text-sm font-semibold text-white disabled:opacity-60 ${exception ? 'bg-red-700 hover:bg-red-800' : 'bg-slate-900 hover:bg-slate-800'}`}
          >
            {busy ? 'Salvo…' : exception ? 'Salva eccezione' : 'Salva nel diario'}
          </button>
        </div>
      </div>
    </div>
  )
}

/** Stato del segno scelto (modifiche 3 e 4): giocabile, da verificare, oppure fuori regola con il motivo da scrivere. */
function SignStateBox({ check, reason, onReason }: { check: PlayCheck; reason: string; onReason: (v: string) => void }) {
  const s = check.sign
  const extra = (
    <>
      {check.goal_alert && check.goal_form ? (
        <p className="rounded-xl px-3 py-2 text-[13px]" style={{ color: C.warn.text, background: C.warn.bg }} role="status">
          Avviso Under: {check.goal_form.goals} gol in {check.goal_form.games} gare ({String(check.goal_form.avg).replace('.', ',')} a partita). È solo un avviso.
        </p>
      ) : null}
      {check.editable === false && check.not_editable_reason ? (
        <p className="rounded-xl bg-amber-50 px-3 py-2 text-[13px] text-amber-800">{check.not_editable_reason}: nella Tabella del Diario questa partita non si aggiunge.</p>
      ) : null}
    </>
  )
  if (!s) return extra
  if (s.state === 'blocked' || s.state === 'out') {
    return (
      <div className="space-y-2">
        <div className="space-y-2 rounded-xl border-2 border-red-700 p-3" role="alert">
          <p className="font-semibold" style={{ color: C.loss.text }}>
            {s.state === 'out' ? 'Fuori fascia' : 'Bloccato'}: si compra solo come {s.coverage ? 'copertura' : 'eccezione'}
          </p>
          {s.coverage ? (
            <p className="text-[13px] font-semibold" style={{ color: C.win.text }}>
              {s.coverage.text}: nel Report va tra le coperture, non tra le eccezioni
            </p>
          ) : null}
          <p className="text-[13px] text-slate-700">
            {s.state === 'out' ? 'Fuori fascia per' : 'Bloccato da'}:{' '}
            {s.reasons.map((r) => (
              <span key={r.code} className="mr-1 inline-block rounded-md px-1.5 py-0.5 text-[12px] font-medium" style={{ color: C.loss.text, background: C.loss.bg }}>
                {r.text}
              </span>
            ))}
          </p>
          <label className="block">
            <span className="text-[13px] font-semibold text-slate-800">Motivo dell'eccezione *</span> <span className="text-[12px] text-slate-400">(obbligatorio: senza motivo non si salva)</span>
            <textarea
              className="mt-1 min-h-[56px] w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="es. «formazione ufficiale con 3 attaccanti titolari, uscita dopo la lettura del mattino»"
              value={reason}
              onChange={(e) => onReason(e.target.value)}
            />
          </label>
          <p className="text-[12px] text-slate-500">
            Sarà contata a parte, nelle «eccezioni» (una riga per ogni motivo di blocco), mai «dentro le regole». Dopo la gara, nella revisione: «Il
            motivo ha retto?» sì · no · in parte, con una nota.
          </p>
          {check.exceptions_so_far && check.exceptions_so_far.settled ? (
            <p className="text-[13px] font-medium" style={{ color: check.exceptions_so_far.units < 0 ? C.loss.text : C.win.text }}>
              Eccezioni finora: {check.exceptions_so_far.won} vinte su {check.exceptions_so_far.settled}, {unitsText(check.exceptions_so_far.units)}
              {check.exceptions_so_far.roi_pct != null ? `, ROI ${pctText(check.exceptions_so_far.roi_pct)}` : ''}
            </p>
          ) : null}
        </div>
        {extra}
      </div>
    )
  }
  return (
    <div className="space-y-1.5">
      {s.state === 'check' ? (
        <p className="rounded-xl px-3 py-2 text-sm" style={{ color: C.warn.text, background: C.warn.bg }}>
          Da verificare: {s.reasons[0]?.text ?? 'controlla il modello'}. Si può salvare.
        </p>
      ) : (
        <p className="rounded-xl px-3 py-2 text-sm" style={{ color: C.win.text, background: C.win.bg }}>
          Giocabile: quota nella fascia e nessuna regola di blocco.
        </p>
      )}
      {s.notes.map((n) => (
        <p key={n.code} className="text-[12px]" style={{ color: C.warn.text }}>
          avviso · {n.text}
        </p>
      ))}
      {extra}
    </div>
  )
}

function unitsText(u: number): string {
  const t = Math.abs(u).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${u > 0 ? '+' : u < 0 ? '−' : ''}${t} u`
}

function pctText(v: number): string {
  const t = Math.abs(v).toLocaleString('it-IT', { maximumFractionDigits: 0 })
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${t}%`
}

/** X e X PT (20/12/2026): niente «Metti in progressione»; entrano da sole nella progressione Segni dell'analista
 *  (che nasce alla prima con cassa 1.000 €) o restano sulla carta con il motivo. La sesta X del giorno di chi ha un
 *  tetto entra solo come eccezione, con il motivo scritto qui. */
function SegniPick({ pv, quotaOk, capText, onCap }: { pv: SegniPlacement | null; quotaOk: boolean; capText: string; onCap: (v: string) => void }) {
  let text: string
  let tone: { text: string; bg: string } = C.even
  if (!quotaOk) text = 'Scrivi la quota presa: la puntata la calcola la progressione Segni.'
  else if (!pv) text = 'Calcolo…'
  else if (pv.dest === 'segni') {
    text = `Entra da sola nella ${pv.title}: puntata ${pv.stake ? eur(pv.stake) : 'n.d.'}${pv.mode === 'carta' ? ' sulla carta' : ' con soldi veri'}${pv.opened ? '. La progressione si apre adesso, con cassa 1.000 €' : ''}.`
  } else {
    tone = C.warn
    text = `Resta sulla carta, fuori da tutte le progressioni: ${pv.reason ?? ''}.`
  }
  return (
    <div className="block" data-testid="segni-pick">
      <span className="text-[13px] font-medium text-slate-600">Progressione</span>
      <p className="mt-1 rounded-lg px-3 py-2 text-[13px]" style={{ color: tone.text, background: tone.bg }} role="status">
        {text}
      </p>
      {pv?.needs_cap_reason || capText ? (
        <label className="mt-1.5 block">
          <span className="text-[13px] font-medium text-slate-600">Motivo dell'eccezione (oltre il tetto di giocate del giorno)</span>
          <input
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none"
            value={capText}
            maxLength={200}
            onChange={(e) => onCap(e.target.value)}
            placeholder="es. gara da non perdere"
          />
        </label>
      ) : null}
    </div>
  )
}

/** Scelta «Metti in progressione» (07/12/2026): la giocata salvata entra subito nella progressione di chi la salva;
 *  la puntata la fissa la progressione (percentuale della cassa del mattino). I controlli veri li rifà il server. */
function ProgressionPick({ prog, stake: stakeAtQuota, on, onChange }: { prog: ProgSummary | null; stake: string | null; on: boolean; onChange: (v: boolean) => void }) {
  if (!prog) {
    return (
      <div className="block">
        <span className="text-[13px] font-medium text-slate-600">Progressione</span>
        <p className="mt-1 rounded-lg border border-dashed border-slate-300 px-3 py-2 text-[13px] text-slate-500">Non hai una progressione attiva: la giocata va solo nel Diario.</p>
      </div>
    )
  }
  // 07/12/2026: lo stake segue la quota; finché la quota non c'è si mostra quello a 1,40
  const stake = stakeAtQuota ?? prog.next_stake
  const over = Number(prog.exposure) + Number(stake) > Number(prog.exposure_cap)
  return (
    <div className="block">
      <span className="text-[13px] font-medium text-slate-600">Progressione</span>
      <label
        className={`mt-1 flex cursor-pointer items-start gap-2.5 rounded-lg border px-3 py-2 ${on ? 'border-brand bg-brand-tint' : 'border-slate-300'}`}
        data-testid="metti-in-progressione"
      >
        <input type="checkbox" className="mt-0.5 h-4 w-4 accent-[var(--c-brand)]" checked={on} onChange={(e) => onChange(e.target.checked)} />
        <span className="min-w-0 text-[13px] leading-5">
          <b className="text-slate-900">Metti in progressione</b>
          <span className="block text-slate-500">
            cassa {eur(prog.bank_now)} · puntata {eur(stake)}{stakeAtQuota ? '' : ' a quota 1,40'} · esposizione {eur(prog.exposure)} su {eur(prog.exposure_cap)}
          </span>
          {on && over ? <span className="block text-amber-700">Supera il tetto di esposizione: la progressione la rifiuterà (resta nel Diario).</span> : null}
        </span>
      </label>
    </div>
  )
}
