import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authKeys } from '@/features/auth/hooks'
import { roleAccessKeys } from '@/features/role-access/hooks'
import { usersApi, type UserCreate, type UserListParams, type UserUpdate } from '@/services/api/users'

export const userKeys = {
  all: ['users'] as const,
  list: (params: UserListParams) => ['users', 'list', params] as const,
  everyone: ['users', 'everyone'] as const,
}

/** One page of users (server-side paging and search). */
export function useUsers(params: UserListParams) {
  return useQuery({
    queryKey: userKeys.list(params),
    queryFn: () => usersApi.list(params),
    // Keep showing the current page while the next one loads.
    placeholderData: keepPreviousData,
  })
}

/** Every user, for dropdowns. */
export function useAllUsers() {
  return useQuery({ queryKey: userKeys.everyone, queryFn: usersApi.listAll })
}

export function useCreateUser() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: UserCreate) => usersApi.create(body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: userKeys.all }),
  })
}

export function useUpdateUser() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ employeeId, changes }: { employeeId: string; changes: UserUpdate }) =>
      usersApi.update(employeeId, changes),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: userKeys.all }),
        // Member lists show user names; the header shows the signed-in user's name.
        queryClient.invalidateQueries({ queryKey: roleAccessKeys.members }),
        queryClient.invalidateQueries({ queryKey: authKeys.me }),
      ]),
  })
}
