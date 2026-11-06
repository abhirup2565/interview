import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'

import { InboundEmailsPage } from '@/features/candidates/pages/InboundEmailsPage'
import { ApiError } from '@/services/api/client'
import { inboundEmailsApi, type InboundEmail } from '@/services/api/inboundEmails'

function mail(overrides: Partial<InboundEmail>): InboundEmail {
  return {
    id: 1,
    message_id: '<1@x>',
    from_address: 'asha@example.com',
    subject: 'Application',
    received_at: '2026-11-06T10:00:00',
    job_code: 'JOB-2026-0011',
    first_name: 'Asha',
    last_name: 'Rao',
    phone: '+919820011111',
    cv_filename: 'cv.pdf',
    status: 'ACCEPTED',
    reason: null,
    candidate_id: 3,
    application_id: 5,
    decided_at: '2026-11-06T10:00:02',
    created_by: 'MAIL_INTAKE',
    created_at: '2026-11-06T10:00:00',
    modified_by: null,
    modified_at: null,
    ...overrides,
  }
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <InboundEmailsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('InboundEmailsPage', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows each mail with its outcome, and why a mail was rejected', async () => {
    vi.spyOn(inboundEmailsApi, 'list').mockResolvedValue({
      items: [
        mail({}),
        mail({ id: 2, from_address: 'ravi@example.com', first_name: null, last_name: null, job_code: null,
               status: 'REJECTED', reason: 'no PDF resume is attached', candidate_id: null, application_id: null }),
        mail({ id: 3, status: 'DUPLICATE', reason: 'Asha Rao already applied to JOB-2026-0011 on 06 Nov 2026' }),
      ],
      total: 3,
    })
    renderPage()

    expect(await screen.findByRole('link', { name: 'Application created' })).toHaveAttribute('href', '/candidates/3')
    expect(screen.getByText('no PDF resume is attached')).toBeInTheDocument()
    expect(screen.getByText(/already applied to JOB-2026-0011/)).toBeInTheDocument()
    const statuses = screen.getAllByRole('cell').map((cell) => cell.textContent)
    expect(statuses).toEqual(expect.arrayContaining(['Accepted', 'Rejected', 'Duplicate']))
  })

  it('asks the server for one status when filtered', async () => {
    const list = vi.spyOn(inboundEmailsApi, 'list').mockResolvedValue({ items: [mail({})], total: 1 })
    renderPage()
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Filters' }))
    await user.selectOptions(screen.getByRole('combobox', { name: /status/i }), 'REJECTED')

    await waitFor(() => expect(list).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'REJECTED' })))
  })

  it('says so when the user may not read mails', async () => {
    vi.spyOn(inboundEmailsApi, 'list').mockRejectedValue(new ApiError('Forbidden', 403))
    renderPage()
    expect(await screen.findByText("You don't have permission to view incoming mails.")).toBeInTheDocument()
  })
})
