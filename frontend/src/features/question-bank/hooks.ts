import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { questionBankApi, type SelectionCriteriaType } from '@/services/api/questionBank'

export const questionBankKeys = {
  all: ['question-bank'] as const,
  categories: ['question-bank', 'categories'] as const,
  questions: ['question-bank', 'questions'] as const,
  groups: ['question-bank', 'groups'] as const,
  group: (id: number) => ['question-bank', 'groups', id] as const,
  criteria: ['question-bank', 'criteria'] as const,
}

export const useQuestionCategories = () =>
  useQuery({ queryKey: questionBankKeys.categories, queryFn: questionBankApi.listCategories })
export const useQuestions = () => useQuery({ queryKey: questionBankKeys.questions, queryFn: questionBankApi.listQuestions })
export const useQuestionGroups = () => useQuery({ queryKey: questionBankKeys.groups, queryFn: questionBankApi.listGroups })
export const useQuestionGroup = (id: number | null | undefined) =>
  useQuery({
    queryKey: questionBankKeys.group(id ?? 0),
    queryFn: () => questionBankApi.getGroup(id as number),
    enabled: typeof id === 'number' && id > 0,
  })
export const useSelectionCriteria = () =>
  useQuery({ queryKey: questionBankKeys.criteria, queryFn: questionBankApi.listCriteria })

/** Names and counts show up across lists (e.g. a category name on questions), so refresh them all. */
function useBankMutation<TArgs, TResult>(mutationFn: (args: TArgs) => Promise<TResult>) {
  const queryClient = useQueryClient()
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: questionBankKeys.all }) })
}

export const useCreateCategory = () => useBankMutation(questionBankApi.createCategory)
export const useUpdateCategory = () =>
  useBankMutation(({ id, category }: { id: number; category: string }) => questionBankApi.updateCategory(id, category))
export const useDeleteCategory = () => useBankMutation(questionBankApi.deleteCategory)

export const useCreateQuestion = () => useBankMutation(questionBankApi.createQuestion)
export const useUpdateQuestion = () =>
  useBankMutation(({ id, changes }: { id: number; changes: { question?: string; question_category_id?: number } }) =>
    questionBankApi.updateQuestion(id, changes),
  )
export const useDeleteQuestion = () => useBankMutation(questionBankApi.deleteQuestion)

export const useCreateQuestionGroup = () => useBankMutation(questionBankApi.createGroup)
export const useUpdateQuestionGroup = () =>
  useBankMutation(({ id, changes }: { id: number; changes: { code?: string; description?: string | null } }) =>
    questionBankApi.updateGroup(id, changes),
  )
export const useDeleteQuestionGroup = () => useBankMutation(questionBankApi.deleteGroup)
export const useAddGroupQuestion = () =>
  useBankMutation(({ groupId, questionId }: { groupId: number; questionId: number }) =>
    questionBankApi.addGroupQuestion(groupId, questionId),
  )
export const useRemoveGroupQuestion = () =>
  useBankMutation(({ groupId, questionId }: { groupId: number; questionId: number }) =>
    questionBankApi.removeGroupQuestion(groupId, questionId),
  )
export const useReorderGroupQuestions = () =>
  useBankMutation(({ groupId, questionIds }: { groupId: number; questionIds: number[] }) =>
    questionBankApi.reorderGroupQuestions(groupId, questionIds),
  )

export const useCreateCriterion = () => useBankMutation(questionBankApi.createCriterion)
export const useUpdateCriterion = () =>
  useBankMutation(({ id, changes }: { id: number; changes: { question?: string; type?: SelectionCriteriaType } }) =>
    questionBankApi.updateCriterion(id, changes),
  )
export const useDeleteCriterion = () => useBankMutation(questionBankApi.deleteCriterion)
