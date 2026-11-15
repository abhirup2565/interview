/**
 * The comms_and_voice service, as the candidate's call page uses it. Public: the link's token is the
 * only key, so these calls carry no sign-in token (plain fetch, not the signed-in client).
 *
 *   GET  /api/comms/v1/call/{token}      what the page may show before the call
 *   WS   /api/comms/v1/call/{token}/ws   the call itself (Pipecat's WebSocket transport)
 */
export const COMMS_BASE_URL: string = import.meta.env.VITE_COMMS_API_BASE_URL ?? '/api/comms/v1'

/** OPEN: the link can be used for a call now. */
export type CallLinkState = 'OPEN' | 'EXPIRED' | 'COMPLETED' | 'CANCELLED' | 'NOT_FOUND'

export interface CallLink {
  state: CallLinkState
  job_title: string | null
  expires_at: string | null
}

export class CallLinkError extends Error {
  readonly status: number

  constructor(status: number) {
    super(status === 429 ? 'Too many attempts. Please wait a minute and try again.' : 'The link could not be checked.')
    this.name = 'CallLinkError'
    this.status = status
  }
}

export const callsApi = {
  async getLink(token: string): Promise<CallLink> {
    const response = await fetch(`${COMMS_BASE_URL}/call/${encodeURIComponent(token)}`)
    if (response.status === 404 || response.status === 422) return { state: 'NOT_FOUND', job_title: null, expires_at: null }
    if (!response.ok) throw new CallLinkError(response.status)
    const body = (await response.json()) as { data: CallLink | null }
    return body.data ?? { state: 'NOT_FOUND', job_title: null, expires_at: null }
  },

  wsUrl(token: string): string {
    const base = COMMS_BASE_URL.startsWith('http')
      ? COMMS_BASE_URL.replace(/^http/, 'ws')
      : `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}${COMMS_BASE_URL}`
    return `${base}/call/${encodeURIComponent(token)}/ws`
  },
}
