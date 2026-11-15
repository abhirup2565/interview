import { Link } from 'react-router'

import { DataTableBadge } from '@/components/data-table'
import { ANALYSIS_STATUS_LABELS, ANALYSIS_STATUS_VARIANT } from '@/features/calls/status'
import { formatPoints } from '@/features/screening/status'
import type { Application } from '@/services/api/candidates'

/** An application's screening call in a table: "62.5 / 100", why there's no score, or "Invite…". Links to the call page. */
export function CallCell({ application }: { application: Pick<Application, 'id' | 'call'> }) {
  const call = application.call
  const to = `/applications/${application.id}/call`
  const stop = (event: React.MouseEvent) => event.stopPropagation()

  if (call === null) {
    return (
      <Link to={to} onClick={stop} className="text-sm text-brand-700 hover:underline">
        Invite / status
      </Link>
    )
  }
  if (call.status !== 'DONE' || call.score === null) {
    return (
      <Link to={to} onClick={stop} className="hover:underline">
        <DataTableBadge variant={ANALYSIS_STATUS_VARIANT[call.status]}>{ANALYSIS_STATUS_LABELS[call.status]}</DataTableBadge>
      </Link>
    )
  }
  return (
    <Link
      to={to}
      onClick={stop}
      className="inline-flex items-center gap-2 whitespace-nowrap hover:underline"
      aria-label={`Call score ${formatPoints(call.score)}${call.complete === false ? ', call not finished' : ''}`}
    >
      <span className="font-medium text-slate-900 tabular-nums">{formatPoints(call.score)}</span>
      <span className="text-xs text-slate-500">/ 100</span>
      {call.complete === false && <DataTableBadge variant="warning">Partial</DataTableBadge>}
    </Link>
  )
}
