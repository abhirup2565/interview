import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { Button } from '@/components/common/Button'
import { Spinner } from '@/components/common/Spinner'
import { DataTableBadge } from '@/components/data-table'
import { useCurrentUser } from '@/features/auth/hooks'
import { ApprovalTimeline } from '@/features/authorisation/components/ApprovalTimeline'
import { DecisionPanel } from '@/features/authorisation/components/DecisionPanel'
import { useAuthorisationRequest, useCancelRequest } from '@/features/authorisation/hooks'
import { formatUtc, recordLabel, REQUEST_STATUS_VARIANT, statusLabel } from '@/features/authorisation/status'
import { friendlyError } from '@/lib/api-errors'
import { ApiError } from '@/services/api/client'
import type { AuthorisationRequest } from '@/services/api/authorisation'

function BackLink() {
  return (
    <Link to="/approvals" className="text-sm font-medium text-brand-700 hover:underline">
      ← Back to approvals
    </Link>
  )
}

/** Withdraw a pending request, after an inline confirmation. */
function CancelRequest({ request }: { request: AuthorisationRequest }) {
  const [confirming, setConfirming] = useState(false)
  const [reason, setReason] = useState('')
  const cancel = useCancelRequest()

  if (!confirming) {
    return (
      <Button variant="secondary" onClick={() => setConfirming(true)}>
        Cancel request
      </Button>
    )
  }
  return (
    <div className="w-full space-y-3 rounded-xl border border-slate-200 bg-white p-4" role="group" aria-label="Cancel request">
      <p className="text-sm font-medium text-slate-900">Cancel this request? Pending and later steps are cancelled.</p>
      <label className="block space-y-1.5">
        <span className="block text-sm text-slate-700">Reason (optional)</span>
        <input
          value={reason}
          maxLength={1000}
          onChange={(event) => setReason(event.target.value)}
          className="block h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
        />
      </label>
      {cancel.isError && (
        <p role="alert" className="text-sm text-red-700">
          {friendlyError(cancel.error, 'cancel this request')}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="ghost" disabled={cancel.isPending} onClick={() => setConfirming(false)}>
          Keep request
        </Button>
        <Button
          isLoading={cancel.isPending}
          className="bg-red-600 hover:bg-red-700"
          onClick={() => cancel.mutate({ id: request.id, reason: reason.trim() || undefined })}
        >
          Confirm cancel
        </Button>
      </div>
    </div>
  )
}

export function RequestDetailPage() {
  const requestId = Number(useParams().requestId)
  const query = useAuthorisationRequest(requestId)
  const { data: me } = useCurrentUser()

  if (!Number.isInteger(requestId) || requestId <= 0) {
    return <PageMessage text="This approval request doesn't exist." />
  }
  if (query.isPending) {
    return (
      <div className="flex items-center gap-2 text-slate-500">
        <Spinner /> Loading the request…
      </div>
    )
  }
  if (query.isError) {
    const notFound = query.error instanceof ApiError && query.error.status === 404
    return <PageMessage text={notFound ? "This approval request doesn't exist." : friendlyError(query.error, 'view this request')} />
  }

  const request = query.data
  const isRequester = me?.employee_id === request.requested_by
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <BackLink />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            {recordLabel(request)} <span className="text-slate-400">·</span> {request.template_code}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Request #{request.id} · requested by {request.requested_by_name ?? request.requested_by} on{' '}
            {formatUtc(request.created_at)}
            {request.completed_at && ` · finished ${formatUtc(request.completed_at)}`}
          </p>
        </div>
        <DataTableBadge variant={REQUEST_STATUS_VARIANT[request.status]}>{statusLabel(request.status)}</DataTableBadge>
      </div>

      {request.can_decide && <DecisionPanel key={`${request.id}-${request.current_step_no}`} request={request} />}

      <section aria-label="Steps" className="rounded-xl border border-slate-200 bg-white p-5">
        <ApprovalTimeline steps={request.steps} currentStepNo={request.current_step_no} />
      </section>

      {request.status === 'PENDING' && (
        <div className="flex flex-wrap items-center justify-end gap-3">
          {!isRequester && (
            <p className="text-sm text-slate-500">Only the requester or an administrator can cancel.</p>
          )}
          <CancelRequest request={request} />
        </div>
      )}
    </div>
  )
}

function PageMessage({ text }: { text: string }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <BackLink />
      <div role="alert" className="rounded-lg border border-slate-200 bg-white p-6 text-slate-700">
        {text}
      </div>
    </div>
  )
}
