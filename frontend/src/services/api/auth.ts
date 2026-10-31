import { apiGet, apiPost } from '@/services/api/client'

export interface SignInRequest {
  employee_id: string
  password: string
}

export interface TokenPair {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  refresh_expires_in: number
}

export interface Role {
  id: number
  role: string
}

export interface CurrentUser {
  id: number
  name: string
  employee_id: string
  is_active: boolean
  roles: Role[]
}

export const authApi = {
  signIn: (body: SignInRequest) => apiPost<TokenPair>('/auth/signin', body),
  signOut: () => apiPost<null>('/auth/signout'),
  me: () => apiGet<CurrentUser>('/auth/me'),
}
