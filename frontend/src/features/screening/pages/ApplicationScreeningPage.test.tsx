import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ScreeningCell } from '@/features/screening/components/ScreeningCell'
import { ApplicationScreeningPage } from '@/features/screening/pages/ApplicationScreeningPage'
import { applicationsApi, type Application } from '@/services/api/candidates'
import { ApiError } from '@/services/api/client'
import { screeningsApi, type ScreeningDetail, type ScreeningResult } from '@/services/api/screenings'

const application: Application = {
  id: 11,
  candidate: { id: 3, first_name: 'Asha', last_name: 'Rao', email: 'asha@example.com', phone: '+919820011111' },
  job_id: 20,
  job_code: 'JOB-2026-0010',
  job_title: 'Machine Learning Engineer',
  job_version: 1,
  status: 'RECEIVED',
  status_name: 'Received',
  cv_filename: 'Asha_Rao_CV.pdf',
  inbound_email_id: 5,
  received_at: '2026-11-09T10:00:00',
  screening: null,
  call: null,
  created_by: 'MAIL_INTAKE',
  created_at: '2026-11-09T10:00:00',
  modified_by: null,
  modified_at: null,
}

function result(overrides: Partial<ScreeningResult>): ScreeningResult {
  return {
    resume_criteria_id: 1,
    category: 'Skills',
    question: 'Python used in production',
    type: 'WEIGHTED',
    expected_min: null,
    expected_max: null,
    expected_yes_no: null,
    expected_answer: 'PyTorch',
    weightage: 50,
    outcome: 'PARTLY_MET',
    found: 'PyTorch only listed',
    evidence: 'Skills: Python, PyTorch',
    note: null,
    points: '25.00',
    ...overrides,
  }
}

function screening(overrides: Partial<ScreeningDetail>): ScreeningDetail {
  return {
    id: 7,
    application_id: 11,
    job_id: 20,
    job_code: 'JOB-2026-0010',
    status: 'DONE',
    score: '75.00',
    pass_mark: 60,
    suggestion: 'PASS',
    reason: null,
    model: 'gemini-3.6-flash',
    attempts: 0,
    next_attempt_at: null,
    completed_at: '2026-11-10T02:00:00',
    created_by: 'RECRUITMENT',
    created_at: '2026-11-10T01:59:00',
    modified_by: 'SCREENER',
    modified_at: '2026-11-10T02:00:00',
    results: [
      result({}),
      result({
        resume_criteria_id: 2, question: 'Years of relevant experience', category: 'Experience', type: 'RANGE',
        expected_answer: null, expected_min: '4.00', expected_max: '9.00', outcome: 'MET', found: '12 years',
        evidence: '12 years of experience', note: 'above range (12)', points: '50.00',
      }),
      result({
        resume_criteria_id: 3, question: 'Holds a degree', category: 'Education', type: 'YES_NO', expected_answer: null,
        expected_yes_no: true, weightage: 20, outcome: 'NOT_FOUND', found: null, evidence: null, points: '0.00',
      }),
    ],
    ...overrides,
  }
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/applications/11/screening']}>
        <Routes>
          <Route path="/applications/:applicationId/screening" element={<ApplicationScreeningPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ApplicationScreeningPage', () => {
  beforeEach(() => {
    vi.spyOn(applicationsApi, 'get').mockResolvedValue(application)
  })
  afterEach(() => vi.restoreAllMocks())

  it('shows the score, the suggestion, and every criterion with its quote', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockResolvedValue(screening({}))
    renderPage()

    expect(await screen.findByText('75')).toBeInTheDocument()
    expect(screen.getByText('Pass')).toBeInTheDocument()
    expect(screen.getByText("The job's pass mark is 60.")).toBeInTheDocument()
    expect(screen.getByText(/AI suggestion — a person decides/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /CV screening: Asha Rao/ })).toBeInTheDocument()

    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1)
    expect(rows.map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['Python used in productionSkills', 'PyTorch', 'PyTorch only listed“Skills: Python, PyTorch”', 'Partly met', '25 / 50'],
      ['Years of relevant experienceExperience', '4–9', '12 years“12 years of experience”', 'Metabove range (12)', '50 / 50'],
      ['Holds a degreeEducation', 'Yes', '—', 'Not found — check', '0 / 20'],
    ])
  })

  it('re-runs a screening, and explains a refusal', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockResolvedValue(screening({}))
    const rerun = vi.spyOn(screeningsApi, 'rerun').mockRejectedValue(new ApiError('Forbidden', 403))
    renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Screen again' }))
    expect(rerun).toHaveBeenCalledWith(7)
    expect(await screen.findByRole('alert')).toHaveTextContent("You don't have permission to re-run CV screenings.")
  })

  it('says what is happening while a screening waits, and blocks a second re-run', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockResolvedValue(
      screening({ status: 'PENDING', score: null, suggestion: null, attempts: 2, next_attempt_at: '2026-11-10T02:30:00', results: [] }),
    )
    renderPage()
    expect(await screen.findByText(/Trying again after an error \(2 so far\)/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Screen again' })).toBeDisabled()
  })

  it('explains why there is no score', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockResolvedValue(
      screening({ status: 'NO_CRITERIA', score: null, suggestion: null, pass_mark: null,
                  reason: 'The job has no resume criteria to screen against', results: [] }),
    )
    renderPage()
    expect(await screen.findByText('No resume criteria')).toBeInTheDocument()
    expect(screen.getByText('The job has no resume criteria to screen against')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('says when a CV has not been queued yet', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockResolvedValue(null)
    renderPage()
    expect(await screen.findByText(/hasn't been queued for screening yet/)).toBeInTheDocument()
  })

  it('explains a missing permission to see screenings', async () => {
    vi.spyOn(screeningsApi, 'forApplication').mockRejectedValue(new ApiError('Forbidden', 403))
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent("You don't have permission to view CV screenings.")
  })
})

describe('ScreeningCell', () => {
  const cell = (screeningSummary: Application['screening']) =>
    render(
      <MemoryRouter>
        <ScreeningCell application={{ id: 11, screening: screeningSummary }} />
      </MemoryRouter>,
    )

  it('shows the score against the pass mark, with the suggestion, linking to the detail', () => {
    cell({ status: 'DONE', score: '55.00', pass_mark: 50, suggestion: 'PASS', screened_at: '2026-11-10T02:00:00' })
    const link = screen.getByRole('link', { name: 'Screening score 55, Pass' })
    expect(link).toHaveAttribute('href', '/applications/11/screening')
    expect(link).toHaveTextContent('55/ 50Pass')
  })

  it('shows why there is no score, or that it is still to come', () => {
    cell({ status: 'UNREADABLE', score: null, pass_mark: 60, suggestion: null, screened_at: '2026-11-10T02:00:00' })
    expect(screen.getByText('Unreadable CV')).toBeInTheDocument()
    cell(null)
    expect(screen.getByText('Not screened yet')).toBeInTheDocument()
  })
})
