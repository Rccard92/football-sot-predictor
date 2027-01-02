/** «Crea doppia» (Word di Giovanni del 01/01/2027): una finestra sola, aperta da Progressioni, Tabella, scheda della
 *  gara e Giocate. Le gambe sono giocate già salvate nel Diario; puntata, controlli e avvisi li calcola il server. */

import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { toast } from 'sonner'
import { comboDraft, useComboDraft, type ComboLeg } from '../../lib/comboDraft'
import {
  addCombo,
  checkCombo,
  eur,
  getComboOptions,
  listProgressions,
  quotaText,
  type ComboCheck,
  type ComboOption,
  type ComboOptions,
  type ProgList,
  type ProgSummary,
} from '../../lib/progressionApi'
import { AdviceBox } from '../analyst/AdviceBox'
import { JournalDialog } from '../analyst/AddToJournalButton'
import { WarnList } from './Doppie'
import { BankLines, CheckList, StakeBoxes } from './GiocateProgression'
import { T, comma } from './progressionTexts'
import { btnGhost, btnPrimary, Sheet } from './ui'

const errText = (e: unknown) => (e instanceof Error ? e.message : 'Errore')
const field =
  'mt-1 min-h-11 w-full rounded-xl border border-line bg-surface px-3 text-[16px] text-ink focus:outline-none focus:ring-2 focus:ring-brand disabled:opacity-60 sm:text-[14px]'

function when(iso: string | null): string {
  if (!iso) return 'ora n.d.'
  return new Date(iso).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Rome' }).replace(',', '')
}

const game = (o: { home_team: string; away_team: string }) => `${o.home_team} – ${o.away_team}`
const legOf = (progressionId: number, o: ComboOption): ComboLeg => ({
  progressionId,
  entryId: o.entry_id,
  game: game(o),
  sign: `${comma(o.market_label)} a ${quotaText(o.quota)}`,
})

/** Le progressioni su cui chi guarda può creare una doppia: la sua, o tutte quelle attive per l'amministratore. */
function usable(r: ProgList): ProgSummary[] {
  const all = r.is_admin && r.admin ? r.admin.progressions : r.mine ? [r.mine] : []
  return all.filter((p) => p.status === 'attiva')
}

/** Barra e finestra della doppia: una volta sola nella pagina. */
export function ComboHost() {
  const { legs, open } = useComboDraft()
  return (
    <>
      <ComboBar legs={legs} />
      {open ? <CreaDoppiaSheet /> : null}
    </>
  )
}

/** Barra in basso finché ci sono gare scelte per la doppia. */
function ComboBar({ legs }: { legs: ComboLeg[] }) {
  if (!legs.length) return null
  return (
    <div className="sticky bottom-3 z-40 rounded-2xl border border-brand/40 bg-surface p-2.5 shadow-lift sm:p-3" data-testid="barra-doppia">
      <div className="flex items-center justify-between gap-2 sm:gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-[13px] font-semibold text-brand">{legs.length === 1 ? T.comboBarOne : T.comboBarTwo}</p>
          {legs.map((l) => (
            <p key={l.entryId} className="truncate text-[13px] text-ink sm:text-[14px]">
              {l.game} <span className="text-muted">· {l.sign}</span>
            </p>
          ))}
        </div>
        <div className="flex shrink-0 gap-1.5 sm:gap-2">
          <button type="button" className={`${btnGhost} !px-3`} aria-label="Annulla la doppia" onClick={comboDraft.clear}>
            <span className="sm:hidden">×</span>
            <span className="hidden sm:inline">{T.cancel}</span>
          </button>
          <button type="button" className={btnPrimary} onClick={() => comboDraft.openSheet()}>
            {T.comboCreate}
          </button>
        </div>
      </div>
    </div>
  )
}

function CreaDoppiaSheet() {
  const draft = useComboDraft()
  const { search, pathname } = useLocation()
  const [progs, setProgs] = useState<ProgSummary[] | null>(null)
  const [isAdmin, setIsAdmin] = useState(false)
  const [mineId, setMineId] = useState<number | null>(null)
  const [opts, setOpts] = useState<ComboOptions | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [chk, setChk] = useState<{ key: string; data: ComboCheck } | null>(null)
  const [chkError, setChkError] = useState<{ key: string; text: string } | null>(null)
  const [quota, setQuota] = useState<string | null>(null)
  const [book, setBook] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    listProgressions().then(
      (r) => {
        setProgs(usable(r))
        setIsAdmin(r.is_admin)
        setMineId(r.mine?.id ?? null)
      },
      (e: unknown) => setError(errText(e)),
    )
  }, [])

  const wanted = draft.legs[0]?.progressionId ?? draft.progressionId ?? mineId
  const pid = progs?.find((p) => p.id === wanted)?.id ?? progs?.[0]?.id ?? null
  useEffect(() => {
    if (pid === null) return
    let alive = true
    getComboOptions(pid).then(
      (r) => {
        if (!alive) return
        setOpts(r)
        setError(null)
        // una gara nel frattempo iniziata o già messa in un'altra doppia non si può più scegliere
        const ids = new Set(r.options.map((o) => o.entry_id))
        const kept = comboDraft.get().legs.filter((l) => l.progressionId === pid && ids.has(l.entryId))
        if (kept.length !== comboDraft.get().legs.length) {
          comboDraft.setLegs(kept)
          toast.error('Una gara scelta non si può più usare: è iniziata o sta già in un’altra doppia')
        }
      },
      (e: unknown) => alive && setError(errText(e)),
    )
    return () => {
      alive = false
    }
  }, [pid])

  const ready = opts && opts.progression_id === pid ? opts : null
  const ids = draft.legs.map((l) => l.entryId)
  const both = ids.length === 2 && ready !== null
  const pairKey = `${pid}|${ids.join('-')}`
  const key = `${pairKey}|${quota ?? ''}`
  useEffect(() => {
    if (!both || pid === null) return
    let alive = true
    // mentre si scrive la quota si aspetta mezzo secondo: una richiesta sola, non una per tasto
    const t = window.setTimeout(
      () =>
        checkCombo(pid, ids, quota).then(
          (data) => {
            if (!alive) return
            setChk({ key, data })
            setChkError(null)
          },
          (e: unknown) => alive && setChkError({ key, text: errText(e) }),
        ),
      quota === null ? 0 : 500,
    )
    return () => {
      alive = false
      window.clearTimeout(t)
    }
    // ids è dentro key
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [both, key])

  const shown = both && chk?.key.startsWith(`${pairKey}|`) ? chk.data : null
  const fresh = shown !== null && chk?.key === key
  const problem = both && chkError?.key === key ? chkError.text : null
  const bookText = book ?? shown?.bookmaker ?? ''

  const choose = (index: 0 | 1, id: number) => {
    const o = ready?.options.find((x) => x.entry_id === id)
    const next = [draft.legs[0], draft.legs[1]]
    next[index] = o && pid !== null ? legOf(pid, o) : (undefined as unknown as ComboLeg)
    setQuota(null)
    setBook(null)
    comboDraft.setLegs(next.filter(Boolean))
  }

  const save = async () => {
    if (pid === null) return
    setBusy(true)
    try {
      const { added } = await addCombo(pid, ids, quota, bookText.trim())
      toast.success(`Doppia salvata: ${eur(added.stake)} a quota ${quotaText(added.quota)}`)
      comboDraft.done()
    } catch (e) {
      setChkError({ key, text: errText(e) })
      setBusy(false)
    }
  }

  const inTable = pathname.startsWith('/diario-analisi') && !/scheda=(giocate|progressioni|report|regole)/.test(search)
  return (
    <Sheet
      title={T.comboTitle}
      onClose={comboDraft.closeSheet}
      footer={
        <>
          <button type="button" className={`${btnPrimary} flex-1`} disabled={!fresh || !shown?.ok || busy || !!problem || !bookText.trim()} onClick={() => void save()}>
            {busy ? 'Salvo…' : T.comboSave}
          </button>
          <button type="button" className={btnGhost} onClick={comboDraft.closeSheet}>
            {T.close}
          </button>
        </>
      }
    >
      {error ? <p className="mt-2 text-[14px] text-loss">{error}</p> : null}
      {progs && !progs.length ? <p className="mt-2 text-[14px] text-muted">Nessuna progressione attiva: la doppia si crea su una progressione aperta.</p> : null}
      {!progs && !error ? <p className="mt-2 text-[14px] text-muted">Carico le giocate…</p> : null}
      {progs && progs.length > 0 && (isAdmin || progs.length > 1) ? (
        <label className="mt-3 block">
          <span className="text-[13px] font-medium text-ink">Analista</span>
          <select
            className={field}
            value={pid ?? ''}
            onChange={(e) => {
              setQuota(null)
              setBook(null)
              comboDraft.openSheet(Number(e.target.value))
            }}
          >
            {progs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.user_name ?? `Analista ${p.user_id}`}
              </option>
            ))}
          </select>
        </label>
      ) : null}

      {ready ? (
        <>
          {ready.blocked ? <p className="mt-3 rounded-2xl bg-loss-bg px-3 py-2.5 text-[14px] text-loss">{ready.blocked}.</p> : null}
          {([0, 1] as const).map((i) => (
            <LegPick
              key={i}
              index={i}
              options={ready.options}
              value={draft.legs[i]?.entryId ?? null}
              other={draft.legs[i === 0 ? 1 : 0]?.entryId ?? null}
              disabled={i === 1 && !draft.legs[0]}
              check={shown}
              onChoose={(id) => choose(i, id)}
            />
          ))}
          <p className="mt-2 text-[13px] text-muted">
            {ready.options.length < 2 ? 'Servono due giocate salvate nel Diario su gare diverse, non ancora iniziate. ' : 'Ti serve un’altra gara? '}
            {inTable ? (
              <button type="button" className="font-semibold text-brand underline" onClick={comboDraft.closeSheet}>
                Sceglila dalla Tabella
              </button>
            ) : (
              <Link to="/diario-analisi?scheda=tabella" className="font-semibold text-brand underline" onClick={comboDraft.closeSheet}>
                Sceglila dalla Tabella
              </Link>
            )}{' '}
            con «{T.comboPick}»: la prima gamba resta scelta.
          </p>
        </>
      ) : null}

      {shown ? (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <label className="block">
              <span className="text-[13px] font-medium text-ink">{T.comboQuota}</span>
              <input className={`${field} font-semibold tabular-nums`} inputMode="decimal" value={quota ?? quotaText(shown.quota_product)} onChange={(e) => setQuota(e.target.value)} />
            </label>
            <label className="block">
              <span className="text-[13px] font-medium text-ink">Book *</span>
              <input className={field} placeholder="es. Bet365" maxLength={40} value={bookText} onChange={(e) => setBook(e.target.value)} />
            </label>
          </div>
          <p className="mt-1 text-[13px] text-muted">
            {T.comboQuotaHint(quotaText(shown.quota_product))}
            {!shown.bookmaker ? ' Le due giocate hanno book diversi: scrivi dove giochi la doppia.' : ''}
          </p>
          <div className={fresh ? '' : 'opacity-50'}>
            <StakeBoxes chk={shown} />
            {/* «già giocata da…» sta nei consigli di ogni gamba */}
            <WarnList items={(shown.warnings ?? []).filter((w) => w.key !== 'shared')} className="mt-3" />
            <CheckList checks={shown.checks} blocked={shown.blocked} />
            <BankLines chk={shown} />
          </div>
          <p className="mt-2 text-[13px] text-muted">{T.comboNote}</p>
        </>
      ) : both && !problem ? (
        <p className="mt-3 text-[14px] text-muted">Calcolo la puntata…</p>
      ) : null}
      {problem ? <p className="mt-2 text-[14px] text-loss">{problem}</p> : null}
    </Sheet>
  )
}

function LegPick({
  index,
  options,
  value,
  other,
  disabled,
  check,
  onChoose,
}: {
  index: 0 | 1
  options: ComboOption[]
  value: number | null
  other: number | null
  disabled: boolean
  check: ComboCheck | null
  onChoose: (id: number) => void
}) {
  const otherMatch = options.find((o) => o.entry_id === other)?.match
  const groups = useMemo(
    () =>
      [
        ['Non ancora in progressione', options.filter((o) => !o.in_progression)],
        ['Già in progressione da singola', options.filter((o) => o.in_progression)],
      ] as [string, ComboOption[]][],
    [options],
  )
  const leg = check?.legs.find((l) => l.entry_id === value)
  return (
    <div className="mt-3">
      <label className="block">
        <span className="text-[13px] font-medium text-ink">Gamba {index + 1}</span>
        <select className={field} value={value ?? ''} disabled={disabled || !options.length} onChange={(e) => onChoose(Number(e.target.value))}>
          <option value="">{options.length ? 'Scegli una giocata salvata…' : 'Nessuna giocata da scegliere'}</option>
          {groups.map(([label, list]) =>
            list.length ? (
              <optgroup key={label} label={label}>
                {list.map((o) => (
                  <option key={o.entry_id} value={o.entry_id} disabled={o.match === otherMatch}>
                    {game(o)} · {comma(o.market_label)} a {quotaText(o.quota)} · {when(o.kickoff)}
                  </option>
                ))}
              </optgroup>
            ) : null,
          )}
        </select>
      </label>
      {leg ? (
        <div className="mt-2">
          {leg.advice && (leg.advice.items.length || leg.advice.probability) ? (
            <AdviceBox advice={leg.advice} title={`Consigli del tool · gamba ${index + 1}`} />
          ) : (
            <p className="text-[13px] text-muted">Consigli del tool: nessun avviso su questa gara.</p>
          )}
        </div>
      ) : null}
    </div>
  )
}

/** «Aggiungi a doppia» in Tabella e nella scheda della gara. La gamba è una giocata del Diario: se per questa gara ce
 *  n'è già una salvata si usa quella, altrimenti si apre il salvataggio e poi entra nella doppia. */
export function AddToComboButton({ todayFixtureId, marketKey, canSave, className }: { todayFixtureId: number; marketKey?: string | null; canSave: boolean; className?: string }) {
  const [busy, setBusy] = useState(false)
  const [saving, setSaving] = useState(false)
  const take = (leg: ComboLeg) => {
    comboDraft.add(leg)
    comboDraft.openSheet()
  }
  const start = async () => {
    setBusy(true)
    try {
      const r = await listProgressions()
      const list = usable(r)
      const mine = list.find((p) => p.id === r.mine?.id)
      if (!list.length) {
        toast.error('Nessuna progressione attiva: la doppia si crea su una progressione aperta')
        return
      }
      for (const p of mine ? [mine] : list) {
        const here = (await getComboOptions(p.id)).options.filter((o) => o.today_fixture_id === todayFixtureId)
        const found = marketKey ? here.find((o) => o.market_key === marketKey) : here[0]
        if (found) return take(legOf(p.id, found))
      }
      if (mine && canSave) return setSaving(true)
      toast.error(mine ? 'Questa gara non si può salvare nel Diario' : 'Nessun analista ha una giocata salvata su questa gara: la gamba parte da una giocata del Diario')
    } catch (e) {
      toast.error(errText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <button
        type="button"
        disabled={busy}
        onClick={() => void start()}
        data-testid="aggiungi-a-doppia"
        className={className ?? 'rounded-lg border border-brand/50 bg-surface px-3 py-1.5 text-[13px] font-semibold text-brand hover:bg-brand-tint disabled:opacity-60'}
      >
        {busy ? 'Un attimo…' : T.comboPick}
      </button>
      {saving ? (
        <JournalDialog
          todayFixtureId={todayFixtureId}
          source="tabella"
          marketKey={marketKey ?? null}
          onClose={() => setSaving(false)}
          onSavedForCombo={(entry, progressionId) =>
            take({ progressionId, entryId: entry.id, game: game(entry), sign: `${comma(entry.market_label)} a ${quotaText(String(entry.quota))}` })
          }
        />
      ) : null}
    </>
  )
}
