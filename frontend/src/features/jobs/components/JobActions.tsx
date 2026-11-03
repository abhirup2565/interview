import { useState } from 'react'
import { useNavigate } from 'react-router'

import { Button } from '@/components/common/Button'
import { ErrorAlert } from '@/features/jobs/components/fields'
import {
  useCancelJob,
  useCreateJobVersion,
  useHoldJob,
  usePublishJob,
  useResumeJob,
  useSubmitJob,
  useWithdrawJob,
} from '@/features/jobs/hooks'
import { friendlyError } from '@/lib/api-errors'
import type { Job, JobAction } from '@/services/api/jobs'
import { ACTION_SPECS } from '@/features/jobs/actions'

const ORDER = Object.keys(ACTION_SPECS) as JobAction[]

/** The lifecycle buttons a job's status allows. The backend still checks permissions (403 → message). */
export function JobActions({ job }: { job: Job }) {
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState<JobAction | null>(null)
  const [reason, setReason] = useState('')
  const submit = useSubmitJob()
  const withdraw = useWithdrawJob()
  const publish = usePublishJob()
  const hold = useHoldJob()
  const resume = useResumeJob()
  const cancel = useCancelJob()
  const newVersion = useCreateJobVersion()
  const [failure, setFailure] = useState<string | null>(null)
  const [running, setRunning] = useState<JobAction | null>(null)

  const actions = ORDER.filter((action) => job.allowed_actions.includes(action))
  if (actions.length === 0) return null

  const run = async (action: JobAction) => {
    const spec = ACTION_SPECS[action]!
    const why = reason.trim() || undefined
    setFailure(null)
    setRunning(action)
    try {
      if (action === 'submit') await submit.mutateAsync(job.id)
      else if (action === 'withdraw') await withdraw.mutateAsync({ id: job.id, reason: why })
      else if (action === 'publish') await publish.mutateAsync(job.id)
      else if (action === 'hold') await hold.mutateAsync({ id: job.id, reason: why })
      else if (action === 'resume') await resume.mutateAsync(job.id)
      else if (action === 'cancel') await cancel.mutateAsync({ id: job.id, reason: why })
      else if (action === 'create_new_version') {
        const created = await newVersion.mutateAsync(job.id)
        navigate(`/jobs/${created.id}`)
      }
      setConfirming(null)
      setReason('')
    } catch (error) {
      setFailure(friendlyError(error, spec.permission))
    } finally {
      setRunning(null)
    }
  }

  const spec = confirming ? ACTION_SPECS[confirming] : undefined
  return (
    <div className="space-y-3">
      {spec?.confirm && confirming ? (
        <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4" role="group" aria-label={spec.label}>
          <p className="text-sm font-medium text-slate-900">{spec.confirm.question}</p>
          {spec.confirm.reason && (
            <label className="block space-y-1.5">
              <span className="block text-sm text-slate-700">Reason (optional)</span>
              <input
                value={reason}
                maxLength={1000}
                onChange={(event) => setReason(event.target.value)}
                className="block h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-100 focus:outline-none"
              />
            </label>
          )}
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              disabled={running !== null}
              onClick={() => {
                setConfirming(null)
                setReason('')
                setFailure(null)
              }}
            >
              Back
            </Button>
            <Button
              isLoading={running === confirming}
              className={spec.variant === 'danger' ? 'bg-red-600 hover:bg-red-700' : undefined}
              onClick={() => void run(confirming)}
            >
              {spec.confirm.confirmLabel}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap justify-end gap-2">
          {actions.map((action) => {
            const item = ACTION_SPECS[action]!
            return (
              <Button
                key={action}
                variant={item.variant === 'primary' ? 'primary' : 'secondary'}
                className={item.variant === 'danger' ? 'border-red-200 text-red-700 hover:bg-red-50' : undefined}
                isLoading={running === action}
                disabled={running !== null}
                onClick={() => {
                  setFailure(null)
                  if (item.confirm) setConfirming(action)
                  else void run(action)
                }}
              >
                {item.label}
              </Button>
            )
          })}
        </div>
      )}
      {failure && <ErrorAlert>{failure}</ErrorAlert>}
    </div>
  )
}
