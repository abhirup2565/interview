import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

import { apiGet, ApiError, http, setSessionExpiredHandler } from '@/services/api/client'
import { tokenStorage } from '@/services/storage/tokenStorage'

const originalAdapter = http.defaults.adapter

function respond(config: InternalAxiosRequestConfig, status: number, body: unknown) {
  const response = { data: body, status, statusText: String(status), headers: {}, config }
  if (status >= 400) {
    throw new AxiosError(`Request failed with ${status}`, 'ERR_BAD_REQUEST', config, null, response)
  }
  return response
}

describe('api client', () => {
  const seenTokens: Array<string | undefined> = []
  const onExpired = vi.fn()

  beforeEach(() => {
    seenTokens.length = 0
    onExpired.mockReset()
    setSessionExpiredHandler(onExpired)
    // Fake server: only the "fresh" access token is accepted.
    http.defaults.adapter = async (config) => {
      const auth = config.headers.Authorization as string | undefined
      seenTokens.push(auth)
      if (auth !== 'Bearer fresh') {
        return respond(config, 401, { status_code: 401, message: 'Invalid or expired token', data: null })
      }
      return respond(config, 200, { status_code: 200, message: 'ok', data: { name: 'Ada' } })
    }
  })

  afterEach(() => {
    http.defaults.adapter = originalAdapter
    vi.restoreAllMocks()
  })

  it('unwraps data from the standard response', async () => {
    tokenStorage.setTokens('fresh', 'refresh-1')
    await expect(apiGet('/auth/me')).resolves.toEqual({ name: 'Ada' })
  })

  it('refreshes the access token once on 401 and retries', async () => {
    tokenStorage.setTokens('stale', 'refresh-1')
    const post = vi.spyOn(axios, 'post').mockResolvedValue({
      data: { status_code: 200, message: 'ok', data: { access_token: 'fresh', refresh_token: 'refresh-2' } },
    })

    await expect(apiGet('/auth/me')).resolves.toEqual({ name: 'Ada' })
    expect(post).toHaveBeenCalledTimes(1)
    expect(post.mock.calls[0]?.[1]).toEqual({ refresh_token: 'refresh-1' })
    expect(seenTokens).toEqual(['Bearer stale', 'Bearer fresh'])
    expect(tokenStorage.getRefreshToken()).toBe('refresh-2')
  })

  it('shares one refresh between parallel 401s', async () => {
    tokenStorage.setTokens('stale', 'refresh-1')
    const post = vi.spyOn(axios, 'post').mockResolvedValue({
      data: { status_code: 200, message: 'ok', data: { access_token: 'fresh', refresh_token: 'refresh-2' } },
    })

    await Promise.all([apiGet('/a'), apiGet('/b'), apiGet('/c')])
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('signs out when the refresh token is rejected', async () => {
    tokenStorage.setTokens('stale', 'refresh-1')
    vi.spyOn(axios, 'post').mockRejectedValue(new Error('401'))

    const error = await apiGet('/auth/me').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(401)
    expect((error as ApiError).message).toBe('Invalid or expired token')
    expect(tokenStorage.hasSession()).toBe(false)
    expect(onExpired).toHaveBeenCalledTimes(1)
  })

  it("explains the gateway's plain-text answers (429, 413)", async () => {
    tokenStorage.setTokens('fresh', 'refresh-1')
    for (const [status, message] of [
      [429, 'Too many requests. Wait a minute and try again.'],
      [413, 'The file is too large to upload.'],
    ] as const) {
      http.defaults.adapter = async (config) => respond(config, status, 'Too Many Requests\n')
      const error = (await apiGet('/jobs').catch((e: unknown) => e)) as ApiError
      expect([error.status, error.message, error.data]).toEqual([status, message, null])
    }
  })

  it("keeps a service's own message over the gateway's", async () => {
    tokenStorage.setTokens('fresh', 'refresh-1')
    http.defaults.adapter = async (config) =>
      respond(config, 413, { status_code: 413, message: 'Request body is larger than 6 MB', data: null })
    const error = (await apiGet('/jobs').catch((e: unknown) => e)) as ApiError
    expect(error.message).toBe('Request body is larger than 6 MB')
  })
})
