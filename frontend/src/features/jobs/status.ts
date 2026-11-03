import type { DataTableBadgeVariant } from '@/components/data-table'
import type { JobStatusCode, WorkMode } from '@/services/api/jobs'

export const JOB_STATUS_VARIANT: Record<JobStatusCode, DataTableBadgeVariant> = {
  DRAFT: 'default',
  PENDING_APPROVAL: 'warning',
  APPROVED: 'info',
  PUBLISHED: 'success',
  ON_HOLD: 'warning',
  CANCELLED: 'danger',
  ARCHIVED: 'default',
}

const STATUS_LABELS: Record<JobStatusCode, string> = {
  DRAFT: 'Draft',
  PENDING_APPROVAL: 'Pending approval',
  APPROVED: 'Approved',
  PUBLISHED: 'Published',
  ON_HOLD: 'On hold',
  CANCELLED: 'Cancelled',
  ARCHIVED: 'Archived',
}

export const JOB_STATUS_CODES = Object.keys(STATUS_LABELS) as JobStatusCode[]

export function jobStatusLabel(code: JobStatusCode): string {
  return STATUS_LABELS[code] ?? code
}

export const WORK_MODE_LABELS: Record<WorkMode, string> = {
  REMOTE: 'Remote',
  ONSITE: 'On-site',
  HYBRID: 'Hybrid',
}

const MONEY = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })

/** "₹10,00,000 – ₹18,00,000" (or a single amount when both ends match). */
export function formatSalary(min: string | number, max: string | number): string {
  const low = Number(min)
  const high = Number(max)
  if (!Number.isFinite(low) || !Number.isFinite(high)) return '—'
  return low === high ? MONEY.format(low) : `${MONEY.format(low)} – ${MONEY.format(high)}`
}

/** "JOB-2026-0001" for version 1, "JOB-2026-0001 · v2" after that. */
export function jobCodeLabel(job: { job_code: string; version: number }): string {
  return job.version > 1 ? `${job.job_code} · v${job.version}` : job.job_code
}
