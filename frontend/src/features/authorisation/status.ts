import type { DataTableBadgeVariant } from '@/components/data-table'
import type { AuthorisationRequest, RequestStatus, StepStatus } from '@/services/api/authorisation'

export const REQUEST_STATUS_VARIANT: Record<RequestStatus, DataTableBadgeVariant> = {
  PENDING: 'warning',
  APPROVED: 'success',
  REJECTED: 'danger',
  CANCELLED: 'default',
}

export const STEP_STATUS_VARIANT: Record<StepStatus, DataTableBadgeVariant> = {
  WAITING: 'default',
  PENDING: 'warning',
  APPROVED: 'success',
  REJECTED: 'danger',
  CANCELLED: 'default',
}

/** "Pending", "Approved"… */
export function statusLabel(status: RequestStatus | StepStatus): string {
  return status.charAt(0) + status.slice(1).toLowerCase()
}

/** "2 of 3 · FINANCE_MANAGERS", or null once the request is finished. */
export function currentStepLabel(request: AuthorisationRequest): string | null {
  if (request.current_step_no === null) return null
  const step = request.steps.find((item) => item.step_no === request.current_step_no)
  return `${request.current_step_no} of ${request.steps.length}${step ? ` · ${step.approver_label}` : ''}`
}

/** "JOB 42" */
export function recordLabel(request: Pick<AuthorisationRequest, 'entity_type' | 'entity_id'>): string {
  return `${request.entity_type} ${request.entity_id}`
}

const DATE_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** API times are UTC without a zone marker; show them in the viewer's time zone. */
export function formatUtc(value: string | null): string | null {
  if (!value) return null
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`)
  return Number.isNaN(date.getTime()) ? value : DATE_TIME.format(date)
}
