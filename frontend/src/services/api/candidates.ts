import { apiGet, apiGetList, http } from '@/services/api/client'
import { filenameFromDisposition, saveBlob } from '@/services/api/jobs'
import type { Audit } from '@/services/api/types'

/** Candidates and applications are created from application mails only, so these are read-only. */

export type ApplicationStatusCode = 'RECEIVED'

export interface CandidateRef {
  id: number
  first_name: string
  last_name: string
  email: string
  phone: string
}

/** The CV screening's outcome (from the Screening service). A suggestion: a person decides. */
export interface ApplicationScreening {
  status: 'DONE' | 'UNREADABLE' | 'NO_CRITERIA' | 'FAILED'
  score: string | null // out of 100, e.g. "75.00"
  pass_mark: number | null
  suggestion: 'PASS' | 'BELOW' | null
  screened_at: string
}

/** The screening call's analysis (from the Screening service). A suggestion: a person decides. */
export interface ApplicationCall {
  status: 'DONE' | 'NO_TRANSCRIPT' | 'NO_CRITERIA' | 'FAILED'
  score: string | null // out of 100 over all selection criteria
  complete: boolean | null // false: the candidate stopped early
  analysed_at: string
}

export interface Application extends Audit {
  id: number
  candidate: CandidateRef
  job_id: number
  job_code: string
  job_title: string
  job_version: number
  status: ApplicationStatusCode
  status_name: string
  cv_filename: string
  inbound_email_id: number
  received_at: string
  /** null until the CV has been screened */
  screening: ApplicationScreening | null
  /** null until a screening call has been analysed */
  call: ApplicationCall | null
}

export interface CandidateApplication {
  id: number
  job_id: number
  job_code: string
  job_title: string
  status: ApplicationStatusCode
  status_name: string
  cv_filename: string
  received_at: string
}

export interface Candidate extends Audit, CandidateRef {
  source: 'EMAIL'
  applications: CandidateApplication[]
}

export interface PageParams {
  skip?: number
  limit?: number
  search?: string
}

export interface ApplicationListParams extends PageParams {
  jobCode?: string
  status?: ApplicationStatusCode
  /** the CV screening's suggestion */
  suggestion?: 'PASS' | 'BELOW'
  /** newest first (default), or highest screening score first */
  order?: 'newest' | 'score'
}

export const candidatesApi = {
  list: ({ skip, limit, search }: PageParams = {}) =>
    apiGetList<Candidate>('/candidates', { params: { skip, limit, search: search || undefined } }),
  get: (id: number) => apiGet<Candidate>(`/candidates/${id}`),
}

export const applicationsApi = {
  list: ({ skip, limit, search, jobCode, status, suggestion, order }: ApplicationListParams = {}) =>
    apiGetList<Application>('/applications', {
      params: {
        skip,
        limit,
        search: search || undefined,
        job_code: jobCode || undefined,
        status: status || undefined,
        suggestion: suggestion || undefined,
        order: order && order !== 'newest' ? order : undefined,
      },
    }),
  get: (id: number) => apiGet<Application>(`/applications/${id}`),
  /** Fetch the resume with the user's token and save it under the name the candidate sent. */
  downloadCv: async (id: number, fallbackName = 'resume.pdf') => {
    const response = await http.get<Blob>(`/applications/${id}/cv`, { responseType: 'blob' })
    const filename = filenameFromDisposition(response.headers['content-disposition'] as string | undefined, fallbackName)
    saveBlob(response.data, filename)
    return filename
  },
}
