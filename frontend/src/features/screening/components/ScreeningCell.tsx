import { Link } from 'react-router'

import { DataTableBadge } from '@/components/data-table'
import {
  formatPoints,
  SCREENING_STATUS_LABELS,
  SCREENING_STATUS_VARIANT,
  SUGGESTION_LABELS,
  SUGGESTION_VARIANT,
} from '@/features/screening/status'
import type { Application } from '@/services/api/candidates'

/** An application's CV screening in a table: "75 / 60  Pass", or why there's no score. Links to the detail. */
export function ScreeningCell({ application }: { application: Pick<Application, 'id' | 'screening'> }) {
  const screening = application.screening
  const to = `/applications/${application.id}/screening`

  if (screening === null) {
    return (
      <Link to={to} onClick={(event) => event.stopPropagation()} className="text-sm text-slate-400 hover:underline">
        Not screened yet
      </Link>
    )
  }
  if (screening.status !== 'DONE') {
    return (
      <Link to={to} onClick={(event) => event.stopPropagation()} className="hover:underline">
        <DataTableBadge variant={SCREENING_STATUS_VARIANT[screening.status]}>{SCREENING_STATUS_LABELS[screening.status]}</DataTableBadge>
      </Link>
    )
  }
  return (
    <Link
      to={to}
      onClick={(event) => event.stopPropagation()}
      className="inline-flex items-center gap-2 whitespace-nowrap hover:underline"
      aria-label={`Screening score ${formatPoints(screening.score)}${screening.suggestion ? `, ${SUGGESTION_LABELS[screening.suggestion]}` : ''}`}
    >
      <span className="font-medium text-slate-900 tabular-nums">{formatPoints(screening.score)}</span>
      {screening.pass_mark !== null && <span className="text-xs text-slate-500">/ {screening.pass_mark}</span>}
      {screening.suggestion && (
        <DataTableBadge variant={SUGGESTION_VARIANT[screening.suggestion]}>{SUGGESTION_LABELS[screening.suggestion]}</DataTableBadge>
      )}
    </Link>
  )
}
