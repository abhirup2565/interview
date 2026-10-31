import { render, screen, within } from '@testing-library/react'

import { ApprovalTimeline } from '@/features/authorisation/components/ApprovalTimeline'
import type { RequestStep } from '@/services/api/authorisation'

const step = (overrides: Partial<RequestStep>): RequestStep => ({
  step_no: 1,
  is_group: true,
  approver_label: 'HR_MANAGERS',
  status: 'WAITING',
  decided_by: null,
  decided_by_name: null,
  decided_at: null,
  comment: null,
  ...overrides,
})

describe('ApprovalTimeline', () => {
  it('shows each step with its decision, comment and the current step', () => {
    render(
      <ApprovalTimeline
        currentStepNo={2}
        steps={[
          step({ step_no: 1, status: 'APPROVED', decided_by: 'E1', decided_by_name: 'Asha', decided_at: '2026-11-01T09:30:00', comment: 'Fine by HR' }),
          step({ step_no: 2, approver_label: 'FINANCE_MANAGERS', status: 'PENDING' }),
          step({ step_no: 3, approver_label: 'Ravi (E7)', is_group: false, status: 'WAITING' }),
        ]}
      />,
    )
    const items = within(screen.getByRole('list', { name: 'Approval steps' })).getAllByRole('listitem')
    expect(items).toHaveLength(3)

    expect(items[0]).toHaveTextContent('Step 1: HR_MANAGERS')
    expect(items[0]).toHaveTextContent(/Approved by Asha on .*2026/)
    expect(items[0]).toHaveTextContent('Fine by HR')

    expect(items[1]).toHaveAttribute('aria-current', 'step')
    expect(items[1]).toHaveTextContent('Waiting for any one member to decide')
    expect(items[2]).not.toHaveAttribute('aria-current')
    expect(items[2]).toHaveTextContent('Starts after the previous step is approved')
    expect(items[2]).not.toHaveTextContent('any one member')
  })

  it('describes rejected and cancelled steps', () => {
    render(
      <ApprovalTimeline
        currentStepNo={null}
        steps={[
          step({ step_no: 1, status: 'REJECTED', decided_by: 'E2', decided_by_name: 'Meera', decided_at: '2026-11-01T10:00:00', comment: 'Budget missing' }),
          step({ step_no: 2, status: 'CANCELLED' }),
        ]}
      />,
    )
    expect(screen.getByText(/Rejected by Meera/)).toBeInTheDocument()
    expect(screen.getByText('Budget missing')).toBeInTheDocument()
    expect(screen.getByText('Not needed any more')).toBeInTheDocument()
  })
})
