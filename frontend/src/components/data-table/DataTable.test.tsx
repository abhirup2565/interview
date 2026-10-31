import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { createDataTableColumnHelper, DataTable } from '@/components/data-table'

type Item = {
  id: number
  name: string
  price: number | null
  note?: string | null
  tags?: string[]
}

const helper = createDataTableColumnHelper<Item>()

const columns = helper.columns([
  helper.accessor('name', { header: 'Name', size: 200 }),
  helper.accessor('price', {
    header: 'Price',
    meta: { align: 'right', cellClassName: 'price-cell' },
    cell: (context) => {
      const value = context.getValue()
      return value === null ? 'n/a' : <strong>${value.toFixed(2)}</strong>
    },
  }),
  helper.accessor('note', { header: 'Note' }),
  helper.accessor('tags', { header: 'Tags' }),
  helper.display({
    id: 'actions',
    header: 'Actions',
    cell: (context) => <button type="button">Open {context.row.original.name}</button>,
  }),
])

const items: Item[] = [
  { id: 1, name: 'Apple', price: 1.5, note: 'Fresh', tags: ['fruit'] },
  { id: 2, name: 'Bread', price: null, note: null },
  { id: 3, name: 'Cheese', price: 12, note: '' },
]

const getRowId = (item: Item) => `item-${item.id}`

function bodyRows() {
  const [, body] = screen.getAllByRole('rowgroup')
  return within(body!).queryAllByRole('row')
}

describe('DataTable', () => {
  it('renders headers, rows and custom cells', () => {
    render(<DataTable columns={columns} data={items} getRowId={getRowId} caption="Groceries" />)

    expect(screen.getByRole('table', { name: 'Groceries' })).toBeInTheDocument()
    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual([
      'Name',
      'Price',
      'Note',
      'Tags',
      'Actions',
    ])
    expect(bodyRows()).toHaveLength(3)
    expect(screen.getByText('$1.50').tagName).toBe('STRONG')
    expect(screen.getByText('n/a')).toBeInTheDocument()
  })

  it('uses getRowId for row identity', () => {
    render(<DataTable columns={columns} data={items} getRowId={getRowId} />)
    expect(bodyRows().map((row) => row.getAttribute('data-row-id'))).toEqual(['item-1', 'item-2', 'item-3'])
  })

  it('shows a placeholder for null, undefined, empty and non-text values in default cells', () => {
    render(<DataTable columns={columns} data={items} getRowId={getRowId} />)
    const [apple, bread, cheese] = bodyRows()

    // Note: "Fresh" / null / ""  — Tags: array (not renderable as text) / undefined / undefined
    expect(within(apple!).getByText('Fresh')).toBeInTheDocument()
    expect(within(apple!).getAllByLabelText('No value')).toHaveLength(1)
    expect(within(bread!).getAllByLabelText('No value')).toHaveLength(2)
    expect(within(cheese!).getAllByLabelText('No value')).toHaveLength(2)
  })

  it('applies column meta: alignment, class names and widths', () => {
    render(<DataTable columns={columns} data={items} getRowId={getRowId} />)
    const priceCell = screen.getByText('$1.50').closest('td')!
    expect(priceCell).toHaveClass('data-table__cell--align-right', 'price-cell')
    expect(screen.getByRole('columnheader', { name: 'Name' })).toHaveStyle({ width: '200px' })
    // Columns without a configured size get no inline width.
    expect(screen.getByRole('columnheader', { name: 'Note' }).style.width).toBe('')
  })

  it('shows the empty message when there is no data', () => {
    render(<DataTable columns={columns} data={[]} getRowId={getRowId} emptyMessage="Nothing here yet" />)
    const cell = screen.getByText('Nothing here yet')
    expect(cell.tagName).toBe('TD')
    expect(cell).toHaveAttribute('colspan', '5')
  })

  it('shows skeleton rows while loading with no data', () => {
    const { container } = render(
      <DataTable columns={columns} data={[]} getRowId={getRowId} loading loadingRowCount={3} />,
    )
    expect(screen.getByRole('table', { hidden: true })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('status')).toHaveTextContent('Loading records')
    expect(container.querySelectorAll('.data-table__skeleton')).toHaveLength(3 * 5)
    expect(screen.queryByText('No records found')).not.toBeInTheDocument()
  })

  it('keeps rows visible while refreshing', () => {
    const { container } = render(<DataTable columns={columns} data={items} getRowId={getRowId} loading />)
    expect(bodyRows()).toHaveLength(3)
    expect(container.querySelector('.data-table__progress')).toBeInTheDocument()
    expect(container.querySelector('.data-table__skeleton')).not.toBeInTheDocument()
  })

  it('calls onRowClick for row clicks and Enter, but not for buttons inside the row', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(<DataTable columns={columns} data={items} getRowId={getRowId} onRowClick={onRowClick} />)

    await user.click(screen.getByText('Apple'))
    expect(onRowClick).toHaveBeenCalledWith(items[0])

    await user.click(screen.getByRole('button', { name: 'Open Bread' }))
    expect(onRowClick).toHaveBeenCalledTimes(1)

    const cheeseRow = bodyRows()[2]!
    cheeseRow.focus()
    await user.keyboard('{Enter}')
    expect(onRowClick).toHaveBeenLastCalledWith(items[2])
    expect(onRowClick).toHaveBeenCalledTimes(2)
  })

  it('does not make rows focusable without onRowClick', () => {
    render(<DataTable columns={columns} data={items} getRowId={getRowId} />)
    expect(bodyRows()[0]).not.toHaveAttribute('tabindex')
  })
})
