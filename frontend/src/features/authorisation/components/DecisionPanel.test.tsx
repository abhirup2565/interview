import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { DecisionPanel } from '@/features/authorisation/components/DecisionPanel'
import { authorisationApi, type AuthorisationRequest } from '@/services/api/authorisation'
import { ApiError } from '@/services/api/client'

const request: AuthorisationRequest = {
  id: 12,
  template_code: 'JOB_PUBLISH',
  entity_type: 'JOB',
  entity_id: '42',
  status: 'PENDING',
  current_step_no: 2,
  completed_at: null,
  requested_by: 'E1',
  requested_by_name: 'Asha',
  can_decide: true,
  steps: [
    { step_no: 1, is_group: true, approver_label: 'HR_MANAGERS', status: 'APPROVED', decided_by: 'E1', decided_by_name: 'Asha', decided_at: '2026-11-01T09:00:00', comment: null },
    { step_no: 2, is_group: true, approver_label: 'FINANCE_MANAGERS', status: 'PENDING', decided_by: null, decided_by_name: null, decided_at: null, comment: null },
  ],
  created_by: 'E1',
  created_at: '2026-11-01T08:00:00',
  modified_by: null,
  modified_at: null,
}

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <DecisionPanel request={request} />
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

describe('DecisionPanel', () => {
  afterEach(() => vi.restoreAllMocks())

  it('approves the shown step with an optional comment', async () => {
    const approve = vi.spyOn(authorisationApi, 'approve').mockResolvedValue({ ...request, current_step_no: null })
    const user = renderPanel()
    expect(screen.getByRole('heading', { name: 'Your decision: step 2 (FINANCE_MANAGERS)' })).toBeInTheDocument()

    await user.type(screen.getByLabelText(/Comment/), '  Within budget  ')
    await user.click(screen.getByRole('button', { name: 'Approve step 2' }))
    expect(approve).toHaveBeenCalledWith(12, 2, 'Within budget')
  })

  it('needs a comment to reject', async () => {
    const reject = vi.spyOn(authorisationApi, 'reject').mockResolvedValue({ ...request, status: 'REJECTED' })
    const user = renderPanel()
    const rejectButton = screen.getByRole('button', { name: 'Reject' })
    expect(rejectButton).toBeDisabled()

    await user.type(screen.getByLabelText(/Comment/), '   ')
    expect(rejectButton).toBeDisabled()
    await user.type(screen.getByLabelText(/Comment/), 'Over budget')
    await user.click(rejectButton)
    expect(reject).toHaveBeenCalledWith(12, 2, 'Over budget')
  })

  it('shows why a decision failed', async () => {
    vi.spyOn(authorisationApi, 'approve')
      .mockRejectedValueOnce(new ApiError('Step 2 was already decided', 400))
      .mockRejectedValueOnce(new ApiError('Not an approver', 403))
    const user = renderPanel()

    await user.click(screen.getByRole('button', { name: 'Approve step 2' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Step 2 was already decided')
    await user.click(screen.getByRole('button', { name: 'Approve step 2' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("You don't have permission to decide this step.")
  })
})
