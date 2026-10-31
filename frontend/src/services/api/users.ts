import { apiGetList, apiPatch, apiPost } from '@/services/api/client'
import type { Audit, ListResult } from '@/services/api/types'

export interface User extends Audit {
  id: number
  name: string
  employee_id: string
  is_active: boolean
}

export interface UserCreate {
  name: string
  employee_id: string
  password: string
}

export interface UserUpdate {
  name?: string
  is_active?: boolean
}

export interface UserListParams {
  skip: number
  limit: number
  search?: string
}

/** The backend returns at most this many users per request. */
export const USER_PAGE_LIMIT = 100

export const usersApi = {
  list: (params: UserListParams) =>
    apiGetList<User>('/users', { params: { ...params, search: params.search || undefined } }),
  /** Every user, fetched page by page (for dropdowns). */
  listAll: async (): Promise<User[]> => {
    const all: User[] = []
    for (;;) {
      const page: ListResult<User> = await usersApi.list({ skip: all.length, limit: USER_PAGE_LIMIT })
      all.push(...page.items)
      if (page.items.length < USER_PAGE_LIMIT || all.length >= page.total) return all
    }
  },
  create: (body: UserCreate) => apiPost<User>('/users', body),
  update: (employeeId: string, body: UserUpdate) => apiPatch<User>(`/users/${encodeURIComponent(employeeId)}`, body),
}
