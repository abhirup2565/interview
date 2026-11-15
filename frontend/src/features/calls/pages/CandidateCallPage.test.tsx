import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'

import { endedMessage } from '@/features/calls/call-messages'
import { CandidateCallPage } from '@/features/calls/pages/CandidateCallPage'
import { callsApi, CallLinkError, type CallLink } from '@/services/api/calls'

const OPEN: CallLink = { state: 'OPEN', job_title: 'Senior Backend Engineer', expires_at: '2026-11-21T09:00:00Z' }

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter([{ path: '/call/:token', element: <CandidateCallPage /> }], {
    initialEntries: ['/call/the-token-from-the-email'],
  })
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { user: userEvent.setup() }
}

describe('CandidateCallPage', () => {
  afterEach(() => vi.restoreAllMocks())

  it('checks the link with the token from the URL and shows the consent', async () => {
    const getLink = vi.spyOn(callsApi, 'getLink').mockResolvedValue(OPEN)
    renderPage()

    expect(await screen.findByText('Senior Backend Engineer')).toBeInTheDocument()
    expect(getLink).toHaveBeenCalledWith('the-token-from-the-email')
    expect(screen.getByText(/talk with an AI assistant/)).toBeInTheDocument()
    expect(screen.getByText(/The audio is not recorded/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'I agree, start the call' })).toBeInTheDocument()
  })

  it.each([
    ['EXPIRED', 'This link has expired'],
    ['COMPLETED', 'Your screening call is complete'],
    ['CANCELLED', 'This call was cancelled'],
    ['NOT_FOUND', 'This link is not valid'],
  ] as const)('a %s link explains why, with no call button', async (state, title) => {
    vi.spyOn(callsApi, 'getLink').mockResolvedValue({ state, job_title: null, expires_at: null })
    renderPage()

    expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /start the call/ })).not.toBeInTheDocument()
  })

  it('says to wait when the link check is rate limited, and can try again', async () => {
    const getLink = vi.spyOn(callsApi, 'getLink').mockRejectedValueOnce(new CallLinkError(429)).mockResolvedValue(OPEN)
    const { user } = renderPage()

    expect(await screen.findByText(/Too many attempts/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Senior Backend Engineer')).toBeInTheDocument()
    expect(getLink).toHaveBeenCalledTimes(2)
  })

  it('explains a refused microphone before connecting anything', async () => {
    vi.spyOn(callsApi, 'getLink').mockResolvedValue(OPEN)
    const getUserMedia = vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError'))
    Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
    const wsUrl = vi.spyOn(callsApi, 'wsUrl')
    const { user } = renderPage()

    await user.click(await screen.findByRole('button', { name: 'I agree, start the call' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('The call needs your microphone')
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true })
    expect(wsUrl).not.toHaveBeenCalled()
  })
})

describe('endedMessage', () => {
  it('thanks the candidate when the call completed the invitation', () => {
    expect(endedMessage('COMPLETED', true).title).toBe('Your screening call is complete')
  })

  it('tells a candidate who hung up that the link still works', () => {
    expect(endedMessage('OPEN', true).body).toMatch(/open this link again/)
  })

  it('points to another tab when the call never started', () => {
    expect(endedMessage('OPEN', false).body).toMatch(/another tab/)
  })
})

describe('callsApi.wsUrl', () => {
  it('turns the page origin into a WebSocket URL through the gateway prefix', () => {
    expect(callsApi.wsUrl('abc')).toBe(`ws://${window.location.host}/api/comms/v1/call/abc/ws`)
  })
})
