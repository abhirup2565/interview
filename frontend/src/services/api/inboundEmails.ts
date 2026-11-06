import { apiGet, apiGetList } from '@/services/api/client'
import type { PageParams } from '@/services/api/candidates'
import type { Audit } from '@/services/api/types'

/**
 * The Notification service's API (application mails). It's a separate service: the API gateway
 * sends /api/notification/... to it, as it sends /api/recruitment/... to Recruitment. The same
 * axios instance is used, so the token and its refresh work as for Recruitment; Notification
 * checks the same token.
 */
export const NOTIFICATION_BASE_URL: string = import.meta.env.VITE_NOTIFICATION_API_BASE_URL ?? '/api/notification/v1'

export type InboundEmailStatus = 'FORWARDED' | 'ACCEPTED' | 'DUPLICATE' | 'REJECTED'

export interface InboundEmail extends Audit {
  id: number
  message_id: string
  from_address: string
  subject: string
  received_at: string
  job_code: string | null
  first_name: string | null
  last_name: string | null
  phone: string | null
  cv_filename: string | null
  status: InboundEmailStatus
  reason: string | null
  candidate_id: number | null
  application_id: number | null
  decided_at: string | null
}

export interface InboundEmailListParams extends PageParams {
  status?: InboundEmailStatus
  jobCode?: string
}

const config = { baseURL: NOTIFICATION_BASE_URL }

export const inboundEmailsApi = {
  list: ({ skip, limit, search, status, jobCode }: InboundEmailListParams = {}) =>
    apiGetList<InboundEmail>('/inbound-emails', {
      ...config,
      params: { skip, limit, search: search || undefined, status: status || undefined, job_code: jobCode || undefined },
    }),
  get: (id: number) => apiGet<InboundEmail>(`/inbound-emails/${id}`, config),
}
