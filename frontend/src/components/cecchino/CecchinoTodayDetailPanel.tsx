import type { CecchinoTodayDetailResponse } from '../../lib/cecchinoTodayApi'
import { AddToJournalButton } from '../analyst/AddToJournalButton'
import { CecchinoTodayDetailHeader } from './CecchinoTodayDetailHeader'
import { CecchinoV5Panel } from './CecchinoV5Panel'
import { todayCard, todayCardPadding, todaySkeleton } from './cecchinoTodayStyles'

type Props = {
  detail: CecchinoTodayDetailResponse
  loading?: boolean
}

export function CecchinoTodayDetailPlaceholder() {
  return (
    <div className={`${todayCard} ${todayCardPadding} flex min-h-[320px] flex-col items-center justify-center text-center`}>
      <p className="text-sm font-medium text-slate-700">Seleziona una partita dalla lista</p>
      <p className="mt-2 max-w-xs text-[13px] text-slate-500">Qui compare cosa ti propone la V5 per quella partita.</p>
    </div>
  )
}

export function CecchinoTodayDetailSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Caricamento dettaglio">
      <div className={`${todaySkeleton} h-36 w-full rounded-xl`} />
      <div className={`${todaySkeleton} h-48 w-full rounded-xl`} />
    </div>
  )
}

/**
 * Scheda partita di Cecchino Today: dal 05/12/2026 solo la V5. V2, V2.5, V3 e V3.2 sono congelate (nessun calcolo
 * a ogni clic); il Diario analisi continua a leggere i suoi dati come prima.
 */
export function CecchinoTodayDetailPanel({ detail, loading }: Props) {
  const todayFixtureId = detail.today_fixture_id ?? detail.id

  if (loading) {
    return <CecchinoTodayDetailSkeleton />
  }

  if (detail.status !== 'ok') {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-800">
        {detail.message ?? 'Dettaglio non disponibile.'}
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <CecchinoTodayDetailHeader detail={detail} />

      {todayFixtureId != null ? (
        <div className="flex justify-end">
          <AddToJournalButton todayFixtureId={todayFixtureId} source="today" tool={{ engine: 'V5' }} />
        </div>
      ) : null}

      {todayFixtureId != null ? <CecchinoV5Panel todayFixtureId={todayFixtureId} /> : null}
    </div>
  )
}
