import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { jobKeys } from '@/features/jobs/hooks'
import { resumeCriteriaApi, type ResumeCriterionChanges } from '@/services/api/resumeCriteria'

export const resumeKeys = {
  all: ['resume-criteria'] as const,
  categories: ['resume-criteria', 'categories'] as const,
  criteria: ['resume-criteria', 'criteria'] as const,
  groups: ['resume-criteria', 'groups'] as const,
}

export const useResumeCategories = () =>
  useQuery({ queryKey: resumeKeys.categories, queryFn: resumeCriteriaApi.listCategories })
export const useResumeCriteria = () => useQuery({ queryKey: resumeKeys.criteria, queryFn: resumeCriteriaApi.listCriteria })
export const useResumeGroups = () => useQuery({ queryKey: resumeKeys.groups, queryFn: resumeCriteriaApi.listGroups })

/** Names show up across lists and on jobs' resume criteria, so refresh those too. */
function useResumeMutation<TArgs, TResult>(mutationFn: (args: TArgs) => Promise<TResult>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: resumeKeys.all }),
        queryClient.invalidateQueries({ queryKey: jobKeys.all }),
      ]),
  })
}

export const useCreateResumeCategory = () => useResumeMutation(resumeCriteriaApi.createCategory)
export const useUpdateResumeCategory = () =>
  useResumeMutation(({ id, category }: { id: number; category: string }) => resumeCriteriaApi.updateCategory(id, category))
export const useDeleteResumeCategory = () => useResumeMutation(resumeCriteriaApi.deleteCategory)

export const useCreateResumeCriterion = () => useResumeMutation(resumeCriteriaApi.createCriterion)
export const useUpdateResumeCriterion = () =>
  useResumeMutation(({ id, changes }: { id: number; changes: ResumeCriterionChanges }) =>
    resumeCriteriaApi.updateCriterion(id, changes),
  )
export const useDeleteResumeCriterion = () => useResumeMutation(resumeCriteriaApi.deleteCriterion)

export const useCreateResumeGroup = () => useResumeMutation(resumeCriteriaApi.createGroup)
export const useUpdateResumeGroup = () =>
  useResumeMutation(({ id, changes }: { id: number; changes: { code?: string; description?: string | null } }) =>
    resumeCriteriaApi.updateGroup(id, changes),
  )
export const useDeleteResumeGroup = () => useResumeMutation(resumeCriteriaApi.deleteGroup)
export const useAddResumeGroupCriterion = () =>
  useResumeMutation(({ groupId, criterionId }: { groupId: number; criterionId: number }) =>
    resumeCriteriaApi.addGroupCriterion(groupId, criterionId),
  )
export const useRemoveResumeGroupCriterion = () =>
  useResumeMutation(({ groupId, criterionId }: { groupId: number; criterionId: number }) =>
    resumeCriteriaApi.removeGroupCriterion(groupId, criterionId),
  )
export const useReorderResumeGroup = () =>
  useResumeMutation(({ groupId, criterionIds }: { groupId: number; criterionIds: number[] }) =>
    resumeCriteriaApi.reorderGroup(groupId, criterionIds),
  )
