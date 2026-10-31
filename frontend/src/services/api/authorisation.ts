import { apiDelete, apiGet, apiGetList, apiPatch, apiPost, apiPut } from '@/services/api/client'
import type { Audit } from '@/services/api/types'

// ---------- Configuration ----------

export interface Authoriser extends Audit {
  id: number
  employee_id: string
  name: string
  department: string
  is_active: boolean
}

export interface AuthoriserGroupMember {
  authoriser_id: number
  employee_id: string
  name: string
  department: string
  /** Can approve now: active authoriser and active user. */
  is_active: boolean
}

export interface AuthoriserGroup extends Audit {
  id: number
  code: string
  description: string | null
  members: AuthoriserGroupMember[]
  active_member_count: number
}

export interface TemplateStep {
  id: number
  step_no: number
  is_group: boolean
  authoriser_group_id: number | null
  authoriser_group_code: string | null
  authoriser_id: number | null
  authoriser_name: string | null
  /** "HR_MANAGERS" or "Asha (EMP010)" */
  approver_label: string
}

export interface AuthorisationTemplate extends Audit {
  id: number
  code: string
  description: string | null
  steps: TemplateStep[]
}

/** Who approves a step: a group (any one member) or one authoriser. */
export type StepTarget =
  | { is_group: true; authoriser_group_id: number; authoriser_id?: null }
  | { is_group: false; authoriser_id: number; authoriser_group_id?: null }

// ---------- Approval requests ----------

export type RequestStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED'
export type StepStatus = 'WAITING' | 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED'

export interface RequestStep {
  step_no: number
  is_group: boolean
  approver_label: string
  status: StepStatus
  decided_by: string | null
  decided_by_name: string | null
  decided_at: string | null
  comment: string | null
}

export interface AuthorisationRequest extends Audit {
  id: number
  template_code: string
  entity_type: string
  entity_id: string
  status: RequestStatus
  current_step_no: number | null
  completed_at: string | null
  requested_by: string | null
  requested_by_name: string | null
  steps: RequestStep[]
  /** Whether the signed-in user can approve or reject the current step now. */
  can_decide: boolean
}

export interface RequestCreate {
  template_code: string
  entity_type: string
  entity_id: string
}

const items = async <T>(promise: Promise<{ items: T[] }>) => (await promise).items
const templateUrl = (id: number) => `/authorisation-templates/${id}`
const requestUrl = (id: number) => `/authorisation-requests/${id}`

export const authorisationApi = {
  // Authorisers
  listAuthorisers: () => items(apiGetList<Authoriser>('/authorisers')),
  createAuthoriser: (body: { employee_id: string; department: string }) => apiPost<Authoriser>('/authorisers', body),
  updateAuthoriser: (id: number, changes: { department?: string; is_active?: boolean }) =>
    apiPatch<Authoriser>(`/authorisers/${id}`, changes),
  deleteAuthoriser: (id: number) => apiDelete(`/authorisers/${id}`),

  // Groups
  listGroups: () => items(apiGetList<AuthoriserGroup>('/authoriser-groups')),
  createGroup: (body: { code: string; description?: string | null }) => apiPost<AuthoriserGroup>('/authoriser-groups', body),
  updateGroup: (id: number, changes: { code?: string; description?: string | null }) =>
    apiPatch<AuthoriserGroup>(`/authoriser-groups/${id}`, changes),
  deleteGroup: (id: number) => apiDelete(`/authoriser-groups/${id}`),
  addMember: (groupId: number, authoriserId: number) =>
    apiPost<AuthoriserGroup>(`/authoriser-groups/${groupId}/members`, { authoriser_id: authoriserId }),
  removeMember: (groupId: number, authoriserId: number) =>
    apiDelete<AuthoriserGroup>(`/authoriser-groups/${groupId}/members/${authoriserId}`),

  // Templates and steps (step calls return the whole template)
  listTemplates: () => items(apiGetList<AuthorisationTemplate>('/authorisation-templates')),
  createTemplate: (body: { code: string; description?: string | null }) =>
    apiPost<AuthorisationTemplate>('/authorisation-templates', body),
  updateTemplate: (id: number, changes: { code?: string; description?: string | null }) =>
    apiPatch<AuthorisationTemplate>(templateUrl(id), changes),
  deleteTemplate: (id: number) => apiDelete(templateUrl(id)),
  addStep: (templateId: number, target: StepTarget & { position?: number }) =>
    apiPost<AuthorisationTemplate>(`${templateUrl(templateId)}/steps`, target),
  updateStep: (templateId: number, stepId: number, target: StepTarget) =>
    apiPatch<AuthorisationTemplate>(`${templateUrl(templateId)}/steps/${stepId}`, target),
  removeStep: (templateId: number, stepId: number) =>
    apiDelete<AuthorisationTemplate>(`${templateUrl(templateId)}/steps/${stepId}`),
  reorderSteps: (templateId: number, stepIds: number[]) =>
    apiPut<AuthorisationTemplate>(`${templateUrl(templateId)}/steps/order`, { step_ids: stepIds }),

  // Requests
  listRequests: () => items(apiGetList<AuthorisationRequest>('/authorisation-requests')),
  inbox: () => items(apiGetList<AuthorisationRequest>('/authorisation-requests/inbox')),
  mine: () => items(apiGetList<AuthorisationRequest>('/authorisation-requests/mine')),
  getRequest: (id: number) => apiGet<AuthorisationRequest>(requestUrl(id)),
  startRequest: (body: RequestCreate) => apiPost<AuthorisationRequest>('/authorisation-requests', body),
  approve: (id: number, stepNo: number, comment?: string) =>
    apiPost<AuthorisationRequest>(`${requestUrl(id)}/approve`, { step_no: stepNo, comment: comment || null }),
  reject: (id: number, stepNo: number, comment: string) =>
    apiPost<AuthorisationRequest>(`${requestUrl(id)}/reject`, { step_no: stepNo, comment }),
  cancel: (id: number, reason?: string) =>
    apiPost<AuthorisationRequest>(`${requestUrl(id)}/cancel`, { reason: reason || null }),
}
