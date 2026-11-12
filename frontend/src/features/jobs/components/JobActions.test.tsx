import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'

import { JobActions } from '@/features/jobs/components/JobActions'
import { ApiError } from '@/services/api/client'
import { jobsApi, type Job, type JobAction } from '@/services/api/jobs'

function makeJob(allowed: JobAction[]): Job {
  return {
    id: 9,
    job_code: 'JOB-2026-0001',
    version: 1,
    title: 'Backend Engineer',
    status: { code: 'DRAFT', name: 'Draft' },
    work_mode: 'REMOTE',
    location: null,
    vacancy: 1,
    salary_min: '1.00',
    salary_max: '2.00',
    has_jd: false,
    authorisation_template_code: 'JOB_PUBLISH',
    working_days: 5,
    question_group: null,
    selection_criteria: [],
    resume_criteria_group: null,
    resume_criteria: [],
    resume_pass_mark: null,
    jd_filename: null,
    authorisation_request_id: null,
    is_editable: allowed.includes('edit'),
    allowed_actions: allowed,
    created_by: 'E1',
    created_at: '2026-11-01T00:00:00',
    modified_by: null,
    modified_at: null,
  }
}

function renderActions(allowed: JobAction[]) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <JobActions job={makeJob(allowed)} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

const buttonNames = () => screen.queryAllByRole('button').map((button) => button.textContent)

describe('JobActions', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows exactly the buttons the status allows, in a fixed order', () => {
    renderActions(['edit', 'submit', 'cancel'])
    expect(buttonNames()).toEqual(['Send for approval', 'Cancel job'])
  })

  it('shows nothing when no action is allowed', () => {
    renderActions([])
    expect(buttonNames()).toEqual([])
  })

  it('lists approved-job actions', () => {
    renderActions(['publish', 'cancel', 'create_new_version'])
    expect(buttonNames()).toEqual(['Publish', 'Create new version', 'Cancel job'])
  })

  it('submits straight away', async () => {
    const submit = vi.spyOn(jobsApi, 'submit').mockResolvedValue(makeJob(['withdraw', 'cancel']))
    const user = renderActions(['edit', 'submit', 'cancel'])
    await user.click(screen.getByRole('button', { name: 'Send for approval' }))
    expect(submit).toHaveBeenCalledWith(9)
  })

  it('confirms a withdrawal inline and sends the reason', async () => {
    const withdraw = vi.spyOn(jobsApi, 'withdraw').mockResolvedValue(makeJob(['edit', 'submit', 'cancel']))
    const user = renderActions(['withdraw', 'cancel'])
    await user.click(screen.getByRole('button', { name: 'Withdraw approval' }))
    expect(screen.getByText(/goes back to draft/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Back' }))
    expect(withdraw).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Withdraw approval' }))
    await user.type(screen.getByLabelText(/Reason/), '  Fix salary ')
    await user.click(screen.getByRole('button', { name: 'Withdraw' }))
    expect(withdraw).toHaveBeenCalledWith(9, 'Fix salary')
  })

  it('explains a missing permission', async () => {
    vi.spyOn(jobsApi, 'publish').mockRejectedValue(new ApiError('You do not have permission to PUBLISH JOB', 403))
    const user = renderActions(['publish', 'cancel', 'create_new_version'])
    await user.click(screen.getByRole('button', { name: 'Publish' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("You don't have permission to publish jobs.")
  })

  it('shows the server reason for a blocked action', async () => {
    vi.spyOn(jobsApi, 'cancel').mockRejectedValue(new ApiError("Can't cancel a job that is archived", 400))
    const user = renderActions(['cancel'])
    await user.click(screen.getByRole('button', { name: 'Cancel job' }))
    await user.click(screen.getByRole('button', { name: 'Cancel job' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't cancel a job that is archived")
  })
})
