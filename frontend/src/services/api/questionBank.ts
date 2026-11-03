import { apiDelete, apiGet, apiGetList, apiPatch, apiPost, apiPut } from '@/services/api/client'
import type { Audit } from '@/services/api/types'

export interface QuestionCategory extends Audit {
  id: number
  category: string
}

export interface Question extends Audit {
  id: number
  question: string
  question_category_id: number
  category: string
}

export interface GroupQuestion {
  question_id: number
  question: string
  category: string
  sort_order: number
}

export interface QuestionGroup extends Audit {
  id: number
  code: string
  description: string | null
  /** In display order. */
  questions: GroupQuestion[]
}

export type SelectionCriteriaType = 'WEIGHTED' | 'RANGE' | 'YES_NO'

export interface SelectionCriterion extends Audit {
  id: number
  question: string
  type: SelectionCriteriaType
}

const items = async <T>(promise: Promise<{ items: T[] }>) => (await promise).items
const groupUrl = (id: number) => `/question-groups/${id}`

export const questionBankApi = {
  // Categories
  listCategories: () => items(apiGetList<QuestionCategory>('/question-categories')),
  createCategory: (category: string) => apiPost<QuestionCategory>('/question-categories', { category }),
  updateCategory: (id: number, category: string) =>
    apiPatch<QuestionCategory>(`/question-categories/${id}`, { category }),
  deleteCategory: (id: number) => apiDelete(`/question-categories/${id}`),

  // Questions
  listQuestions: () => items(apiGetList<Question>('/questions')),
  createQuestion: (body: { question: string; question_category_id: number }) => apiPost<Question>('/questions', body),
  updateQuestion: (id: number, changes: { question?: string; question_category_id?: number }) =>
    apiPatch<Question>(`/questions/${id}`, changes),
  deleteQuestion: (id: number) => apiDelete(`/questions/${id}`),

  // Groups (question calls return the whole group)
  listGroups: () => items(apiGetList<QuestionGroup>('/question-groups')),
  getGroup: (id: number) => apiGet<QuestionGroup>(groupUrl(id)),
  createGroup: (body: { code: string; description?: string | null }) => apiPost<QuestionGroup>('/question-groups', body),
  updateGroup: (id: number, changes: { code?: string; description?: string | null }) =>
    apiPatch<QuestionGroup>(groupUrl(id), changes),
  deleteGroup: (id: number) => apiDelete(groupUrl(id)),
  addGroupQuestion: (groupId: number, questionId: number) =>
    apiPost<QuestionGroup>(`${groupUrl(groupId)}/questions`, { question_id: questionId }),
  removeGroupQuestion: (groupId: number, questionId: number) =>
    apiDelete<QuestionGroup>(`${groupUrl(groupId)}/questions/${questionId}`),
  reorderGroupQuestions: (groupId: number, questionIds: number[]) =>
    apiPut<QuestionGroup>(`${groupUrl(groupId)}/questions/order`, { question_ids: questionIds }),

  // Selection criteria
  listCriteria: () => items(apiGetList<SelectionCriterion>('/selection-criteria')),
  createCriterion: (body: { question: string; type: SelectionCriteriaType }) =>
    apiPost<SelectionCriterion>('/selection-criteria', body),
  updateCriterion: (id: number, changes: { question?: string; type?: SelectionCriteriaType }) =>
    apiPatch<SelectionCriterion>(`/selection-criteria/${id}`, changes),
  deleteCriterion: (id: number) => apiDelete(`/selection-criteria/${id}`),
}
