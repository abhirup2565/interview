import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'

import { CallCell } from '@/features/calls/components/CallCell'
import { ApplicationCallPage } from '@/features/calls/pages/ApplicationCallPage'
import { canCancel, isOpen, scoreBasis } from '@/features/calls/status'
import { applicationsApi, type Application } from '@/services/api/candidates'
import {
  callAnalysesApi,
  invitationsApi,
  type CallAnalysisDetail,
  type CallAnswer,
  type Invitation,
} from '@/services/api/screeningCalls'

const application: Application = {
  id: 10,
  candidate: { id: 3, first_name: 'Asha', last_name: 'Rao', email: 'asha@example.com', phone: '+919820011111' },
  job_id: 22,
  job_code: 'JOB-2026-0002',
  job_title: 'Senior Backend Engineer',
  job_version: 3,
  status: 'RECEIVED',
  status_name: 'Received',
  cv_filename: 'cv.pdf',
  inbound_email_id: 5,
  received_at: '2026-11-09T10:00:00',
  screening: null,
  call: null,
  created_by: 'MAIL_INTAKE',
  created_at: '2026-11-09T10:00:00',
  modified_by: null,
  modified_at: null,
}

const FUTURE = '2099-01-01T00:00:00'

function invitation(overrides: Partial<Invitation> = {}): Invitation {
  return {
    id: 2, application_id: 10, job_id: 22, job_code: 'JOB-2026-0002', job_title: 'Senior Backend Engineer',
    status: 'EMAILED', expires_at: FUTURE, emailed_at: '2026-11-14T03:30:15', email_error: null, calls: [],
    created_by: 'E1', created_at: '2026-11-14T03:30:11', modified_by: null, modified_at: null, ...overrides,
  }
}

function answer(overrides: Partial<CallAnswer>): CallAnswer {
  return {
    kind: 'CRITERION', item_id: 1, question: 'Total years of experience', type: 'RANGE', expected_min: '5.00',
    expected_max: '10.00', expected_yes_no: null, expected_answer: null, weightage: 40, outcome: 'NOT_MET',
    points: '0.00', note: 'below range (2)', answer: '2 years', evidence: '2 years', ...overrides,
  }
}

const ANALYSIS: CallAnalysisDetail = {
  id: 1, invitation_id: 2, application_id: 10, job_code: 'JOB-2026-0002', call_ids: '1', complete: true,
  end_reason: 'COMPLETED', status: 'DONE', score: '30.00', reason: null, model: 'gemini-test', attempts: 0,
  next_attempt_at: null, completed_at: '2026-11-14T04:12:00', created_by: 'COMMS_AND_VOICE',
  created_at: '2026-11-14T04:11:20', modified_by: null, modified_at: null,
  answers: [
    answer({}),
    answer({ kind: 'QUESTION', item_id: 6, question: 'What is your notice period?', type: null, weightage: null,
             outcome: null, points: null, note: null, answer: '30 days', evidence: '30 days' }),
  ],
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/applications/10/call']}>
        <Routes>
          <Route path="/applications/:applicationId/call" element={<ApplicationCallPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { user: userEvent.setup() }
}

describe('ApplicationCallPage', () => {
  beforeEach(() => vi.spyOn(applicationsApi, 'get').mockResolvedValue(application))
  afterEach(() => vi.restoreAllMocks())

  it('invites a candidate who has no invitation yet', async () => {
    vi.spyOn(invitationsApi, 'forApplication').mockResolvedValueOnce([]).mockResolvedValue([invitation({ status: 'INVITED', emailed_at: null })])
    const invite = vi.spyOn(invitationsApi, 'invite').mockResolvedValue(invitation({ status: 'INVITED' }))
    const { user } = renderPage()

    expect(await screen.findByText("Asha hasn't been invited to a screening call yet.")).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Invite to a screening call' }))

    expect(invite).toHaveBeenCalledWith(10)
    expect(await screen.findByText('Invited, sending email…')).toBeInTheDocument()
  })

  it('shows an emailed invitation, which HR can cancel', async () => {
    vi.spyOn(invitationsApi, 'forApplication').mockResolvedValue([invitation()])
    const cancel = vi.spyOn(invitationsApi, 'cancel').mockResolvedValue(invitation({ status: 'CANCELLED' }))
    const { user } = renderPage()

    expect(await screen.findByText('Emailed, not called yet')).toBeInTheDocument()
    expect(screen.getByText(/Emailed to asha@example.com/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Invite/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cancel invitation' }))
    expect(cancel).toHaveBeenCalledWith(2)
  })

  it('shows the analysis with the candidate’s words, and the transcript', async () => {
    const call = { id: 1, started_at: '2026-11-14T04:09:36', ended_at: '2026-11-14T04:11:16', end_reason: 'COMPLETED' as const, model: 'live' }
    vi.spyOn(invitationsApi, 'forApplication').mockResolvedValue([invitation({ status: 'COMPLETED', calls: [call] })])
    vi.spyOn(invitationsApi, 'call').mockResolvedValue({
      ...call, invitation_id: 2, application_id: 10,
      turns: [{ seq: 1, speaker: 'BOT', text: 'How many years have you worked with Python?', spoken_at: call.started_at },
              { seq: 2, speaker: 'CANDIDATE', text: '2 years', spoken_at: call.started_at }],
    })
    const forInvitation = vi.spyOn(callAnalysesApi, 'forInvitation').mockResolvedValue(ANALYSIS)
    renderPage()

    expect(await screen.findByText('30')).toBeInTheDocument()
    expect(forInvitation).toHaveBeenCalledWith(10, 2)
    expect(screen.getByText(/AI suggestion — a person decides/)).toBeInTheDocument()
    const criteria = screen.getByRole('table', { name: /each selection criterion/ })
    expect(within(criteria).getByText('Total years of experience')).toBeInTheDocument()
    expect(within(criteria).getByText('5–10')).toBeInTheDocument()
    expect(within(criteria).getByText('Not met')).toBeInTheDocument()
    expect(screen.getByText('What is your notice period?')).toBeInTheDocument()
    expect(await screen.findByText('How many years have you worked with Python?')).toBeInTheDocument()
    expect(screen.getByText('AI interviewer')).toBeInTheDocument()
    expect(screen.getByText(/Call 1 .* Finished/)).toBeInTheDocument()
  })

  it('says when an analysis covers only part of a call', async () => {
    vi.spyOn(invitationsApi, 'forApplication').mockResolvedValue([invitation({ status: 'EXPIRED' })])
    vi.spyOn(callAnalysesApi, 'forInvitation').mockResolvedValue({ ...ANALYSIS, complete: false, answers: [] })
    renderPage()
    expect(await screen.findByText('Call not finished')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Invite again' })).toBeInTheDocument()
  })
})

describe('call status helpers', () => {
  const now = new Date('2026-11-15T00:00:00')
  it('an open link can be cancelled until the call starts', () => {
    expect(canCancel(invitation(), now)).toBe(true)
    expect(isOpen(invitation({ status: 'STARTED' }), now)).toBe(true)
    expect(canCancel(invitation({ status: 'STARTED' }), now)).toBe(false)
    expect(isOpen(invitation({ expires_at: '2026-11-14T00:00:00' }), now)).toBe(false)
  })
})

describe('CallCell', () => {
  it('shows the call score, or a link to invite', () => {
    const { rerender } = render(
      <MemoryRouter>
        <CallCell application={{ id: 10, call: null }} />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: 'Invite / status' })).toHaveAttribute('href', '/applications/10/call')
    rerender(
      <MemoryRouter>
        <CallCell application={{ id: 10, call: { status: 'DONE', score: '62.50', complete: false, analysed_at: '' } }} />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: 'Call score 62.5, call not finished' })).toBeInTheDocument()
  })
})

describe('the score basis', () => {
  it('names the criteria the call covered and the ones the team assesses', () => {
    expect(
      scoreBasis([
        { kind: 'CRITERION', outcome: null, weightage: 30 },
        { kind: 'CRITERION', outcome: null, weightage: 25 },
        { kind: 'CRITERION', outcome: 'NOT_MET', weightage: 15 },
        { kind: 'CRITERION', outcome: 'MET', weightage: 5 },
        { kind: 'CRITERION', outcome: 'MET', weightage: 10 },
        { kind: 'QUESTION', outcome: null, weightage: null },
      ]),
    ).toBe("On the 3 criteria covered in the call (30 of the job's 85 points). 2 more are assessed by the team.")
    expect(scoreBasis([{ kind: 'CRITERION', outcome: 'MET', weightage: 100 }])).toBe(
      "On the 1 criterion covered in the call (100 of the job's 100 points).",
    )
  })

  it('shows a team-assessed criterion without points', async () => {
    vi.spyOn(applicationsApi, 'get').mockResolvedValue(application)
    vi.spyOn(invitationsApi, 'forApplication').mockResolvedValue([invitation({ status: 'COMPLETED' })])
    vi.spyOn(callAnalysesApi, 'forInvitation').mockResolvedValue({
      ...ANALYSIS,
      score: '50.00',
      answers: [
        answer({ outcome: 'MET', points: '15.00', weightage: 15, note: null }),
        answer({ item_id: 7, question: 'System design round', type: 'WEIGHTED', outcome: null, points: null,
                 weightage: 25, answer: null, evidence: null, note: 'Assessed by the team: not asked in the call' }),
      ],
    })
    renderPage()

    expect(await screen.findByText('50')).toBeInTheDocument()
    expect(screen.getByText(/On the 1 criterion covered in the call \(15 of the job's 40 points\)/)).toBeInTheDocument()
    const row = screen.getByText('System design round').closest('tr')!
    expect(within(row).getByText('Assessed by the team')).toBeInTheDocument()
    expect(within(row).getByText('(of 25)')).toBeInTheDocument()
    vi.restoreAllMocks()
  })
})
