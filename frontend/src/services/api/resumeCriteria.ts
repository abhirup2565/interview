import { apiDelete, apiGetList, apiPatch, apiPost, apiPut } from '@/services/api/client'
import type { SelectionCriteriaType } from '@/services/api/questionBank'
import type { Audit } from '@/services/api/types'

export interface ResumeCategory extends Audit {
  id: number
  category: string
}

export interface ResumeCriterion extends Audit {
  id: number
  question: string
  type: SelectionCriteriaType
  resume_criteria_category_id: number
  category: string
}

export interface ResumeGroupItem {
  resume_criteria_id: number
  question: string
  category: string
  type: SelectionCriteriaType
  sort_order: number
}

export interface ResumeGroup extends Audit {
  id: number
  code: string
  description: string | null
  /** In display order. */
  criteria: ResumeGroupItem[]
}

export interface ResumeCriterionChanges {
  question?: string
  type?: SelectionCriteriaType
  resume_criteria_category_id?: number
}

const items = async <T>(promise: Promise<{ items: T[] }>) => (await promise).items
const groupUrl = (id: number) => `/resume-criteria-groups/${id}`

export const resumeCriteriaApi = {
  listCategories: () => items(apiGetList<ResumeCategory>('/resume-criteria-categories')),
  createCategory: (category: string) => apiPost<ResumeCategory>('/resume-criteria-categories', { category }),
  updateCategory: (id: number, category: string) =>
    apiPatch<ResumeCategory>(`/resume-criteria-categories/${id}`, { category }),
  deleteCategory: (id: number) => apiDelete(`/resume-criteria-categories/${id}`),

  listCriteria: () => items(apiGetList<ResumeCriterion>('/resume-criteria')),
  createCriterion: (body: Required<ResumeCriterionChanges>) => apiPost<ResumeCriterion>('/resume-criteria', body),
  updateCriterion: (id: number, changes: ResumeCriterionChanges) =>
    apiPatch<ResumeCriterion>(`/resume-criteria/${id}`, changes),
  deleteCriterion: (id: number) => apiDelete(`/resume-criteria/${id}`),

  listGroups: () => items(apiGetList<ResumeGroup>('/resume-criteria-groups')),
  createGroup: (body: { code: string; description?: string | null }) =>
    apiPost<ResumeGroup>('/resume-criteria-groups', body),
  updateGroup: (id: number, changes: { code?: string; description?: string | null }) =>
    apiPatch<ResumeGroup>(groupUrl(id), changes),
  deleteGroup: (id: number) => apiDelete(groupUrl(id)),
  addGroupCriterion: (groupId: number, criterionId: number) =>
    apiPost<ResumeGroup>(`${groupUrl(groupId)}/criteria`, { resume_criteria_id: criterionId }),
  removeGroupCriterion: (groupId: number, criterionId: number) =>
    apiDelete<ResumeGroup>(`${groupUrl(groupId)}/criteria/${criterionId}`),
  reorderGroup: (groupId: number, criterionIds: number[]) =>
    apiPut<ResumeGroup>(`${groupUrl(groupId)}/criteria/order`, { resume_criteria_ids: criterionIds }),
}
