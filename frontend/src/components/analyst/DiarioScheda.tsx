import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useComboDraft } from '../../lib/comboDraft'
import { WeatherIcon } from './WeatherIcon'
import type {
  DataCheck,
  DiffLevel,
  EvaluatedSign,
  MatchTableRow,
  RowEvaluation,
  SignState,
  Storico,
  TableBlock,
  TableCards,
  TableGame,
  TableOutcome,
  TeamSchedule,
  TeamSquad,
} from '../../lib/analystJournalApi'
import {
  BALANCE_HELP,
  C,
  CLASS_STYLE,
  MATCH_TYPE_HELP,
  matchTypeTitle,
  boxName,
  OUTCOME_FILL,
  balanceDisagree,
  calendarSummary,
  ddmm,
  dec1,
  hhmm,
  moveRows,
  moveSummary,
  pct0,
  q2,
  readTime,
  saveButtonFor,
  signLabel,
  signedPct,
  starters,
} from './diarioFormat'

/** Scheda della partita del Diario (capitolato di Giovanni del 24/11/2026, modifiche 1-17).
 *  Regole generali: nessun dato si toglie (si sposta, si unisce o si chiude), dato non noto = «n.d.» mai 0,
 *  accanto a ogni dato che cambia nel tempo l'ora della lettura, virgola decimale, un colore per significato. */

function Pill({ style, children, title }: { style: { color: string; background: string; borderColor?: string }; children: ReactNode; title?: string }) {
  return (
    <span
      className="inline-flex items-center whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[12px] font-medium"
      style={{ color: style.color, background: style.background, borderColor: style.borderColor ?? 'transparent' }}
      title={title}
    >
      {children}
    </span>
  )
}

const WARN_PILL = { color: C.warn.text, background: C.warn.bg, borderColor: 'var(--color-amber-300)' }

export function ClassPill({ cls, children, title }: { cls: string | null | undefined; children: ReactNode; title?: string }) {
  if (!cls) return null
  return (
    <Pill style={CLASS_STYLE[cls] ?? CLASS_STYLE.Transizione} title={title}>
      {children}
    </Pill>
  )
}

// --- testata (modifiche 15, 16, 17) -----------------------------------------------------------------

const SAVE_TONE = {
  off: 'cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400',
  blue: 'border-brand bg-brand text-white hover:bg-brand-strong',
  red: 'border-red-300 bg-red-50 text-red-700 hover:bg-red-100',
}

export function SaveButton({ sign, disabledReason, onClick }: { sign: EvaluatedSign | null; disabledReason?: string | null; onClick: () => void }) {
  const b = saveButtonFor(sign)
  const off = b.tone === 'off' || Boolean(disabledReason)
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={off}
      title={disabledReason ?? undefined}
      data-testid="salva-giocata"
      className={`rounded-lg border px-3 py-1.5 text-[13px] font-semibold ${disabledReason ? SAVE_TONE.off : SAVE_TONE[b.tone]}`}
    >
      <span className="hidden sm:inline">{b.text}</span>
      <span className="sm:hidden">{b.short}</span>
    </button>
  )
}

/** Barra che sale dal fondo quando si sceglie un segno (07/12/2026): si salva senza risalire alla testata.
 * Resta attaccata in basso mentre si scorre la scheda; colori del tema (Campo/Notte), rossa per le eccezioni. */
export function StickySave({ sign, onSave, onClear, combo }: { sign: EvaluatedSign; onSave: () => void; onClear: () => void; combo?: ReactNode }) {
  const b = saveButtonFor(sign)
  const exc = b.tone === 'red'
  // con una doppia in preparazione la sua barra occupa il fondo della pagina: questa le sta sopra
  const comboOpen = useComboDraft().legs.length > 0
  return (
    <div className={`${comboOpen ? 'bottom-3 lg:bottom-28' : 'bottom-3'} pointer-events-none sticky z-30 flex justify-center px-1 pt-2`} data-testid="salva-giocata-barra">
      <div
        key={sign.key}
        className={`pointer-events-auto flex w-full max-w-md flex-wrap items-center gap-2 rounded-2xl border p-1.5 pl-3 shadow-[0_10px_30px_-8px_rgba(0,0,0,0.45)] backdrop-blur motion-safe:animate-[ck-rise_.35s_cubic-bezier(0.2,0.8,0.2,1)_both] ${
          exc ? 'border-loss/40 bg-loss-bg/95' : 'border-brand/40 bg-surface/95'
        }`}
      >
        <div className="min-w-0 flex-1">
          <p className="text-[11px] uppercase tracking-wide text-muted">{exc ? 'Eccezione scelta' : 'Segno scelto'}</p>
          <p className={`truncate text-[14px] font-semibold ${exc ? 'text-loss' : 'text-ink'}`}>
            {signLabel(sign.label)} <span className="font-normal text-muted">a</span> {q2(sign.q)}
          </p>
        </div>
        <button
          type="button"
          onClick={onClear}
          aria-label="Togli la scelta"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-[18px] text-muted hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
        >
          ×
        </button>
        <button
          type="button"
          onClick={onSave}
          data-testid="salva-giocata-sticky"
          className={`shrink-0 rounded-xl px-4 py-2.5 text-[14px] font-semibold text-white shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 ${
            exc ? 'bg-loss hover:opacity-90 focus-visible:ring-loss' : 'bg-brand hover:bg-brand-strong focus-visible:ring-brand'
          }`}
        >
          {exc ? '🔒 Compra' : '+ Salva giocata'}
        </button>
        {combo ? <div className="basis-full pb-1 pr-1.5">{combo}</div> : null}
      </div>
    </div>
  )
}

export function HeaderTypeLine({ row }: { row: MatchTableRow }) {
  const main = ['HOME', 'DRAW', 'AWAY'].map((k) => row.quotes.find((q) => q.key === k)?.quota ?? null)
  const idx = row.balance?.index
  return (
    <>
      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px]">
        <span className="uppercase tracking-wide text-slate-400">Tipo partita (quote Bet365)</span>
        {row.match_type ? (
          <ClassPill cls={row.match_type} title={matchTypeTitle(row.match_type, MATCH_TYPE_HELP)}>
            {row.match_type}
          </ClassPill>
        ) : (
          // correttivi del 04/12/2026 (prompt 7): ogni gara ha un tipo; se nessuna regola lo assegna, il motivo
          <>
            <ClassPill cls="Transizione" title={MATCH_TYPE_HELP}>
              Non classificata
            </ClassPill>
            {row.match_type_reason ? <span className="text-slate-500">{row.match_type_reason}</span> : null}
          </>
        )}
        <span className="tabular-nums text-slate-400">{main.map((v) => q2(v)).join(' · ')}</span>
        <span className="text-slate-300">|</span>
        <span className="uppercase tracking-wide text-slate-400">Equilibrio Cecchino</span>
        {row.balance?.class ? (
          <ClassPill cls={row.balance.class} title={BALANCE_HELP}>
            {row.balance.class}
            {idx != null ? ` · ${Math.round(idx)}` : ''}
          </ClassPill>
        ) : (
          <span className="text-slate-400">n.d.</span>
        )}
        {idx != null ? <span className="text-slate-400">su 100</span> : null}
      </div>
      {balanceDisagree(row.match_type, row.balance?.class) ? (
        <p className="mt-1 rounded-md px-2 py-1 text-[12px]" style={{ color: C.warn.text, background: C.warn.bg }}>
          Quote e Cecchino non concordano sull&apos;equilibrio della gara.
        </p>
      ) : null}
    </>
  )
}

/** Fase del campionato nell'elenco (05/12/2026, correttivi prompt 1, 2 e 10): fine campionato o «giornata X di Y»,
 *  pausa invernale e turnover per coppa entro 4 giorni. */
export function PhaseLine({ row, round }: { row: MatchTableRow; round: string | null }) {
  const end = row.season_end
  const brk = row.remaining?.home?.break_until ?? row.remaining?.away?.break_until
  const tv = row.turnover
  if (!end && !round && !brk && !tv) return null
  return (
    <span className="mt-1 flex flex-wrap items-center gap-1.5 text-[12px]" data-testid="fase-campionato">
      {end ? (
        <Pill style={END_PILL} title={end.text}>
          {end.label}
        </Pill>
      ) : round ? (
        <span className="rounded bg-slate-100 px-1.5 text-slate-600">{round}</span>
      ) : null}
      {brk ? <span className="text-slate-500">pausa invernale</span> : null}
      {tv ? (
        <Pill style={WARN_PILL} title={tv.text}>
          {tv.label}
        </Pill>
      ) : null}
    </span>
  )
}

const END_PILL = { color: 'var(--color-red-800)', background: 'var(--color-red-50)', borderColor: 'var(--color-red-300)' }

export function HeaderAlerts({ row }: { row: MatchTableRow }) {
  const close = row.close_games
  const end = row.season_end
  const tv = row.turnover
  if (!close && !end && !tv) return null
  return (
    <div className="mt-1.5 space-y-1 text-[12px] text-slate-700">
      {tv ? (
        <p>
          <Pill style={WARN_PILL}>{tv.label}</Pill> <span>{tv.text}</span>
        </p>
      ) : null}
      {close ? (
        <p>
          <Pill style={WARN_PILL}>{close.label}</Pill> <span>{close.text}</span>
        </p>
      ) : null}
      {end ? (
        <p>
          <Pill style={WARN_PILL}>{end.label}</Pill> <span>{end.text}</span>
        </p>
      ) : null}
      {(end?.alerts ?? []).map((a) => (
        <p key={a.code} className="rounded-md px-2 py-0.5" style={{ color: C.warn.text, background: C.warn.bg }}>
          {a.text}
        </p>
      ))}
      <p className="text-[11px]" style={{ color: C.cmd.text }}>
        calendario e classifica letti alle {hhmm(row.computed_at)}
      </p>
    </div>
  )
}

// --- cinque riquadri (modifica 5) -------------------------------------------------------------------

function Box({ title, children, sub, time, highlight }: { title: string; children: ReactNode; sub?: ReactNode; time: ReactNode; highlight?: boolean }) {
  return (
    <div className={`flex min-w-0 flex-col items-center rounded-xl border bg-white px-2 py-2 text-center ${highlight ? 'border-2 border-brand' : 'border-slate-200'}`}>
      <p className="text-[11px] uppercase tracking-wide text-slate-400">{title}</p>
      <div className="mt-0.5 text-[16px] font-semibold tabular-nums text-slate-900">{children}</div>
      {sub ? <p className="mt-0.5 text-[12px] text-slate-500">{sub}</p> : null}
      <p className="mt-auto pt-1 text-[11px]" style={{ color: C.cmd.text }}>
        {time}
      </p>
    </div>
  )
}

const RELIABILITY_WORD = { green: 'verde', yellow: 'gialla', red: 'rossa' } as const
const RELIABILITY_DOT = { green: C.win.fill, yellow: C.warn.dot, red: C.loss.fill } as const

export function FiveBoxes({ row }: { row: MatchTableRow }) {
  const r = row.reliability
  const ev = row.evaluation
  const sq = row.squads
  const anyKnown = Boolean(sq?.home?.injuries_known || sq?.away?.injuries_known)
  const w = row.weather
  const second = ev ? (ev.second_read.done ? `2ª lettura ${hhmm(ev.second_read.at)}` : `2ª lettura ${hhmm(ev.second_read.due)}`) : '2ª lettura n.d.'
  return (
    // 05/12/2026: colonne dalla larghezza della scheda (contenitore), non dello schermo: 2 su telefono e scheda accanto
    // alla lista, 3 da 576 px, 6 solo quando la scheda e' larghissima
    <div className="@container">
    <div className="grid grid-cols-2 gap-2 @xl:grid-cols-3 @5xl:grid-cols-6">
      <Box title="Affidabilità" sub={r ? ([...r.red, ...r.yellow][0] ?? 'tutto a posto') : 'n.d.'} time={`quote ${hhmm(row.odds_checked_at)} · ${second}`}>
        {r ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: RELIABILITY_DOT[r.level] }} />
            {RELIABILITY_WORD[r.level]}
          </span>
        ) : (
          'n.d.'
        )}
      </Box>
      <Box title="Titolari fuori" sub={anyKnown ? 'casa · ospite' : 'rosa non nota (casa · ospite)'} time={`fornitore · letto ${hhmm(row.computed_at)}`}>
        {starters(sq?.home)} · {starters(sq?.away)}
      </Box>
      <Box
        title="Meteo al via"
        highlight
        sub={w?.kickoff ? `pioggia ${dec1(w.kickoff.precipitation)} mm · vento ${Math.round(w.kickoff.wind ?? 0)} km/h` : 'senza città o previsione'}
        time={w?.fetched_at && w.status === 'ok' ? `previsione delle ${hhmm(w.fetched_at)}` : 'previsione n.d.'}
      >
        {w?.kickoff ? (
          // 07/12/2026: icona a colori (sole, nuvola, pioggia...) al posto dell'emoji, nello stesso riquadro
          <span title={w.kickoff.text} className="inline-flex items-center gap-2">
            <WeatherIcon code={w.kickoff.code} at={w.kickoff.at} fallback={w.kickoff.icon} size={52} />
            <span className="flex flex-col items-start leading-tight">
              <span className="text-[20px]">{w.kickoff.temperature != null ? `${Math.round(w.kickoff.temperature)}°C` : 'n.d.'}</span>
              <span className="text-[12px] font-medium text-slate-500">{w.kickoff.text}</span>
            </span>
          </span>
        ) : (
          'n.d.'
        )}
      </Box>
      {/* 07/12/2026: in riga Affidabilità, Titolari fuori e Meteo; sotto Gol a gara e Segni di oggi (su telefono Gol a gara in fondo) */}
      <GoalsBox row={row} />
      <Box title="Segni di oggi" time={`sulla quota delle ${readTime(ev)}`}>
        {ev ? (
          <span className="block text-left text-[13px] leading-5">
            <span className="block" style={{ color: C.win.text }}>
              <b>{ev.counts.playable}</b> giocabili
            </span>
            <span className="block text-slate-600">
              <b>{ev.counts.out}</b> fuori fascia
            </span>
            <span className="block" style={{ color: C.loss.text }}>
              <b>{ev.counts.blocked}</b> bloccati
            </span>
          </span>
        ) : (
          'n.d.'
        )}
      </Box>
    </div>
    </div>
  )
}

// --- «Segni · decidi qui» (modifiche 1, 2, 3) -------------------------------------------------------

const GROUP_ORDER = ['ESITO FINALE', 'DOPPIA CHANCE', 'UNDER / OVER', 'PRIMO TEMPO', 'GOL PRIMO TEMPO']

const FASCIA_CODES = ['sotto_minimo', 'sopra_massimo']
const TAG_OF: Record<string, string> = { r1: 'R1', anomalia: 'anomalia', segno_da_evitare: 'evitare', under_squilibrio: 'squil.', r2_pt: 'R2', r2_casa: 'R2' }

/** Stato corto (03/12/2026, prompt 7; 05/12 prompt 9): ✓, fuori, R1, anomalia, evitare, squil., R2; i motivi interi
 *  (tutti, non solo il primo) vanno sotto il segno. */
function stateTag(s: EvaluatedSign): string {
  if (s.state === 'playable') return '✓'
  if (s.state === 'check') return 'verifica'
  if (s.state === 'out') return 'fuori'
  const tags = [...new Set(s.reasons.filter((r) => !FASCIA_CODES.includes(r.code)).map((r) => TAG_OF[r.code] ?? r.short ?? r.rule ?? ''))].filter(Boolean)
  return tags.join(' ') || 'bloccato'
}

function pctPlain(v: number | null | undefined): string {
  return v == null ? 'n.d.' : `${Math.round(v * 100)}%`
}

/** Cecchino e book in disaccordo oltre il 30% su 1/2 (correttivi del 04/12/2026, prompt 9): solo informazione. */
function DisagreementBanner({ evaluation }: { evaluation: RowEvaluation }) {
  const rows = evaluation.disagreement ?? []
  if (!rows.length) return null
  const detail = rows.map((d) => `${signLabel(d.label)}: Cecchino ${pctPlain(d.prob_cecchino)}, book ${pctPlain(d.prob_book)}`).join('; ')
  return (
    <p className="mt-1.5 rounded-lg border-l-4 px-3 py-2 text-[13px]" style={{ color: C.warn.text, background: C.warn.bg, borderColor: 'var(--color-amber-500)' }} role="status" data-testid="disaccordo">
      ⚠ Cecchino e book in disaccordo oltre il 30% su 1/2 ({detail}). Solo informazione: controlla classifica e risultati prima di scegliere.
    </p>
  )
}

const TAG_STYLE: Record<SignState, { color: string; background: string }> = {
  playable: { color: C.win.text, background: C.win.bg },
  check: { color: C.warn.text, background: C.warn.bg },
  blocked: { color: C.loss.text, background: C.loss.bg },
  out: { color: C.even.text, background: C.even.bg },
}

/** Freccia del movimento quota accanto a Q (03/12/2026, prompt 7): ▲ sale, ▼ scende, = ferma; dettaglio al passaggio del mouse. */
function MoveArrow({ s }: { s: EvaluatedSign }) {
  if ((s.q_source !== 't75' && s.q_source !== 't30') || s.change == null) return null
  const arrow = Math.abs(s.change) < 0.0005 ? '=' : s.change > 0 ? '▲' : '▼'
  const color = arrow === '=' ? C.even.text : arrow === '▲' ? C.win.text : C.loss.text
  return (
    <span className="ml-0.5 text-[10px]" style={{ color }} title={`mattino ${q2(s.morning)} → ${q2(s.q)} alle ${hhmm(s.q_at)} (${signedPct(s.change, 1)})`}>
      {arrow}
    </span>
  )
}

/** Un segno della tabella. 05/12/2026: motivi, avvisi e «compra come eccezione» su una riga propria sotto il segno,
 *  larga quanto tutta la tabella, cosi' su schermi stretti il nome del segno non si schiaccia e i motivi non vanno a capo
 *  una parola per riga. Su schermi stretti spariscono quota Cecchino e valore (restano nel computer). */
/** Vero quando il riquadro e' piu' stretto di `px` (telefono, scheda in un riquadro stretto). Senza ResizeObserver: largo. */
function useNarrow(ref: { current: HTMLElement | null }, px: number): boolean {
  const [narrow, setNarrow] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el || typeof ResizeObserver === "undefined") return
    const ro = new ResizeObserver(() => setNarrow(el.clientWidth < px))
    ro.observe(el)
    setNarrow(el.clientWidth < px)
    return () => ro.disconnect()
  }, [ref, px])
  return narrow
}

function SignRow({ s, selected, onPick, narrow, stale, pin }: { s: EvaluatedSign; selected: boolean; onPick?: () => void; narrow: boolean; stale?: boolean; pin?: boolean }) {
  const live = s.state === "playable" || s.state === "check"
  const reasons = s.state === "playable" ? [] : s.reasons
  const detail = reasons.length > 0 || s.notes.length > 0 || (!live && !!onPick)
  const bg = selected ? "bg-brand-tint" : ""
  // 07/12/2026: su telefono la colonna del segno resta ferma mentre i numeri scorrono
  const pinCell = pin ? `sticky left-0 z-10 shadow-[3px_0_4px_-3px_rgba(0,0,0,0.35)] ${selected ? "bg-brand-tint" : "bg-white"}` : ""
  return (
    <>
      <tr className={`align-top ${detail ? "" : "border-b border-slate-100"} ${bg}`}>
        <td className={`py-1.5 pl-2 pr-1 ${pinCell}`}>
          <span className="flex items-start gap-1.5">
            <span className="inline-flex w-5 shrink-0 justify-center pt-px">
              {live && onPick ? (
                <input type="radio" name="segno-scelto" checked={selected} onChange={onPick} aria-label={`Scegli ${s.label}`} />
              ) : s.state === "blocked" ? (
                <span aria-hidden>🔒</span>
              ) : null}
            </span>
            <span className={`min-w-0 ${live ? "font-semibold text-slate-900" : "text-slate-700"}`}>{signLabel(s.label)}</span>
          </span>
        </td>
        <td className="whitespace-nowrap px-1 py-1.5 text-right tabular-nums" style={{ background: C.market.bg }}>
          {/* 06/12/2026 (punto 1): senza quota della seconda lettura il segno e' n.d.; la quota del mattino solo come riferimento */}
          {s.q_source === "mancante" ? (
            <span title="Bet365 non ha dato la quota di questo segno né alla seconda lettura né al secondo tentativo a 30 minuti">
              <b className="text-slate-500">n.d.</b>
              <span className="block text-[10px] font-normal text-slate-400">mattino {q2(s.morning)}</span>
            </span>
          ) : (
            <b className="text-slate-900">{q2(s.q)}</b>
          )}
          <MoveArrow s={s} />
          {/* 05/12/2026 sera (prompt F): segno non letto alla seconda lettura, resta la quota del mattino */}
          {stale ? (
            <span className="block text-[10px] font-normal text-slate-400" title="Questo segno non è stato letto alla seconda lettura">
              quota delle {hhmm(s.q_at)}
            </span>
          ) : null}
        </td>
        <td className="px-1 py-1.5 text-right tabular-nums text-slate-600" style={{ background: C.market.bg }}>
          {pct0(s.prob_book)}
        </td>
        {narrow ? null : (
          <td className="px-1 py-1.5 text-right tabular-nums" style={{ background: C.model.bg, color: C.model.text }}>
            {q2(s.quota_cecchino)}
          </td>
        )}
        <td className="px-1 py-1.5 text-right tabular-nums" style={{ background: C.model.bg, color: C.model.text }}>
          {pct0(s.prob_cecchino)}
        </td>
        {narrow ? null : (
          <td className="px-1 py-1.5 text-right tabular-nums text-slate-600" data-testid="scarto">
            {signedPct(s.scarto ?? s.value)}
          </td>
        )}
        {narrow ? null : (
          <td className="px-1 py-1.5 text-right tabular-nums">
            <StoricoText storico={s.storico} label={s.label} />
          </td>
        )}
        {narrow ? null : (
        <td className="py-1.5 pl-1.5 pr-1 text-center">
          <span className="inline-block rounded-md px-1.5 py-0.5 text-[11px] font-semibold leading-4" style={TAG_STYLE[s.state]} title={s.reasons.map((r) => r.text).join(" · ") || undefined}>
            {stateTag(s)}
          </span>
        </td>
        )}
      </tr>
      {detail ? (
        <tr className={`border-b border-slate-100 ${bg}`} data-testid="segno-motivi">
          <td colSpan={narrow ? 4 : 8} className="pb-1.5 pl-[34px] pr-2">
            <div className={pin ? "sticky left-[34px] max-w-[270px]" : undefined}>
            {/* su schermi stretti lo stato sta qui, davanti ai motivi */}
            {narrow ? (
              <span className="mr-1.5 inline-block rounded-md px-1.5 text-[11px] font-semibold leading-4" style={TAG_STYLE[s.state]}>
                {stateTag(s)}
              </span>
            ) : null}
            {reasons.length ? (
              <span className={`${narrow ? "inline" : "block"} text-[11px] leading-4`} style={{ color: s.state === "check" ? C.warn.text : s.state === "out" ? C.even.text : C.loss.text }}>
                {reasons.map((r) => r.text).join(" · ")}
              </span>
            ) : null}
            {s.notes.map((n) => (
              <span key={n.code} className="block text-[11px] leading-4" style={{ color: C.warn.text }} title="Solo un avviso: non blocca (prova storica del 26/11/2026)">
                avviso · {n.text}
              </span>
            ))}
            {/* prompt E del 05/12/2026 sera: copertura possibile (segno stretto della stessa lettura con book >= Cecchino) */}
            {s.coverage ? (
              <span className="block text-[11px] font-semibold leading-4" style={{ color: C.win.text }} data-testid="segno-copertura">
                {s.coverage.text}
              </span>
            ) : null}
            {/* correttivi del 04/12/2026 (prompt 11): ogni segno fuori o bloccato si puo' comprare come eccezione */}
            {!live && onPick ? (
              <button
                type="button"
                onClick={onPick}
                aria-pressed={selected}
                aria-label={`Compra ${s.label} come ${s.coverage ? "copertura" : "eccezione"}`}
                className="mt-1 block rounded-md px-1.5 py-0.5 text-[11px] font-semibold"
                style={{ color: C.cmd.text, background: "var(--c-brand-tint)" }}
              >
                {s.coverage ? "compra come copertura" : "compra come eccezione"}
              </button>
            ) : null}
            </div>
          </td>
        </tr>
      ) : null}
    </>
  )
}

function GroupRow({ label, cols, pin }: { label: string; cols: number; pin?: boolean }) {
  return (
    <tr className="bg-slate-50">
      <td colSpan={cols} className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        <span className={pin ? "sticky left-2 inline-block max-w-[280px]" : undefined}>{label}</span>
      </td>
    </tr>
  )
}

export function SignsTable({
  evaluation,
  selectedKey,
  onPick,
}: {
  evaluation: RowEvaluation | undefined
  selectedKey: string | null
  onPick?: (key: string) => void
}) {
  // 07/12/2026: sotto 448 px (telefono) tutte le colonne restano e la tabella scorre in orizzontale
  // (dal 05/12 Cecchino, valore e stato sparivano e non si potevano vedere)
  const boxRef = useRef<HTMLElement | null>(null)
  const scroll = useNarrow(boxRef, 448)
  const narrow = false
  if (!evaluation || !evaluation.signs.length) {
    return (
      <section className="rounded-xl border border-slate-200 p-3">
        <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">Segni · decidi qui</p>
        <p className="mt-1 text-[13px] text-slate-500">Quote n.d. per questa gara.</p>
      </section>
    )
  }
  const live = evaluation.signs.filter((s) => s.state === 'playable' || s.state === 'check')
  const blocked = evaluation.signs.filter((s) => s.state === 'blocked')
  const out = evaluation.signs.filter((s) => s.state === 'out')
  const groups = GROUP_ORDER.map((g) => ({ g, rows: live.filter((s) => s.group === g) })).filter((x) => x.rows.length)
  const extra = live.filter((s) => !GROUP_ORDER.includes(s.group))
  if (extra.length) groups.push({ g: 'ALTRI', rows: extra })
  const pick = onPick ? (key: string) => () => onPick(key) : undefined
  return (
    <section ref={boxRef} className="rounded-xl border border-slate-200 p-3">
      <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">Segni · decidi qui</p>
      <DisagreementBanner evaluation={evaluation} />
      {scroll ? <p className="mt-1 text-[11px] text-slate-400">← scorri la tabella per Cecchino, scarto, storico e stato →</p> : null}
      <div className="mt-1.5 overflow-x-auto overscroll-x-contain" data-testid="segni-scroll">
      <table className={`w-full table-fixed text-[13px] ${scroll ? 'min-w-[530px]' : ''}`}>
        <thead>
          <tr className="border-b border-slate-200 text-[11px] text-slate-400">
            <th className={`py-1 pl-2 text-left font-medium ${scroll ? "sticky left-0 z-10 w-[124px] bg-white shadow-[3px_0_4px_-3px_rgba(0,0,0,0.35)]" : ""}`}>Segno</th>
            <th className="w-[56px] px-1 py-1 text-right font-medium" style={{ background: C.market.bg }}>
              Bet365
            </th>
            <th className="w-[40px] px-1 py-1 text-right font-medium" style={{ background: C.market.bg }} title="Probabilità del book senza margine">
              prob.
            </th>
            {narrow ? null : (
              <th className="w-[56px] px-1 py-1 text-right font-medium" style={{ background: C.model.bg, color: C.model.text }}>
                Cecchino
              </th>
            )}
            <th className="w-[44px] px-1 py-1 text-right font-medium" style={{ background: C.model.bg, color: C.model.text }} title="Probabilità Cecchino">
              {narrow ? "Cecch." : "prob."}
            </th>
            {narrow ? null : (
              <>
                {/* ritocchi del 17/12/2026 (ritocco 1): «valore» diventa «scarto», grigio neutro (mai verde, anche col tema del marchio); accanto lo storico */}
                <th className="w-[50px] px-1 py-1 text-right font-medium" title={SCARTO_HELP}>
                  scarto
                </th>
                <th className="w-[88px] px-1 py-1 text-right font-medium" title={STORICO_HELP}>
                  storico
                </th>
                <th className="w-[72px] py-1 pl-1.5 text-center font-medium">stato</th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {groups.map(({ g, rows }) => (
            <SignGroup key={g} label={g} rows={rows} selectedKey={selectedKey} pick={pick} narrow={narrow} secondDone={evaluation.second_read.done} pin={scroll} />
          ))}
          {/* correttivi del 04/12/2026 (prompt 9): due sottotitoli, sempre visibili, con «compra come eccezione» */}
          {out.length ? <SignGroup label="FUORI FASCIA" rows={out} selectedKey={selectedKey} pick={pick} narrow={narrow} secondDone={evaluation.second_read.done} pin={scroll} /> : null}
          {blocked.length ? <SignGroup label="BLOCCATI · R1, anomalia, da evitare, squilibrio, R2 PT" rows={blocked} selectedKey={selectedKey} pick={pick} narrow={narrow} secondDone={evaluation.second_read.done} pin={scroll} /> : null}
        </tbody>
      </table>
      </div>
      <p className="mt-1 text-[12px] text-slate-500">
        Grigio = mercato (il dato più affidabile). Azzurro = modello Cecchino (solo controllo). Quote Bet365 delle {readTime(evaluation)}. ▲ ▼ = movimento
        della quota dal mattino (dettaglio al passaggio del mouse). Scarto = quota Bet365 ÷ quota Cecchino − 1: non è un vantaggio provato. Storico =
        resa passata dello stesso segno con lo scarto nella stessa fascia (tutta la tabella del Diario, quota del mattino); verde solo se tutto
        l&apos;intervallo al 95% sta sopra zero.
      </p>
    </section>
  )
}

/** Spiegazioni al passaggio del mouse (ritocchi del 17/12/2026, versione 2). */
export const SCARTO_HELP =
  'Quanto la quota Bet365 supera quella del Cecchino (quota Bet365 ÷ quota Cecchino − 1). Non è un vantaggio provato: guarda la colonna storico.'
export const STORICO_HELP =
  'Resa avuta in passato dallo stesso segno con uno scarto della stessa fascia, su tutta la tabella del Diario (tutte le gare e tutti i segni), alla quota del mattino e con l\'esito finale. Sotto 100 gare «pochi dati». Verde solo se tutto l\'intervallo al 95% sta sopra zero. Si ricalcola ogni notte.'

/** «−7% su 812», «pochi dati (64)», «n.d.»: grigio di norma, verde solo con l'intervallo al 95% tutto sopra zero. */
export function StoricoText({ storico, label }: { storico?: Storico | null; label?: string }) {
  if (!storico) return <span className="text-slate-400">n.d.</span>
  const n = storico.n.toLocaleString('it-IT')
  const range = storico.ci_low != null && storico.ci_high != null ? ` (intervallo al 95% da ${signedPct(storico.ci_low)} a ${signedPct(storico.ci_high)})` : ''
  const title = `${label ? `${signLabel(label)} con ` : ''}scarto ${storico.band_label}: resa ${signedPct(storico.roi)} su ${n} gare${range}`
  if (storico.few)
    return (
      <span className="text-[12px] font-semibold text-slate-400" title={title} data-testid="storico">
        pochi dati ({n})
      </span>
    )
  return (
    <span className="font-semibold" style={{ color: storico.green ? C.win.text : 'var(--color-slate-500)' }} title={title} data-testid="storico">
      {signedPct(storico.roi)} su {n}
    </span>
  )
}

/** Riquadro giallo «Dati da verificare» in alto nella scheda (ritocco 3): solo un avviso, l'analista decide. */
export function DataCheckBox({ check }: { check?: DataCheck | null }) {
  if (!check?.flag || !check.reasons.length) return null
  return (
    <section className="rounded-xl border-2 px-3 py-2" style={{ background: C.warn.bg, borderColor: 'var(--color-amber-400)' }} role="status" data-testid="dati-da-verificare">
      <p className="text-[13px] font-semibold" style={{ color: C.warn.text }}>
        ⚠ Dati da verificare
      </p>
      <ul className="mt-0.5 list-disc pl-5 text-[13px] text-slate-700">
        {check.reasons.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
    </section>
  )
}

function SignGroup({ label, rows, selectedKey, pick, narrow, secondDone, pin }: { label: string; rows: EvaluatedSign[]; selectedKey: string | null; pick?: (key: string) => () => void; narrow: boolean; secondDone?: boolean; pin?: boolean }) {
  return (
    <>
      <GroupRow label={label} cols={narrow ? 4 : 8} pin={pin} />
      {rows.map((s) => (
        <SignRow key={s.key} s={s} selected={selectedKey === s.key} onPick={pick ? pick(s.key) : undefined} narrow={narrow} stale={Boolean(secondDone) && s.q_source === "morning"} pin={pin} />
      ))}
    </>
  )
}

// --- forma (modifica 6) -----------------------------------------------------------------------------

const LEVEL_TEXT: Record<DiffLevel, string> = { strong: '▲ più forte', even: '● alla pari', weak: '▼ più debole' }

function ppg(v: number | null | undefined): string {
  if (v == null) return ''
  const t = Math.abs(v).toLocaleString('it-IT', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return v > 0 ? `+${t}` : v < 0 ? `−${t}` : t
}

function ScoreBox({ outcome, score, framed, title }: { outcome: TableOutcome | null; score: string | null; framed: boolean; title: string }) {
  return (
    <div
      title={title}
      className="flex h-7 items-center justify-center rounded-md text-[13px] font-semibold tabular-nums text-white"
      style={{
        background: outcome ? OUTCOME_FILL[outcome] : 'var(--color-slate-200)',
        outline: framed ? `2px dashed ${C.cmd.text}` : undefined,
        outlineOffset: framed ? '1px' : undefined,
      }}
    >
      {score ?? 'n.d.'}
    </div>
  )
}

function pointsAgainst(results: TableGame[]) {
  const by: Record<DiffLevel, { p: number; n: number }> = { strong: { p: 0, n: 0 }, even: { p: 0, n: 0 }, weak: { p: 0, n: 0 } }
  for (const g of results) {
    if (!g.level || !g.ft_outcome) continue
    by[g.level].n += 1
    by[g.level].p += g.ft_outcome === 'V' ? 3 : g.ft_outcome === 'N' ? 1 : 0
  }
  return by
}

const LEVEL_COLOR: Record<DiffLevel, string> = { strong: C.win.text, even: C.even.text, weak: C.loss.text }

/** Una gara della forma come casella (03/12/2026, prompt 8): PT e finale, nome intero dell'avversaria, posizione,
 *  data e numero +/- (punti a partita alla data, soglia ±0,3 decisa il 18/11); cornice se il risultato cambia. */
function GameCard({ g }: { g: TableGame }) {
  const framed = Boolean(g.ht_outcome && g.ft_outcome && g.ht_outcome !== g.ft_outcome)
  return (
    <div
      className="min-w-0 rounded-lg border border-slate-200 bg-white px-1 py-1.5 text-center"
      style={framed ? { outline: `2px dashed ${C.cmd.text}`, outlineOffset: '-1px' } : undefined}
    >
      <p className="text-[10px] uppercase text-slate-400">PT</p>
      <ScoreBox outcome={g.ht_outcome} score={g.ht} framed={framed} title={`${ddmm(g.date)} PT ${g.ht ?? 'n.d.'}`} />
      <p className="mt-0.5 text-[10px] uppercase text-slate-400">Finale</p>
      <ScoreBox outcome={g.ft_outcome} score={g.ft} framed={framed} title={`${ddmm(g.date)} finale ${g.ft ?? 'n.d.'}`} />
      {/* 05/12/2026 sera (prompt K): nome su due righe dentro la casella (altezza fissa, niente pagina piu' larga) e
          nome intero al passaggio del mouse */}
      <p
        className="mt-1 line-clamp-2 min-h-8 break-words text-[12px] font-semibold leading-4 text-slate-800 [overflow-wrap:anywhere]"
        title={g.opponent ?? undefined}
        data-testid="forma-avversaria"
      >
        {boxName(g.opponent)}
      </p>
      <p className="text-[11px] leading-4 text-slate-500">
        {g.opponent_rank ? `${g.opponent_rank}ª · ` : ''}
        {ddmm(g.date)}
      </p>
      <p
        className={`text-[12px] leading-4 tabular-nums ${g.level === 'strong' ? 'font-bold' : ''}`}
        style={{ color: g.level ? LEVEL_COLOR[g.level] : C.even.text }}
        title={g.level ? LEVEL_TEXT[g.level] : undefined}
      >
        {g.diff != null ? ppg(g.diff) : 'n.d.'}
      </p>
      <p className="text-[10px] leading-4" style={{ color: C.level }}>
        {g.level ? LEVEL_TEXT[g.level] : ''}
      </p>
    </div>
  )
}

function TeamForm({ team, venue, block }: { team: string; venue: string; block: TableBlock }) {
  if (!block.enough) {
    return (
      <div className="text-[13px] text-slate-500">
        <b className="text-slate-900">{team}</b> · {venue}: meno di 3 gare in stagione ({block.games})
      </div>
    )
  }
  const results = block.results
  const vs = pointsAgainst(results)
  return (
    <div className="space-y-1.5">
      <p className="text-[13px] text-slate-600">
        <b className="text-slate-900">{team}</b> · {venue} · {block.points} punti su {block.max_points} · gol {block.scored}-{block.conceded} · PT{' '}
        {block.ht_scored}-{block.ht_conceded}
        {block.strength != null ? (
          <span style={{ color: block.strength_level ? LEVEL_COLOR[block.strength_level] : C.even.text }}> · forza media avversarie {ppg(block.strength)}</span>
        ) : null}
      </p>
      {/* cinque caselle su una griglia: niente barra orizzontale */}
      <div className="grid grid-cols-5 gap-1.5">
        {results.map((g, i) => (
          <GameCard key={i} g={g} />
        ))}
      </div>
      <p className="text-[12px] text-slate-700">
        <span className="font-semibold text-slate-800">Punti fatti contro avversarie:</span>{' '}
        {(['strong', 'even', 'weak'] as DiffLevel[]).map((lv, i) => (
          <span key={lv} className="tabular-nums">
            {i ? ' · ' : ''}
            {lv === 'strong' ? 'più forti' : lv === 'even' ? 'alla pari' : 'più deboli'}{' '}
            {vs[lv].n ? (
              <>
                <b>
                  {vs[lv].p} su {3 * vs[lv].n}
                </b>{' '}
                <span className="text-slate-400">{vs[lv].n === 1 ? '1 gara' : `${vs[lv].n} gare`}</span>
              </>
            ) : (
              <span className="text-slate-400">nessuna gara</span>
            )}
          </span>
        ))}
      </p>
    </div>
  )
}

export function FormBlock({ row, averagesId }: { row: MatchTableRow; averagesId?: string }) {
  const [mode, setMode] = useState<'cf' | 'tot'>('cf')
  const g = row.goal_form
  const pt = row.pt_form
  const shownG = mode === 'cf' ? g : row.goal_form_total
  const shownPt = mode === 'cf' ? pt : row.pt_form_total
  const lines =
    mode === 'cf'
      ? [
          { team: row.home_team, venue: 'in casa', block: row.blocks.forma_casa },
          { team: row.away_team, venue: 'fuori', block: row.blocks.forma_fuori },
        ]
      : [
          { team: row.home_team, venue: 'totale', block: row.blocks.forma_totale_casa },
          { team: row.away_team, venue: 'totale', block: row.blocks.forma_totale_fuori },
        ]
  return (
    <section className="rounded-xl border border-slate-200 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">Forma · ultime 5</p>
        <div className="flex items-center gap-2 text-[12px] text-slate-500">
          <span>
            <span className="rounded px-1" style={{ outline: `2px dashed ${C.cmd.text}` }}>
              cornice
            </span>{' '}
            = il risultato cambia dal PT al finale
          </span>
          <div className="inline-flex overflow-hidden rounded-lg border border-slate-200" role="group" aria-label="Forma">
            {(
              [
                ['cf', 'Casa / Fuori'],
                ['tot', 'Totale'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setMode(k)}
                aria-pressed={mode === k}
                className={`px-2.5 py-1 text-[12px] font-medium ${mode === k ? 'bg-brand text-white' : 'bg-white text-slate-700'}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-2 space-y-4">
        {lines.map((l) => (
          <TeamForm key={l.team + l.venue} team={l.team} venue={l.venue} block={l.block} />
        ))}
      </div>
      <p className="mt-2 text-[12px] text-slate-500">
        «Più forte» o «più debole»: alla data della gara la squadra avversaria faceva almeno 0,3 punti a partita in più o in meno; altrimenti «alla pari» (soglia
        provvisoria).
      </p>
      {/* correttivi del 04/12/2026 (prompt 12): il riquadro segue l'interruttore; gli avvisi (2,7 gol e 1,5 PT) restano
          sempre su Casa/Fuori, come la prova del 9/11 */}
      <div
        id={averagesId}
        data-testid="medie-forma"
        className="mt-2 flex scroll-mt-2 flex-wrap items-center gap-x-6 gap-y-2 rounded-xl bg-slate-800 px-3 py-2.5 text-white"
      >
        <p className="text-[11px] uppercase tracking-wide opacity-80">
          {mode === 'cf' ? `Medie · 5 in casa (${row.home_team}) + 5 fuori (${row.away_team})` : 'Medie · ultime 5 totali di ciascuna'}
        </p>
        <Stat label="Gol a gara" value={dec1(shownG?.avg)} />
        <Stat label="Gol PT" value={dec1(shownPt?.avg)} />
        <Stat label="X PT" value={shownPt ? `${shownPt.x_pct}%` : 'n.d.'} />
        <Stat label="Under 1,5 PT" value={shownPt ? `${shownPt.u15_pct}%` : 'n.d.'} />
        {g?.alert ? <Pill style={WARN_PILL}>avviso Under</Pill> : null}
        {pt?.alert ? <Pill style={WARN_PILL}>avviso PT</Pill> : null}
      </div>
      {mode === 'tot' ? <p className="mt-1 text-[12px] text-slate-500">ℹ avvisi gol (2,7) e PT (1,5) calcolati su Casa/Fuori, come la prova del 9/11</p> : null}
    </section>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[11px] uppercase tracking-wide opacity-70">{label}</p>
      <p className="text-[20px] font-semibold tabular-nums">{value}</p>
    </div>
  )
}

// --- contesto chiuso (modifiche 7, 9, 13) -----------------------------------------------------------

function Row({ title, summary, children }: { title: string; summary: string; children: ReactNode }) {
  return (
    <details className="group border-b border-slate-100 py-1.5 last:border-b-0">
      <summary className="cursor-pointer list-none text-[13px]">
        <span className="font-semibold text-slate-800">
          <span className="inline-block w-3 group-open:rotate-90">▸</span> {title}
        </span>{' '}
        <span className="text-slate-400">· {summary}</span>
      </summary>
      <div className="mt-2 pl-4">{children}</div>
    </details>
  )
}

function TeamCalendar({ team, s }: { team: string; s: TeamSchedule | null | undefined }) {
  const comp = (g: NonNullable<TeamSchedule['last']>) => (g.league_match ? 'campionato' : (g.competition ?? 'altra competizione'))
  return (
    <div className="text-[13px] text-slate-700">
      <p className="font-semibold text-slate-900">{team}</p>
      {!s ? (
        <p className="text-slate-400">calendario n.d.</p>
      ) : (
        <>
          <p>
            Ultima: {s.last ? `${ddmm(s.last.date)} · ${comp(s.last)} · ${s.last.home ? 'in casa con' : 'fuori con'} ${s.last.opponent ?? '?'} (${s.last.days} giorni fa)` : 'n.d.'}
          </p>
          <p>
            Prossima: {s.next ? `${ddmm(s.next.date)} · ${comp(s.next)} · ${s.next.home ? 'in casa con' : 'fuori con'} ${s.next.opponent ?? '?'} (tra ${s.next.days} giorni)` : 'n.d.'}
          </p>
          <p className="text-[12px] text-slate-500">
            Gare negli ultimi 7 giorni: {s.games_7} · negli ultimi 14: {s.games_14}
          </p>
        </>
      )}
    </div>
  )
}

const OUTCOME_PILL: Record<TableOutcome, { color: string; background: string }> = {
  V: { color: 'var(--color-white)', background: C.win.fill },
  N: { color: 'var(--color-white)', background: C.even.fill },
  P: { color: 'var(--color-white)', background: C.loss.fill },
}

/** Ultime gare con i titolari mancanti (modifica 7): rosa n.d. quando non la conosciamo, mai «0 titolari». */
export function SquadHistory({ team, s }: { team: string; s: TeamSquad | undefined }) {
  if (!s) return <p className="text-[13px] text-slate-400">{team}: formazioni n.d.</p>
  const rows = s.history ?? []
  const known = rows.filter((h) => h.rosa)
  const wins = rows.filter((h) => h.ft_outcome === 'V').length
  const draws = rows.filter((h) => h.ft_outcome === 'N').length
  const losses = rows.filter((h) => h.ft_outcome === 'P').length
  const gf = rows.reduce((t, h) => t + (h.ft ? Number(h.ft.split('-')[0]) : 0), 0)
  const ga = rows.reduce((t, h) => t + (h.ft ? Number(h.ft.split('-')[1]) : 0), 0)
  const avgOut = known.length ? known.reduce((t, h) => t + (h.rosa?.missing ?? 0), 0) / known.length : null
  return (
    <div className="rounded-xl border border-slate-200 p-3">
      <p className="text-[13px] font-semibold text-slate-900">{team} · ultime {rows.length} gare</p>
      <p className="text-[12px] text-slate-500">
        Oggi: indisponibili{' '}
        {s.injuries_known ? `${s.injured.length} (${s.injured.map((i) => `${i.name ?? '?'}${i.starter ? ', titolare' : ''}`).join('; ')})` : 'n.d. (il fornitore non li dà per questa gara)'}
        {' · '}titolari fuori {s.injuries_known && s.habitual ? s.missing_starters : 'n.d.'}
      </p>
      <table className="mt-1 w-full text-[13px] tabular-nums">
        <tbody>
          {rows.map((h, i) => (
            <tr key={i} className="border-b border-slate-100">
              <td className="w-12 py-1 text-slate-500">{ddmm(h.date)}</td>
              <td className="w-5 py-1 text-slate-400">{h.home == null ? '' : h.home ? 'C' : 'F'}</td>
              <td className={`py-1 ${h.level === 'strong' ? 'font-semibold text-slate-900' : 'text-slate-700'}`}>{h.opponent ?? '?'}</td>
              <td className="w-10 py-1 text-slate-400">{h.opponent_rank ? `${h.opponent_rank}°` : ''}</td>
              <td className="w-24 py-1">
                {h.ft_outcome ? (
                  <span className="mr-1 inline-block rounded px-1 text-[11px] font-bold" style={OUTCOME_PILL[h.ft_outcome]}>
                    {h.ft_outcome}
                  </span>
                ) : null}
                <b>{h.ft ?? 'n.d.'}</b>
              </td>
              <td className="w-16 py-1 text-slate-400">PT {h.ht ?? 'n.d.'}</td>
              <td className="py-1 text-right" style={{ color: h.rosa ? (h.rosa.complete ? C.win.text : C.loss.text) : 'var(--color-slate-400)' }} title={h.rosa?.players?.filter(Boolean).join(', ')}>
                {h.rosa ? (h.rosa.complete ? 'rosa completa' : h.rosa.text) : 'rosa n.d.'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-[12px] text-slate-500">
        {wins}V {draws}N {losses}P · gol {gf}-{ga} · titolari fuori in media {avgOut == null ? 'n.d.' : dec1(avgOut)}
      </p>
    </div>
  )
}

/** Movimento della quota (modifica 9): una freccia e la variazione, niente grafico; non si chiama CLV. */
export function OddsMoveTable({ row }: { row: MatchTableRow }) {
  const rows = moveRows(row)
  const at = row.evaluation?.second_read
  return (
    <div>
      <p className="text-[13px] font-semibold text-slate-800">Movimento quota Bet365 · mattino → −75&apos;</p>
      <table className="mt-1 w-full max-w-xl text-[13px] tabular-nums">
        <thead>
          <tr className="border-b border-slate-200 text-[11px] text-slate-400">
            <th className="py-1 text-left font-medium">Segno</th>
            <th className="py-1 text-right font-medium">{hhmm(row.odds_checked_at)}</th>
            <th />
            <th className="py-1 text-right font-medium">−75&apos;</th>
            <th className="py-1 pl-3 text-left font-medium">Variazione</th>
            <th className="py-1 text-left font-medium">Verso il Cecchino?</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-slate-100">
              <td className="py-1 text-slate-700">{r.label}</td>
              <td className="py-1 text-right">{q2(r.morning)}</td>
              <td className="px-2 py-1 text-slate-400">→</td>
              <td className="py-1 text-right font-semibold">{r.later == null ? 'n.d.' : q2(r.later)}</td>
              <td className="py-1 pl-3" style={{ color: r.change == null || Math.abs(r.change) < 0.0005 ? C.even.text : r.change > 0 ? C.win.text : C.loss.text }}>
                {r.change == null ? 'n.d.' : Math.abs(r.change) < 0.0005 ? 'ferma' : signedPct(r.change, 1)}
              </td>
              <td className="py-1 text-slate-600">{r.later == null ? 'n.d.' : r.toward == null ? '—' : r.toward ? 'sì' : 'no'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-[12px] text-slate-500">
        {at?.done ? `Letture delle ${hhmm(row.odds_checked_at)} e delle ${hhmm(at.at)}.` : `La seconda lettura arriva alle ${hhmm(at?.due)} (75 minuti prima del via): fino ad allora «n.d.».`}
      </p>
    </div>
  )
}

function cardsAvg(c: TableCards): string {
  return c.available ? dec1(c.own_avg) : 'n.d.'
}

export function ContextSection({ row, legend, extra }: { row: MatchTableRow; legend: ReactNode; extra?: ReactNode }) {
  const sq = row.squads
  const anyKnown = Boolean(sq?.home?.injuries_known || sq?.away?.injuries_known)
  const w = row.weather
  const hours = w?.hours ?? []
  const squadsSummary = anyKnown
    ? `titolari fuori ${starters(sq?.home)} · ${starters(sq?.away)} · letto ${hhmm(row.computed_at)}`
    : `rosa non nota per entrambe (n.d., non 0) · letto ${hhmm(row.computed_at)}`
  return (
    <section className="rounded-xl border border-slate-200 p-3">
      <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-500">Contesto · si apre a richiesta</p>
      <div className="@container mt-1">
        <Row title="Calendario" summary={calendarSummary(row)}>
          <div className="grid gap-3 @lg:grid-cols-2">
            <TeamCalendar team={row.home_team} s={row.schedule?.home} />
            <TeamCalendar team={row.away_team} s={row.schedule?.away} />
          </div>
        </Row>
        <Row title="Indisponibili e formazioni" summary={squadsSummary}>
          <div className="grid gap-3 @2xl:grid-cols-2">
            <SquadHistory team={row.home_team} s={sq?.home} />
            <SquadHistory team={row.away_team} s={sq?.away} />
          </div>
        </Row>
        <Row title="Movimento quote" summary={moveSummary(row)}>
          <OddsMoveTable row={row} />
        </Row>
        <Row title="Ammonizioni" summary={`${cardsAvg(row.yellows.home)} e ${cardsAvg(row.yellows.away)} a gara (ultime 5)`}>
          <div className="space-y-0.5 text-[13px] text-slate-700">
            {(
              [
                [row.home_team, row.yellows.home],
                [row.away_team, row.yellows.away],
              ] as [string, TableCards][]
            ).map(([team, c]) => (
              <p key={team}>
                {team}:{' '}
                {c.available ? `${dec1(c.own_avg)} fatti e ${dec1(c.opponents_avg)} subiti a gara (${c.own} e ${c.opponents} in ${c.games} gare)` : 'n.d.'}
              </p>
            ))}
          </div>
        </Row>
        <Row
          title="Meteo ora per ora"
          summary={hours.length ? `dalle ${hhmm(hours[0].at)} alle ${hhmm(hours[hours.length - 1].at)} · previsione delle ${hhmm(w?.fetched_at)}` : 'n.d.'}
        >
          {hours.length ? (
            <table className="w-full max-w-lg text-[13px] tabular-nums">
              <tbody>
                {hours.map((h) => (
                  <tr key={h.at} className="border-b border-slate-100">
                    <td className="py-1 text-slate-500">{hhmm(h.at)}</td>
                    <td className="py-1">
                      {h.icon} {h.text}
                    </td>
                    <td className="py-1 text-right">{h.temperature != null ? `${Math.round(h.temperature)}°C` : 'n.d.'}</td>
                    <td className="py-1 text-right">pioggia {dec1(h.precipitation)} mm</td>
                    <td className="py-1 text-right">vento {h.wind != null ? Math.round(h.wind) : 'n.d.'} km/h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="text-[13px] text-slate-500">Meteo n.d.: manca la città dello stadio o la previsione di Open-Meteo. È solo un&apos;informazione e non cambia nessuno stato.</p>
          )}
        </Row>
        <Row title="Legenda" summary="come si leggono i numeri">
          {legend}
        </Row>
        {extra}
      </div>
    </section>
  )
}

// --- promemoria di ingresso (03/12/2026, prompt 10) e gol a gara con confronto (prompt 11) ------------

const ENTRY_STYLE = {
  ENTRA: { color: C.win.text, background: C.win.bg },
  VALUTA: { color: C.warn.text, background: C.warn.bg },
  NO: { color: C.loss.text, background: C.loss.bg },
}

/** Avvisi aperti della gara: testata (calendario, motivazione), forma (Under, PT) e avvisi sui segni. */
function openAlerts(row: MatchTableRow): string[] {
  const out: string[] = []
  if (row.close_games) out.push('gara ravvicinata')
  if (row.turnover) out.push('turnover')
  for (const a of row.season_end?.alerts ?? []) out.push(a.code === 'p27' || a.code === 'p27_senza' ? 'P27' : a.code.replace('_', ' '))
  // 05/12/2026 sera (prompt I): la fase finale e' solo un'etichetta, non un avviso che cambia il promemoria
  if (row.season_end && row.season_end.code !== 'fase_finale' && !(row.season_end.alerts ?? []).length) out.push('fine campionato')
  if (row.goal_form?.alert) out.push('avviso Under')
  if (row.pt_form?.alert) out.push('avviso PT')
  return out
}

/** Promemoria di ingresso: si vede solo finché l'analista non ha scritto la nota né salvato una giocata sulla gara.
 *  ENTRA = segno giocabile, affidabilità verde e nessun avviso; VALUTA = giocabile con un avviso o dati gialli;
 *  NO = nessun segno giocabile o dati rossi. Il segno proposto è il giocabile con la probabilità del book senza margine
 *  più alta; il valore secondo il Cecchino è solo un'informazione (decisione del 03/12, confermata dal CF il 05/12 sera,
 *  prompt G: VALUTA non si sceglie né si toglie per il valore). */
export function EntryReminder({ row }: { row: MatchTableRow }) {
  if (row.my_note.trim() || (row.my_entries ?? []).length) return null
  const ev = row.evaluation
  const signs = ev?.signs ?? []
  const playable = signs.filter((s) => s.state === 'playable' || s.state === 'check')
  const best = [...playable].sort((a, b) => (b.prob_book ?? 0) - (a.prob_book ?? 0))[0] ?? null
  const alerts = openAlerts(row)
  const signNotes = best ? best.notes.map((n) => n.short ?? n.text) : []
  const level = row.reliability?.level
  const verdict: keyof typeof ENTRY_STYLE =
    !best || level === 'red' ? 'NO' : best.state === 'playable' && level === 'green' && !alerts.length && !signNotes.length ? 'ENTRA' : 'VALUTA'
  const blocked = signs.filter((s) => s.state === 'blocked')
  const r1 = blocked.filter((s) => s.reasons.some((r) => r.code === 'r1')).length
  const r2 = blocked.filter((s) => s.reasons.some((r) => r.rule === 'R2')).length
  return (
    <section className="rounded-xl border-2 border-brand p-3" data-testid="promemoria">
      <p className="text-[11px] font-semibold uppercase tracking-wide" style={{ color: C.cmd.text }}>
        Promemoria di ingresso · solo se mancano indicazioni dell&apos;analista
      </p>
      <p className="mt-1 flex flex-wrap items-center gap-2 text-[14px]">
        <span className="rounded-md px-2 py-0.5 text-[12px] font-bold" style={ENTRY_STYLE[verdict]}>
          {verdict}
        </span>
        {best ? (
          <b className="text-slate-900">
            {signLabel(best.label)} a {q2(best.q)}
          </b>
        ) : (
          <span className="text-slate-500">nessun segno giocabile</span>
        )}
      </p>
      <p className="mt-1 text-[12px] text-slate-600">
        {best
          ? [
              `scelto per probabilità del book senza margine ${pct0(best.prob_book)}`,
              `scarto ${signedPct(best.value)} (solo informazione, non è un vantaggio provato)`,
              `quota di pareggio ${best.q ? `${Math.round(100 / best.q)}%` : 'n.d.'}`,
              best.q_source === 't75' || best.q_source === 't30' ? `quota ${q2(best.morning)} → ${q2(best.q)}` : best.q_source === 'mancante' ? 'quota 2ª lettura mancante' : 'seconda lettura n.d.',
            ].join(' · ') + ' · '
          : ''}
        pietre: {alerts.length ? alerts.join(', ') : 'nessuna'} · R1 {r1 ? `${r1} segni bloccati` : 'ok'} · R2 {r2 ? `${r2} segni bloccati` : 'ok'}
        {signNotes.length ? ` · avviso: ${signNotes.join(', ')}` : ''}
        {' · '}
        {row.others_played ? `${row.others_played === 1 ? '1 giocata' : `${row.others_played} giocate`} di altri analisti` : 'nessun altro analista l’ha giocata'}
      </p>
      <p className="mt-0.5 text-[11px] text-slate-400">Si nasconde da solo quando hai scritto la nota o salvato una giocata. Decide sempre l&apos;analista.</p>
    </section>
  )
}

function Bar({ label, value, text, max, color }: { label: string; value: number | null | undefined; text: string; max: number; color: string }) {
  const pct = value == null ? 0 : Math.max(0, Math.min(100, (100 * value) / max))
  return (
    <div className="text-left">
      <div className="flex items-baseline justify-between gap-2 text-[11px] text-slate-500">
        <span className="truncate">{label}</span>
        <b className="text-[12px] tabular-nums text-slate-900">{text}</b>
      </div>
      <div className="h-1.5 rounded-full bg-slate-100">
        <div className="h-1.5 rounded-full" style={{ width: `${pct}%`, background: color }} />
      </div>
    </div>
  )
}

/** Gol a gara con il confronto (prompt 11): media ultime 10, media PT, gol attesi del modello, % Over 2,5 e % Under 1,5 PT. */
export function GoalsBox({ row }: { row: MatchTableRow }) {
  const g = row.goal_form
  const pt = row.pt_form
  const games = [row.blocks.forma_casa, row.blocks.forma_fuori].flatMap((b) => (b.enough ? b.results : []))
  const totals = games.filter((x) => x.ft).map((x) => x.ft!.split('-').reduce((t, n) => t + Number(n), 0))
  const over25 = totals.length ? totals.filter((t) => t >= 3).length / totals.length : null
  const xg = row.expected_goals?.total ?? null
  const alerts = [g?.alert ? 'avviso Under' : null, pt?.alert ? 'avviso PT' : null].filter(Boolean)
  return (
    <div className="order-last col-span-2 flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white px-2.5 py-2 @xl:order-none">
      <p className="text-center text-[11px] uppercase tracking-wide text-slate-400">Gol a gara · confronto</p>
      <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
        <Bar label="gol a gara (10)" value={g?.avg} text={dec1(g?.avg)} max={6} color="var(--c-brand)" />
        <Bar label="Over 2,5 (10)" value={over25} text={over25 == null ? 'n.d.' : `${Math.round(over25 * 100)}%`} max={1} color="var(--color-slate-600)" />
        <Bar label="gol PT (10)" value={pt?.avg} text={dec1(pt?.avg)} max={6} color="var(--color-slate-600)" />
        <Bar label="Under 1,5 PT (10)" value={pt ? pt.u15_pct / 100 : null} text={pt ? `${pt.u15_pct}%` : 'n.d.'} max={1} color="var(--color-slate-600)" />
        <Bar label="gol attesi Cecchino" value={xg} text={xg == null ? 'n.d.' : dec1(xg)} max={6} color={C.model.text} />
      </div>
      {row.expected_goals?.note ? (
        <p className="mt-0.5 text-center text-[11px] text-slate-500" data-testid="gol-attesi-nota">
          gol attesi {row.expected_goals.note}
        </p>
      ) : null}
      <p className="mt-1 text-center text-[12px]" style={alerts.length ? { color: C.warn.text } : undefined}>
        {alerts.length ? `ultime 10 gare · ${alerts.join(' · ')}` : 'ultime 10 gare · nessun avviso'}
      </p>
      <p className="mt-auto pt-1 text-center text-[11px]" style={{ color: C.cmd.text }}>
        calcolata {hhmm(row.computed_at)}
      </p>
    </div>
  )
}
