import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import {
  createDataTableColumnHelper,
  DataTable,
  dataTableCellClass,
  type DataTableBadgeVariant,
  type DataTableColumnDef,
} from '@/components/data-table'

type Order = {
  id: string
  ref: string
  status: string | null
  amount: number | null
  currency: string
  placed: string | null
}

const orders: Order[] = [
  { id: '1', ref: 'A-1', status: 'Approved', amount: 1500, currency: 'USD', placed: '2026-01-05' },
  { id: '2', ref: 'A-2', status: 'Pending', amount: -20, currency: 'EUR', placed: 'garbage' },
  { id: '3', ref: 'A-3', status: 'Rejected', amount: null, currency: 'USD', placed: null },
  { id: '4', ref: 'A-4', status: 'Unknown', amount: 0, currency: 'USD', placed: '2026-12-31' },
  { id: '5', ref: '', status: null, amount: 7, currency: 'USD', placed: '2026-02-01' },
]

const helper = createDataTableColumnHelper<Order>()
const getRowId = (row: Order) => row.id

function renderTable(columns: DataTableColumnDef<Order>[], data: Order[] = orders) {
  return render(<DataTable columns={columns} data={data} getRowId={getRowId} />)
}

function rowFor(ref: string) {
  const [, body] = screen.getAllByRole('rowgroup')
  return within(body!)
    .getAllByRole('row')
    .find((row) => row.getAttribute('data-row-id') === orders.find((order) => order.ref === ref)?.id)!
}

function badgeVariant(element: HTMLElement) {
  return element.closest('.data-table-badge')?.getAttribute('data-variant')
}

const STATUS: Record<string, DataTableBadgeVariant> = {
  Approved: 'success',
  Pending: 'warning',
  Rejected: 'danger',
}

describe('DataTable badges', () => {
  it('maps values to variants through the column callback and falls back to default', () => {
    renderTable(
      helper.columns([
        helper.accessor('status', {
          header: 'Status',
          meta: { badge: { enabled: true, variant: ({ value }) => STATUS[String(value)] } },
        }),
      ]),
    )
    expect(badgeVariant(screen.getByText('Approved'))).toBe('success')
    expect(badgeVariant(screen.getByText('Pending'))).toBe('warning')
    expect(badgeVariant(screen.getByText('Rejected'))).toBe('danger')
    expect(badgeVariant(screen.getByText('Unknown'))).toBe('default') // callback returned undefined
  })

  it('supports every variant, static variants and unsupported values', () => {
    const variants = ['success', 'warning', 'danger', 'info', 'default', 'neon']
    const data = variants.map((variant, index) => ({ ...orders[0]!, id: String(index), status: variant }))
    renderTable(
      helper.columns([
        helper.accessor('status', {
          header: 'Status',
          // Simulates a callback from untyped code returning anything.
          meta: { badge: { enabled: true, variant: ({ value }) => value as DataTableBadgeVariant } },
        }),
      ]),
      data,
    )
    for (const variant of ['success', 'warning', 'danger', 'info', 'default']) {
      expect(badgeVariant(screen.getByText(variant))).toBe(variant)
    }
    expect(badgeVariant(screen.getByText('neon'))).toBe('default')
  })

  it('uses the label formatter when given', () => {
    renderTable(
      helper.columns([
        helper.accessor('status', {
          header: 'Status',
          meta: { badge: { enabled: true, variant: 'info', label: ({ value }) => `#${String(value).toUpperCase()}` } },
        }),
      ]),
      orders.slice(0, 1),
    )
    expect(badgeVariant(screen.getByText('#APPROVED'))).toBe('info')
  })

  it('shows no badge when disabled, and the placeholder instead of an empty badge', () => {
    renderTable(
      helper.columns([
        helper.accessor('status', { header: 'Status', meta: { badge: { enabled: false, variant: 'success' } } }),
        helper.accessor('ref', { header: 'Ref', meta: { badge: { enabled: true } } }),
      ]),
    )
    expect(document.querySelectorAll('.data-table-badge')).toHaveLength(4) // the 4 non-empty refs only
    expect(badgeVariant(screen.getByText('Approved'))).toBeUndefined()
    expect(within(rowFor('')).getAllByLabelText('No value')).toHaveLength(2) // null status + empty ref
  })

  it('wraps custom renderer output instead of discarding it', () => {
    renderTable(
      helper.columns([
        helper.accessor('status', {
          header: 'Status',
          cell: (context) => <em>{context.getValue()} (custom)</em>,
          meta: { badge: { enabled: true, variant: 'success' } },
        }),
      ]),
      orders.slice(0, 1),
    )
    const custom = screen.getByText('Approved (custom)')
    expect(custom.tagName).toBe('EM')
    expect(badgeVariant(custom)).toBe('success')
  })
})

describe('DataTable formatting and conditional styling', () => {
  const columns = helper.columns([
    helper.accessor('ref', { header: 'Ref' }),
    helper.accessor('amount', {
      header: 'Amount',
      meta: {
        format: { type: 'currency', currency: ({ row }) => row.currency, locale: 'en-US' },
        cellClassName: ({ value }) => (typeof value === 'number' && value < 0 ? dataTableCellClass.negative : undefined),
      },
    }),
    helper.accessor('placed', { header: 'Placed', meta: { format: { type: 'date', locale: 'en-US' } } }),
  ])

  it('formats currency per row and dates, with placeholders for null and invalid values', () => {
    renderTable(columns)
    expect(within(rowFor('A-1')).getByText('$1,500.00')).toBeInTheDocument()
    expect(within(rowFor('A-1')).getByText('Jan 5, 2026')).toBeInTheDocument()
    expect(within(rowFor('A-2')).getByText('-€20.00')).toBeInTheDocument()
    expect(within(rowFor('A-2')).getAllByLabelText('No value')).toHaveLength(1) // invalid date
    expect(within(rowFor('A-3')).getAllByLabelText('No value')).toHaveLength(2) // null amount + null date
    expect(within(rowFor('A-4')).getByText('$0.00')).toBeInTheDocument() // zero is a value, not empty
  })

  it('applies conditional classes only to matching cells', () => {
    renderTable(columns)
    expect(within(rowFor('A-2')).getByText('-€20.00').closest('td')).toHaveClass('data-table__cell--negative')
    expect(within(rowFor('A-1')).getByText('$1,500.00').closest('td')).not.toHaveClass('data-table__cell--negative')
    // The row itself is untouched.
    expect(rowFor('A-2')).not.toHaveClass('data-table__cell--negative')
  })

  it('lets a custom renderer override the column format', () => {
    renderTable(
      helper.columns([
        helper.accessor('amount', {
          header: 'Amount',
          cell: (context) => `raw:${context.getValue()}`,
          meta: { format: { type: 'currency', currency: 'USD' } },
        }),
      ]),
      orders.slice(0, 1),
    )
    expect(screen.getByText('raw:1500')).toBeInTheDocument()
  })
})

describe('DataTable tooltips', () => {
  it('shows static content on hover and hides it on mouse leave', async () => {
    const user = userEvent.setup()
    renderTable(
      helper.columns([helper.accessor('ref', { header: 'Ref', meta: { tooltip: { enabled: true, content: 'Order reference' } } })]),
      orders.slice(0, 1),
    )
    await user.hover(screen.getByText('A-1'))
    const tooltip = await screen.findByRole('tooltip')
    expect(tooltip).toHaveTextContent('Order reference')
    expect(screen.getByText('A-1').closest('.data-table-tooltip__trigger')).toHaveAttribute('aria-describedby', tooltip.id)

    await user.unhover(screen.getByText('A-1'))
    await waitForTooltipToClose()
  })

  it('builds content from the value and row, and opens on keyboard focus; Escape closes it', async () => {
    const user = userEvent.setup()
    renderTable(
      helper.columns([
        helper.accessor('ref', {
          header: 'Ref',
          meta: {
            tooltip: {
              enabled: true,
              content: ({ value, row }) => (
                <span>
                  {String(value)} costs <strong>{row.amount}</strong>
                </span>
              ),
            },
          },
        }),
      ]),
      orders.slice(0, 1),
    )
    await user.tab() // scroll region
    await user.tab() // tooltip trigger (plain text gets a tab stop)
    const tooltip = screen.getByRole('tooltip')
    expect(tooltip).toHaveTextContent('A-1 costs 1500')
    expect(within(tooltip).getByText('1500').tagName).toBe('STRONG')

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('does not render a tooltip when disabled or when the content is empty', async () => {
    const user = userEvent.setup()
    renderTable(
      helper.columns([
        helper.accessor('ref', { header: 'Ref', meta: { tooltip: { enabled: false, content: 'Hidden' } } }),
        helper.accessor('status', { header: 'Status', meta: { tooltip: { enabled: true, content: () => '   ' } } }),
        helper.accessor('placed', { header: 'Placed', meta: { tooltip: { enabled: true, content: null } } }),
      ]),
      orders.slice(0, 1),
    )
    expect(document.querySelector('.data-table-tooltip__trigger')).toBeNull()
    await user.hover(screen.getByText('A-1'))
    await user.hover(screen.getByText('Approved'))
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
  })

  it('defaults to the value as text and skips empty values', () => {
    renderTable(
      helper.columns([helper.accessor('status', { header: 'Status', meta: { tooltip: { enabled: true } } })]),
      orders.filter((order) => order.ref === 'A-1' || order.ref === ''),
    )
    expect(document.querySelectorAll('.data-table-tooltip__trigger')).toHaveLength(1) // null status has none
  })

  it('does not add a tab stop or block clicks when the cell already has a button', async () => {
    const user = userEvent.setup()
    const onClick = vi.fn()
    renderTable(
      helper.columns([
        helper.display({
          id: 'open',
          header: 'Open',
          cell: () => (
            <button type="button" onClick={onClick}>
              Open
            </button>
          ),
          meta: { tooltip: { enabled: true, content: 'Opens the order' } },
        }),
      ]),
      orders.slice(0, 1),
    )
    const trigger = screen.getByRole('button', { name: 'Open' }).closest('.data-table-tooltip__trigger')
    expect(trigger).not.toHaveAttribute('tabindex')

    await user.tab() // scroll region
    await user.tab() // the button itself
    expect(screen.getByRole('button', { name: 'Open' })).toHaveFocus()
    expect(screen.getByRole('tooltip')).toHaveTextContent('Opens the order')

    await user.click(screen.getByRole('button', { name: 'Open' }))
    expect(onClick).toHaveBeenCalledTimes(1)
  })

  it('wraps a badge without replacing it', async () => {
    const user = userEvent.setup()
    renderTable(
      helper.columns([
        helper.accessor('status', {
          header: 'Status',
          meta: { badge: { enabled: true, variant: 'success' }, tooltip: { enabled: true, content: 'Approval status' } },
        }),
      ]),
      orders.slice(0, 1),
    )
    expect(badgeVariant(screen.getByText('Approved'))).toBe('success')
    await user.hover(screen.getByText('Approved'))
    expect(await screen.findByRole('tooltip')).toHaveTextContent('Approval status')
  })
})

async function waitForTooltipToClose() {
  await new Promise((resolve) => setTimeout(resolve, 200))
  expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
}
