import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authorisationApi, type RequestCreate, type StepTarget } from '@/services/api/authorisation'

export const authorisationKeys = {
  all: ['authorisation'] as const,
  authorisers: ['authorisation', 'authorisers'] as const,
  groups: ['authorisation', 'groups'] as const,
  templates: ['authorisation', 'templates'] as const,
  requests: ['authorisation', 'requests'] as const,
  inbox: ['authorisation', 'requests', 'inbox'] as const,
  mine: ['authorisation', 'requests', 'mine'] as const,
  allRequests: ['authorisation', 'requests', 'all'] as const,
  request: (id: number) => ['authorisation', 'requests', 'one', id] as const,
}

// ---------- Queries ----------

export const useAuthorisers = () =>
  useQuery({ queryKey: authorisationKeys.authorisers, queryFn: authorisationApi.listAuthorisers })
export const useAuthoriserGroups = () =>
  useQuery({ queryKey: authorisationKeys.groups, queryFn: authorisationApi.listGroups })
export const useAuthorisationTemplates = () =>
  useQuery({ queryKey: authorisationKeys.templates, queryFn: authorisationApi.listTemplates })

/** Requests waiting for the signed-in user. Also drives the sidebar badge, so it refreshes itself. */
export const useInbox = () =>
  useQuery({ queryKey: authorisationKeys.inbox, queryFn: authorisationApi.inbox, refetchInterval: 60_000 })
export const useMyRequests = () => useQuery({ queryKey: authorisationKeys.mine, queryFn: authorisationApi.mine })
export const useAllRequests = () =>
  useQuery({ queryKey: authorisationKeys.allRequests, queryFn: authorisationApi.listRequests })
export const useAuthorisationRequest = (id: number) =>
  useQuery({
    queryKey: authorisationKeys.request(id),
    queryFn: () => authorisationApi.getRequest(id),
    enabled: Number.isInteger(id) && id > 0,
  })

// ---------- Mutations ----------

/** Configuration changes can affect every list (names, labels, counts), so refresh them all. */
function useInvalidateAll() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: authorisationKeys.all })
}

function useConfigMutation<TArgs, TResult>(mutationFn: (args: TArgs) => Promise<TResult>) {
  const invalidate = useInvalidateAll()
  return useMutation({ mutationFn, onSuccess: () => invalidate() })
}

export const useCreateAuthoriser = () => useConfigMutation(authorisationApi.createAuthoriser)
export const useUpdateAuthoriser = () =>
  useConfigMutation(({ id, changes }: { id: number; changes: { department?: string; is_active?: boolean } }) =>
    authorisationApi.updateAuthoriser(id, changes),
  )
export const useDeleteAuthoriser = () => useConfigMutation(authorisationApi.deleteAuthoriser)

export const useCreateGroup = () => useConfigMutation(authorisationApi.createGroup)
export const useUpdateGroup = () =>
  useConfigMutation(({ id, changes }: { id: number; changes: { code?: string; description?: string | null } }) =>
    authorisationApi.updateGroup(id, changes),
  )
export const useDeleteGroup = () => useConfigMutation(authorisationApi.deleteGroup)
export const useAddGroupMember = () =>
  useConfigMutation(({ groupId, authoriserId }: { groupId: number; authoriserId: number }) =>
    authorisationApi.addMember(groupId, authoriserId),
  )
export const useRemoveGroupMember = () =>
  useConfigMutation(({ groupId, authoriserId }: { groupId: number; authoriserId: number }) =>
    authorisationApi.removeMember(groupId, authoriserId),
  )

export const useCreateTemplate = () => useConfigMutation(authorisationApi.createTemplate)
export const useUpdateTemplate = () =>
  useConfigMutation(({ id, changes }: { id: number; changes: { code?: string; description?: string | null } }) =>
    authorisationApi.updateTemplate(id, changes),
  )
export const useDeleteTemplate = () => useConfigMutation(authorisationApi.deleteTemplate)
export const useAddStep = () =>
  useConfigMutation(({ templateId, target }: { templateId: number; target: StepTarget }) =>
    authorisationApi.addStep(templateId, target),
  )
export const useUpdateStep = () =>
  useConfigMutation(({ templateId, stepId, target }: { templateId: number; stepId: number; target: StepTarget }) =>
    authorisationApi.updateStep(templateId, stepId, target),
  )
export const useRemoveStep = () =>
  useConfigMutation(({ templateId, stepId }: { templateId: number; stepId: number }) =>
    authorisationApi.removeStep(templateId, stepId),
  )
export const useReorderSteps = () =>
  useConfigMutation(({ templateId, stepIds }: { templateId: number; stepIds: number[] }) =>
    authorisationApi.reorderSteps(templateId, stepIds),
  )

/** Request actions refresh the request lists and the request itself. */
function useRequestMutation<TArgs>(mutationFn: (args: TArgs) => ReturnType<typeof authorisationApi.getRequest>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (request) => {
      queryClient.setQueryData(authorisationKeys.request(request.id), request)
      return queryClient.invalidateQueries({ queryKey: authorisationKeys.requests })
    },
  })
}

export const useStartRequest = () => useRequestMutation((body: RequestCreate) => authorisationApi.startRequest(body))
export const useApprove = () =>
  useRequestMutation(({ id, stepNo, comment }: { id: number; stepNo: number; comment?: string }) =>
    authorisationApi.approve(id, stepNo, comment),
  )
export const useReject = () =>
  useRequestMutation(({ id, stepNo, comment }: { id: number; stepNo: number; comment: string }) =>
    authorisationApi.reject(id, stepNo, comment),
  )
export const useCancelRequest = () =>
  useRequestMutation(({ id, reason }: { id: number; reason?: string }) => authorisationApi.cancel(id, reason))
