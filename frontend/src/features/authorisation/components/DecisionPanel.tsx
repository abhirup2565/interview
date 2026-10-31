import { useId, useState } from 'react'

import { Button } from '@/components/common/Button'
import { useApprove, useReject } from '@/features/authorisation/hooks'
import { friendlyError } from '@/lib/api-errors'
import type { AuthorisationRequest } from '@/services/api/authorisation'

const MAX_COMMENT = 1000

/**
 * Approve or reject the current step. Shown only when the API says the viewer
 * can decide. The step number shown is sent along, so if someone else decided
 * it first the server answers "already decided" instead of acting on the next step.
 */
export function DecisionPanel({ request }: { request: AuthorisationRequest }) {
  const commentId = useId()
  const [comment, setComment] = useState('')
  const approve = useApprove()
  const reject = useReject()
  const stepNo = request.current_step_no
  const step = request.steps.find((item) => item.step_no === stepNo)
  if (stepNo === null || !step) return null

  const busy = approve.isPending || reject.isPending
  const error = approve.error ?? reject.error
  const hasComment = comment.trim().length > 0

  const onApprove = () => {
    reject.reset()
    approve.mutate({ id: request.id, stepNo, comment: comment.trim() || undefined })
  }
  const onReject = () => {
    approve.reset()
    reject.mutate({ id: request.id, stepNo, comment: comment.trim() })
  }

  return (
    <section aria-labelledby={`${commentId}-title`} className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/60 p-5">
      <div>
        <h2 id={`${commentId}-title`} className="text-base font-semibold text-slate-900">
          Your decision: step {stepNo} ({step.approver_label})
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Approving moves the request to the next step. Rejecting ends the request; the requester can start a new one.
        </p>
      </div>

      <div className="space-y-1.5">
        <label htmlFor={commentId} className="block text-sm font-medium text-slate-700">
          Comment <span className="font-normal text-slate-500">(required to reject)</span>
        </label>
        <textarea
          id={commentId}
          rows={3}
          maxLength={MAX_COMMENT}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
          readOnly={busy}
          className="block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
          placeholder="Add a note for the requester and later approvers"
        />
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {friendlyError(error, 'decide this step')}
        </p>
      )}

      <div className="flex flex-wrap justify-end gap-2">
        <Button
          variant="secondary"
          className="border-red-300 text-red-700 hover:bg-red-50"
          disabled={!hasComment || busy}
          isLoading={reject.isPending}
          title={hasComment ? undefined : 'Add a comment to reject'}
          onClick={onReject}
        >
          Reject
        </Button>
        <Button disabled={busy} isLoading={approve.isPending} onClick={onApprove}>
          Approve step {stepNo}
        </Button>
      </div>
    </section>
  )
}
