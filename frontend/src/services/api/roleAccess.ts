import { apiDelete, apiGetList, apiPatch, apiPost } from '@/services/api/client'
import type { Audit } from '@/services/api/types'

export interface Role extends Audit {
  id: number
  role: string
}

export interface Action extends Audit {
  id: number
  action_code: string
}

export interface Resource extends Audit {
  id: number
  resource_code: string
  resource_description: string | null
}

export interface Permission extends Audit {
  id: number
  role_id: number
  action_id: number
  resource_id: number
}

/** An active user-role assignment. */
export interface RoleMember extends Audit {
  id: number
  employee_id: string
  user_name: string
  role_id: number
  role_name: string
}

export interface PermissionCreate {
  role_id: number
  action_id: number
  resource_id: number
}

const items = async <T>(promise: Promise<{ items: T[] }>) => (await promise).items

export const roleAccessApi = {
  // Roles
  listRoles: () => items(apiGetList<Role>('/roles')),
  createRole: (role: string) => apiPost<Role>('/roles', { role }),
  updateRole: (id: number, role: string) => apiPatch<Role>(`/roles/${id}`, { role }),
  deleteRole: (id: number) => apiDelete(`/roles/${id}`),

  // Members
  listMembers: () => items(apiGetList<RoleMember>('/role-members')),
  assignRole: (employeeId: string, roleId: number) =>
    apiPost<RoleMember>('/role-members', { employee_id: employeeId, role_id: roleId }),
  removeMember: (employeeId: string, roleId: number) =>
    apiDelete(`/users/${encodeURIComponent(employeeId)}/roles/${roleId}`),

  // Permissions
  listPermissions: () => items(apiGetList<Permission>('/permissions')),
  createPermission: ({ role_id, ...body }: PermissionCreate) =>
    apiPost<Permission>(`/roles/${role_id}/permissions`, body),
  updatePermission: (id: number, changes: Partial<PermissionCreate>) => apiPatch<Permission>(`/permissions/${id}`, changes),
  deletePermission: (id: number) => apiDelete(`/permissions/${id}`),

  // Reference data (read only here)
  listActions: () => items(apiGetList<Action>('/actions')),
  listResources: () => items(apiGetList<Resource>('/resources')),
}
