import type { AuthorisationRequest, RequestStatus } from '@/services/api/authorisation'
import { apiGet, apiGetList, apiPatch, apiPost, apiPut, http } from '@/services/api/client'
import type { SelectionCriteriaType } from '@/services/api/questionBank'
import type { ApiResponse, Audit } from '@/services/api/types'

export type JobStatusCode =
  | 'DRAFT'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'PUBLISHED'
  | 'ON_HOLD'
  | 'CANCELLED'
  | 'ARCHIVED'
export type WorkMode = 'REMOTE' | 'ONSITE' | 'HYBRID'
/** What a job's status allows (the backend still checks the user's permissions). */
export type JobAction = 'edit' | 'submit' | 'withdraw' | 'publish' | 'hold' | 'resume' | 'cancel' | 'create_new_version'

export interface JobStatus {
  code: JobStatusCode
  name: string
}

export interface JobSummary extends Audit {
  id: number
  job_code: string
  version: number
  title: string
  status: JobStatus
  work_mode: WorkMode
  location: string | null
  vacancy: number
  /** Decimal values arrive as strings, e.g. "1000000.00". */
  salary_min: string
  salary_max: string
  has_jd: boolean
  authorisation_template_code: string
}

export interface JobCriteria {
  selection_criteria_id: number
  question: string
  type: SelectionCriteriaType
  expected_min: string | null
  expected_max: string | null
  expected_yes_no: boolean | null
  expected_answer: string | null
  weightage: number | null
}

/** One criterion of the job's resume criteria group, in group order. */
export interface JobResumeCriteria {
  resume_criteria_id: number
  question: string
  category: string
  type: SelectionCriteriaType
  /** False until the job's expected answer is saved (needed before approval). */
  is_set: boolean
  expected_min: string | null
  expected_max: string | null
  expected_yes_no: boolean | null
  expected_answer: string | null
  weightage: number | null
}

export interface Job extends JobSummary {
  working_days: number
  /** Questions are only attached to the job; answers come from elsewhere. */
  question_group: { id: number; code: string } | null
  selection_criteria: JobCriteria[]
  resume_criteria_group: { id: number; code: string } | null
  resume_criteria: JobResumeCriteria[]
  /** The resume score (out of 100) a CV needs to be suggested as Pass; required with resume criteria. */
  resume_pass_mark: number | null
  jd_filename: string | null
  authorisation_request_id: number | null
  is_editable: boolean
  allowed_actions: JobAction[]
}

export interface JobHistoryEntry {
  id: number
  outcome: RequestStatus
  outcome_comment: string | null
  submitted_by: string | null
  submitted_by_name: string | null
  submitted_at: string
  completed_at: string | null
  request: AuthorisationRequest
}

export interface JobFields {
  title: string
  salary_min: string
  salary_max: string
  vacancy: number
  working_days: number
  work_mode: WorkMode
  location: string | null
  question_group_id: number | null
  resume_criteria_group_id: number | null
  resume_pass_mark?: number | null
  authorisation_template_code: string | null
}

/** Expected answer for one criterion (which fields count depends on its type). */
export interface ExpectedValues {
  expected_min?: string | number | null
  expected_max?: string | number | null
  expected_yes_no?: boolean | null
  expected_answer?: string | null
  weightage?: number | null
}

export interface CriteriaItem extends ExpectedValues {
  selection_criteria_id: number
}

export interface ResumeCriteriaItem extends ExpectedValues {
  resume_criteria_id: number
}

export interface JobListParams {
  status?: JobStatusCode
  search?: string
  allVersions?: boolean
}

const jobUrl = (id: number) => `/jobs/${id}`

/** "attachment; filename*=UTF-8''v1_jd.pdf" → "v1_jd.pdf" */
export function filenameFromDisposition(header: string | undefined | null, fallback: string): string {
  if (!header) return fallback
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (encoded?.[1]) {
    try {
      return decodeURIComponent(encoded[1].trim())
    } catch {
      return encoded[1].trim()
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header)
  return plain?.[1]?.trim() || fallback
}

/** Hand a downloaded file to the browser under the given name. */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export const jobsApi = {
  list: async ({ status, search, allVersions }: JobListParams = {}) =>
    (
      await apiGetList<JobSummary>('/jobs', {
        params: { status: status || undefined, search: search || undefined, all_versions: allVersions || undefined },
      })
    ).items,
  get: (id: number) => apiGet<Job>(jobUrl(id)),
  versions: async (jobCode: string) =>
    (await apiGetList<JobSummary>(`/jobs/code/${encodeURIComponent(jobCode)}/versions`)).items,
  history: async (id: number) => (await apiGetList<JobHistoryEntry>(`${jobUrl(id)}/history`)).items,
  statuses: async () => (await apiGetList<JobStatus>('/job-statuses')).items,

  create: (fields: JobFields) => apiPost<Job>('/jobs', fields),
  update: (id: number, changes: Partial<JobFields>) => apiPatch<Job>(jobUrl(id), changes),
  setCriteria: (id: number, items: CriteriaItem[]) => apiPut<Job>(`${jobUrl(id)}/selection-criteria`, { items }),
  setResumeCriteria: (id: number, items: ResumeCriteriaItem[]) =>
    apiPut<Job>(`${jobUrl(id)}/resume-criteria`, { items }),

  uploadJd: async (id: number, file: File, onProgress?: (percent: number) => void) => {
    const form = new FormData()
    form.append('file', file)
    const response = await http.post<ApiResponse<Job>>(`${jobUrl(id)}/jd`, form, {
      // Let the browser set multipart/form-data with its boundary.
      headers: { 'Content-Type': undefined },
      onUploadProgress: (event) => {
        if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100))
      },
    })
    return response.data.data as Job
  },
  /** Fetch the JD with the user's token and save it under the server's file name. */
  downloadJd: async (id: number, fallbackName = 'job-description') => {
    const response = await http.get<Blob>(`${jobUrl(id)}/jd`, { responseType: 'blob' })
    const filename = filenameFromDisposition(response.headers['content-disposition'] as string | undefined, fallbackName)
    saveBlob(response.data, filename)
    return filename
  },

  submit: (id: number) => apiPost<Job>(`${jobUrl(id)}/submit`),
  withdraw: (id: number, reason?: string) => apiPost<Job>(`${jobUrl(id)}/withdraw`, { reason: reason || null }),
  publish: (id: number) => apiPost<Job>(`${jobUrl(id)}/publish`),
  hold: (id: number, reason?: string) => apiPost<Job>(`${jobUrl(id)}/hold`, { reason: reason || null }),
  resume: (id: number) => apiPost<Job>(`${jobUrl(id)}/resume`),
  cancel: (id: number, reason?: string) => apiPost<Job>(`${jobUrl(id)}/cancel`, { reason: reason || null }),
  createNewVersion: (id: number) => apiPost<Job>(`${jobUrl(id)}/new-version`),
}
