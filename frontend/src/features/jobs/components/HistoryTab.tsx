import { Link } from 'react-router'

import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { ApprovalTimeline } from '@/features/authorisation/components/ApprovalTimeline'
import { formatUtc, REQUEST_STATUS_VARIANT, statusLabel } from '@/features/authorisation/status'
import { ErrorAlert } from '@/features/jobs/components/fields'
import { friendlyError } from '@/lib/api-errors'
import type { JobHistoryEntry } from '@/services/api/jobs'

interface HistoryTabProps {
  entries: JobHistoryEntry[] | undefined
  isPending: boolean
  error: unknown
}

/** Every approval attempt of this version, newest first, with each step's decision. */
export function HistoryTab({ entries, isPending, error }: HistoryTabProps) {
  if (isPending) {
    return (
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Spinner /> Loading history…
      </div>
    )
  }
  if (error) return <ErrorAlert>{friendlyError(error, 'view job history')}</ErrorAlert>
  if (!entries?.length) {
    return <p className="rounded-lg border border-slate-200 bg-white p-5 text-sm text-slate-600">Not sent for approval yet.</p>
  }

  return (
    <ol className="space-y-4" aria-label="Approval attempts">
      {[...entries].reverse().map((entry, index) => (
        <li key={entry.id} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Attempt {entries.length - index} · {entry.request.template_code}
              </h3>
              <p className="text-sm text-slate-500">
                Sent by {entry.submitted_by_name ?? entry.submitted_by} on {formatUtc(entry.submitted_at)}
                {entry.completed_at && ` · finished ${formatUtc(entry.completed_at)}`}
              </p>
              {entry.outcome_comment && <p className="mt-1 text-sm text-slate-700">“{entry.outcome_comment}”</p>}
            </div>
            <div className="flex items-center gap-3">
              <DataTableBadge variant={REQUEST_STATUS_VARIANT[entry.outcome]}>{statusLabel(entry.outcome)}</DataTableBadge>
              <Link to={`/approvals/${entry.request.id}`} className="text-sm font-medium text-brand-700 hover:underline">
                Open request
              </Link>
            </div>
          </div>
          <ApprovalTimeline steps={entry.request.steps} currentStepNo={entry.request.current_step_no} />
        </li>
      ))}
    </ol>
  )
}
