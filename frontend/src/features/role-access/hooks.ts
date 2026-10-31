import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authKeys } from '@/features/auth/hooks'
import { roleAccessApi, type PermissionCreate } from '@/services/api/roleAccess'

export const roleAccessKeys = {
  roles: ['role-access', 'roles'] as const,
  members: ['role-access', 'members'] as const,
  permissions: ['role-access', 'permissions'] as const,
  actions: ['role-access', 'actions'] as const,
  resources: ['role-access', 'resources'] as const,
}

export const useRoles = () => useQuery({ queryKey: roleAccessKeys.roles, queryFn: roleAccessApi.listRoles })
export const useRoleMembers = () => useQuery({ queryKey: roleAccessKeys.members, queryFn: roleAccessApi.listMembers })
export const usePermissions = () =>
  useQuery({ queryKey: roleAccessKeys.permissions, queryFn: roleAccessApi.listPermissions })
export const useActions = () => useQuery({ queryKey: roleAccessKeys.actions, queryFn: roleAccessApi.listActions })
export const useResources = () => useQuery({ queryKey: roleAccessKeys.resources, queryFn: roleAccessApi.listResources })

/** Refetch the given lists after a change. Role changes can also change the signed-in user's roles. */
function useInvalidate() {
  const queryClient = useQueryClient()
  return (...keys: ReadonlyArray<readonly string[]>) =>
    Promise.all([...keys, authKeys.me].map((queryKey) => queryClient.invalidateQueries({ queryKey })))
}

// ----- Roles -----

export function useCreateRole() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (role: string) => roleAccessApi.createRole(role),
    onSuccess: () => invalidate(roleAccessKeys.roles),
  })
}

export function useUpdateRole() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => roleAccessApi.updateRole(id, role),
    // Member rows show role names.
    onSuccess: () => invalidate(roleAccessKeys.roles, roleAccessKeys.members),
  })
}

export function useDeleteRole() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: number) => roleAccessApi.deleteRole(id),
    // Its permissions and assignments are deleted with it.
    onSuccess: () => invalidate(roleAccessKeys.roles, roleAccessKeys.members, roleAccessKeys.permissions),
  })
}

// ----- Members -----

export function useAssignRole() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ employeeId, roleId }: { employeeId: string; roleId: number }) =>
      roleAccessApi.assignRole(employeeId, roleId),
    onSuccess: () => invalidate(roleAccessKeys.members),
  })
}

export function useRemoveMember() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ employeeId, roleId }: { employeeId: string; roleId: number }) =>
      roleAccessApi.removeMember(employeeId, roleId),
    onSuccess: () => invalidate(roleAccessKeys.members),
  })
}

// ----- Permissions -----

export function useCreatePermission() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (body: PermissionCreate) => roleAccessApi.createPermission(body),
    onSuccess: () => invalidate(roleAccessKeys.permissions),
  })
}

export function useUpdatePermission() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, changes }: { id: number; changes: Partial<PermissionCreate> }) =>
      roleAccessApi.updatePermission(id, changes),
    onSuccess: () => invalidate(roleAccessKeys.permissions),
  })
}

export function useDeletePermission() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: (id: number) => roleAccessApi.deletePermission(id),
    onSuccess: () => invalidate(roleAccessKeys.permissions),
  })
}
