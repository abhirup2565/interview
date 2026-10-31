import { DataTableBadge } from '@/components/data-table'
import { formatUtc, STEP_STATUS_VARIANT, statusLabel } from '@/features/authorisation/status'
import { cn } from '@/lib/utils'
import type { RequestStep, StepStatus } from '@/services/api/authorisation'

const DOT_CLASS: Record<StepStatus, string> = {
  WAITING: 'border-slate-300 bg-white text-slate-400',
  PENDING: 'border-amber-400 bg-amber-50 text-amber-700',
  APPROVED: 'border-emerald-500 bg-emerald-500 text-white',
  REJECTED: 'border-red-500 bg-red-500 text-white',
  CANCELLED: 'border-slate-300 bg-slate-100 text-slate-400',
}

function decisionText(step: RequestStep) {
  const who = step.decided_by_name ?? step.decided_by
  const when = formatUtc(step.decided_at)
  if (step.status === 'APPROVED') return `Approved by ${who} on ${when}`
  if (step.status === 'REJECTED') return `Rejected by ${who} on ${when}`
  if (step.status === 'PENDING') return step.is_group ? 'Waiting for any one member to decide' : 'Waiting for a decision'
  if (step.status === 'WAITING') return 'Starts after the previous step is approved'
  return 'Not needed any more'
}

/** The steps of an approval request, top to bottom, with who decided and why. */
export function ApprovalTimeline({ steps, currentStepNo }: { steps: RequestStep[]; currentStepNo: number | null }) {
  return (
    <ol className="space-y-0" aria-label="Approval steps">
      {steps.map((step, index) => {
        const current = step.step_no === currentStepNo
        const last = index === steps.length - 1
        return (
          <li key={step.step_no} className="relative flex gap-4 pb-6 last:pb-0" aria-current={current ? 'step' : undefined}>
            {!last && <span aria-hidden="true" className="absolute top-8 left-[15px] h-[calc(100%-2rem)] w-px bg-slate-200" />}
            <span
              aria-hidden="true"
              className={cn(
                'relative z-10 flex size-8 shrink-0 items-center justify-center rounded-full border-2 text-xs font-semibold',
                DOT_CLASS[step.status],
              )}
            >
              {step.status === 'APPROVED' ? '✓' : step.status === 'REJECTED' ? '✕' : step.step_no}
            </span>
            <div
              className={cn(
                'min-w-0 flex-1 rounded-lg border px-4 py-3',
                current ? 'border-amber-300 bg-amber-50/50' : 'border-slate-200 bg-white',
              )}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-slate-900">
                  Step {step.step_no}: {step.approver_label}
                </span>
                {step.is_group && <span className="text-xs text-slate-500">any one member</span>}
                <span className="ml-auto">
                  <DataTableBadge variant={STEP_STATUS_VARIANT[step.status]}>{statusLabel(step.status)}</DataTableBadge>
                </span>
              </div>
              <p className="mt-1 text-sm text-slate-600">{decisionText(step)}</p>
              {step.comment && (
                <blockquote className="mt-2 border-l-2 border-slate-300 pl-3 text-sm whitespace-pre-line text-slate-700">
                  {step.comment}
                </blockquote>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}
