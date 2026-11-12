import { apiGet, apiGetList, apiPost } from '@/services/api/client'
import type { PageParams } from '@/services/api/candidates'
import type { SelectionCriteriaType } from '@/services/api/questionBank'
import type { Audit } from '@/services/api/types'

/**
 * The Screening service's API: each application's CV checked against its job's resume criteria.
 * A separate service behind the gateway (/api/screening/...), reached with the same token.
 * The scores are suggestions: a person decides.
 */
export const SCREENING_BASE_URL: string = import.meta.env.VITE_SCREENING_API_BASE_URL ?? '/api/screening/v1'

/** PENDING: waiting to run (or to retry). The others are final. */
export type ScreeningStatus = 'PENDING' | 'DONE' | 'UNREADABLE' | 'NO_CRITERIA' | 'FAILED'
export type Suggestion = 'PASS' | 'BELOW'
export type CriterionOutcome = 'MET' | 'PARTLY_MET' | 'NOT_MET' | 'NOT_FOUND' | 'NOT_REQUIRED'

export interface Screening extends Audit {
  id: number
  application_id: number
  job_id: number
  job_code: string
  status: ScreeningStatus
  score: string | null // out of 100, e.g. "75.00"
  pass_mark: number | null
  suggestion: Suggestion | null // none without a pass mark
  reason: string | null // why there's no score
  model: string | null
  attempts: number
  next_attempt_at: string | null
  completed_at: string | null
}

export interface ScreeningResult {
  resume_criteria_id: number
  category: string
  question: string
  type: SelectionCriteriaType
  expected_min: string | null
  expected_max: string | null
  expected_yes_no: boolean | null
  expected_answer: string | null
  weightage: number | null
  outcome: CriterionOutcome
  found: string | null
  evidence: string | null // a quote from the CV (names and contacts removed)
  note: string | null // e.g. "above range (12)"
  points: string
}

export interface ScreeningDetail extends Screening {
  results: ScreeningResult[]
}

export interface ScreeningListParams extends PageParams {
  applicationId?: number
  jobCode?: string
  status?: ScreeningStatus
  suggestion?: Suggestion
}

const config = { baseURL: SCREENING_BASE_URL }

export const screeningsApi = {
  list: ({ skip, limit, applicationId, jobCode, status, suggestion }: ScreeningListParams = {}) =>
    apiGetList<Screening>('/screenings', {
      ...config,
      params: { skip, limit, application_id: applicationId, job_code: jobCode || undefined, status, suggestion },
    }),
  get: (id: number) => apiGet<ScreeningDetail>(`/screenings/${id}`, config),
  /** The application's screening (one per application), or null if it hasn't been queued yet. */
  forApplication: async (applicationId: number): Promise<ScreeningDetail | null> => {
    const { items } = await screeningsApi.list({ applicationId, limit: 1 })
    return items.length ? screeningsApi.get(items[0].id) : null
  },
  rerun: (id: number) => apiPost<ScreeningDetail>(`/screenings/${id}/rerun`, undefined, config),
}
