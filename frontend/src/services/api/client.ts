import axios, { AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'

import type { ApiResponse, ListResult } from '@/services/api/types'
import { tokenStorage } from '@/services/storage/tokenStorage'

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? '/api/recruitment/v1'

export class ApiError extends Error {
  readonly status: number
  readonly data: unknown

  constructor(message: string, status: number, data: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.data = data
  }
}

export const http = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

// ---------- Session expiry ----------

let onSessionExpired = () => {
  if (window.location.pathname !== '/signin') window.location.assign('/signin')
}

/** Replace what happens when the refresh token is no longer valid (used by tests). */
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

// ---------- Interceptors ----------

http.interceptors.request.use((config) => {
  const token = tokenStorage.getAccessToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

const NO_REFRESH_PATHS = ['/auth/signin', '/auth/refresh']
let refreshInFlight: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = tokenStorage.getRefreshToken()
  if (!refreshToken) return null
  try {
    // Plain axios: this call must not go through the interceptors above.
    const response = await axios.post<ApiResponse<{ access_token: string; refresh_token: string }>>(
      `${API_BASE_URL}/auth/refresh`,
      { refresh_token: refreshToken },
    )
    const tokens = response.data.data
    if (!tokens) return null
    tokenStorage.setTokens(tokens.access_token, tokens.refresh_token)
    return tokens.access_token
  } catch {
    return null
  }
}

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiResponse<unknown>>) => {
    const original = error.config as RetriableConfig | undefined
    const canRefresh =
      error.response?.status === 401 &&
      original !== undefined &&
      !original._retried &&
      !NO_REFRESH_PATHS.some((path) => original.url?.endsWith(path))

    if (canRefresh) {
      original._retried = true
      // Several requests can fail at once; share one refresh call between them.
      refreshInFlight ??= refreshAccessToken().finally(() => {
        refreshInFlight = null
      })
      const newToken = await refreshInFlight
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`
        return http(original)
      }
      tokenStorage.clear()
      onSessionExpired()
    }
    return Promise.reject(toApiError(error))
  },
)

// Answers the API gateway gives itself, as plain text rather than the services' JSON body.
const GATEWAY_MESSAGES: Record<number, string> = {
  413: 'The file is too large to upload.',
  429: 'Too many requests. Wait a minute and try again.',
  502: 'The service is not responding. Try again shortly.',
  503: 'The service is unavailable right now. Try again shortly.',
  504: 'The service took too long to answer. Try again shortly.',
}

function toApiError(error: AxiosError<ApiResponse<unknown>>): ApiError {
  if (error.response) {
    const body = error.response.data
    const status = error.response.status
    const message = (typeof body === 'object' && body?.message) || GATEWAY_MESSAGES[status] || error.message
    return new ApiError(message, status, typeof body === 'object' ? (body?.data ?? null) : null)
  }
  return new ApiError('Cannot reach the server. Check your connection and try again.', 0)
}

// ---------- Helpers that unwrap the standard response ----------

export async function apiGet<T>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const response = await http.get<ApiResponse<T>>(url, config)
  return response.data.data as T
}

export async function apiGetList<T>(url: string, config?: AxiosRequestConfig): Promise<ListResult<T>> {
  const response = await http.get<ApiResponse<T[]>>(url, config)
  const items = response.data.data ?? []
  return { items, total: response.data.total_records ?? items.length }
}

export async function apiPost<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const response = await http.post<ApiResponse<T>>(url, body, config)
  return response.data.data as T
}

export async function apiPut<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const response = await http.put<ApiResponse<T>>(url, body, config)
  return response.data.data as T
}

export async function apiPatch<T>(url: string, body?: unknown, config?: AxiosRequestConfig): Promise<T> {
  const response = await http.patch<ApiResponse<T>>(url, body, config)
  return response.data.data as T
}

export async function apiDelete<T = null>(url: string, config?: AxiosRequestConfig): Promise<T> {
  const response = await http.delete<ApiResponse<T>>(url, config)
  return response.data.data as T
}
