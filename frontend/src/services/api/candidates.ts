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
}

export const candidatesApi = {
  list: ({ skip, limit, search }: PageParams = {}) =>
    apiGetList<Candidate>('/candidates', { params: { skip, limit, search: search || undefined } }),
  get: (id: number) => apiGet<Candidate>(`/candidates/${id}`),
}

export const applicationsApi = {
  list: ({ skip, limit, search, jobCode, status }: ApplicationListParams = {}) =>
    apiGetList<Application>('/applications', {
      params: { skip, limit, search: search || undefined, job_code: jobCode || undefined, status: status || undefined },
    }),
  /** Fetch the resume with the user's token and save it under the name the candidate sent. */
  downloadCv: async (id: number, fallbackName = 'resume.pdf') => {
    const response = await http.get<Blob>(`/applications/${id}/cv`, { responseType: 'blob' })
    const filename = filenameFromDisposition(response.headers['content-disposition'] as string | undefined, fallbackName)
    saveBlob(response.data, filename)
    return filename
  },
}
