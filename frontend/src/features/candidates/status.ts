import type { DataTableBadgeVariant } from '@/components/data-table'
import type { ApplicationStatusCode } from '@/services/api/candidates'
import type { InboundEmailStatus } from '@/services/api/inboundEmails'

export const APPLICATION_STATUS_VARIANT: Record<ApplicationStatusCode, DataTableBadgeVariant> = {
  RECEIVED: 'info',
}

export const MAIL_STATUS_VARIANT: Record<InboundEmailStatus, DataTableBadgeVariant> = {
  FORWARDED: 'warning',
  ACCEPTED: 'success',
  DUPLICATE: 'default',
  REJECTED: 'danger',
}

const MAIL_STATUS_LABELS: Record<InboundEmailStatus, string> = {
  FORWARDED: 'Processing',
  ACCEPTED: 'Accepted',
  DUPLICATE: 'Duplicate',
  REJECTED: 'Rejected',
}

export const MAIL_STATUS_CODES = Object.keys(MAIL_STATUS_LABELS) as InboundEmailStatus[]

/** FORWARDED is shown as "Processing": the mail is fine and Recruitment is deciding. */
export function mailStatusLabel(status: InboundEmailStatus): string {
  return MAIL_STATUS_LABELS[status] ?? status
}

/** "Asha Rao", or null when the mail had no usable name. */
export function personName(person: { first_name: string | null; last_name: string | null }): string | null {
  const name = [person.first_name, person.last_name].filter(Boolean).join(' ')
  return name || null
}
