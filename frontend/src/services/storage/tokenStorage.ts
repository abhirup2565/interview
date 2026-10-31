const ACCESS_TOKEN_KEY = 'hr.accessToken'
const REFRESH_TOKEN_KEY = 'hr.refreshToken'

// Storage can be unavailable (private mode, blocked site data), so never let it throw.
function read(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key: string, value: string | null): void {
  try {
    if (value === null) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    // ignore
  }
}

export const tokenStorage = {
  getAccessToken: () => read(ACCESS_TOKEN_KEY),
  getRefreshToken: () => read(REFRESH_TOKEN_KEY),

  setTokens(accessToken: string, refreshToken: string) {
    write(ACCESS_TOKEN_KEY, accessToken)
    write(REFRESH_TOKEN_KEY, refreshToken)
  },

  clear() {
    write(ACCESS_TOKEN_KEY, null)
    write(REFRESH_TOKEN_KEY, null)
  },

  /** A refresh token means we can get a fresh access token, so the user counts as signed in. */
  hasSession: () => Boolean(read(REFRESH_TOKEN_KEY)),
}
