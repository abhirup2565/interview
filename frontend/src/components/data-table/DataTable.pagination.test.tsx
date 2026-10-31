import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableColumnFilter,
  type DataTablePagination,
  type DataTableProps,
} from '@/components/data-table'

type Row = { id: string; n: number; group: 'even' | 'odd' }

/** Rows 1…count, numbered by `n`. */
function makeRows(count: number, offset = 0): Row[] {
  return Array.from({ length: count }, (_, i) => {
    const n = offset + i + 1
    return { id: `r${n}`, n, group: n % 2 === 0 ? 'even' : 'odd' }
  })
}

const helper = createDataTableColumnHelper<Row>()
const columns = helper.columns([
  helper.accessor('n', { header: 'Number' }),
  helper.accessor('group', {
    header: 'Group',
    meta: {
      filter: {
        enabled: true,
        type: 'select',
        options: [
          { label: 'Even', value: 'even' },
          { label: 'Odd', value: 'odd' },
        ],
      },
    },
  }),
])
const getRowId = (row: Row) => row.id

function renderTable(props: Partial<DataTableProps<Row>> = {}) {
  const user = userEvent.setup()
  const result = render(
    <DataTable
      columns={columns}
      data={makeRows(23)}
      getRowId={getRowId}
      enablePagination
      pageSize={10}
      searchDebounceMs={0}
      {...props}
    />,
  )
  return { user, ...result }
}

function visibleNumbers() {
  const [, body] = screen.getAllByRole('rowgroup')
  return within(body!)
    .queryAllByRole('row')
    .filter((row) => row.hasAttribute('data-row-id'))
    .map((row) => Number(within(row).getAllByRole('cell')[0]!.textContent))
}

const summary = () => screen.getByText(/^Showing/).textContent
const indicator = () => screen.getByText(/^Page \d/).textContent
const button = (name: string) => screen.getByRole('button', { name })

describe('client-side pagination', () => {
  it('starts on page 1 and shows the range, total and page count', () => {
    renderTable()
    expect(visibleNumbers()).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    expect(summary()).toBe('Showing 1–10 of 23 records')
    expect(indicator()).toBe('Page 1 of 3')
    expect(button('First page')).toBeDisabled()
    expect(button('Previous page')).toBeDisabled()
    expect(button('Next page')).toBeEnabled()
    expect(button('Last page')).toBeEnabled()
  })

  it('navigates next, previous, last and first', async () => {
    const { user } = renderTable()
    await user.click(button('Next page'))
    expect(visibleNumbers()[0]).toBe(11)
    expect(summary()).toBe('Showing 11–20 of 23 records')

    await user.click(button('Last page'))
    expect(visibleNumbers()).toEqual([21, 22, 23])
    expect(summary()).toBe('Showing 21–23 of 23 records')
    expect(indicator()).toBe('Page 3 of 3')
    expect(button('Next page')).toBeDisabled()
    expect(button('Last page')).toBeDisabled()

    await user.click(button('Previous page'))
    expect(indicator()).toBe('Page 2 of 3')
    await user.click(button('First page'))
    expect(visibleNumbers()[0]).toBe(1)
  })

  it('changes page size, going back to the first page', async () => {
    const { user } = renderTable()
    await user.click(button('Last page'))
    await user.selectOptions(screen.getByLabelText('Rows per page'), '25')
    expect(visibleNumbers()).toHaveLength(23)
    expect(summary()).toBe('Showing 1–23 of 23 records')
    expect(indicator()).toBe('Page 1 of 1')
    expect(button('Next page')).toBeDisabled()
  })

  it('handles a single page and no records', () => {
    const { rerender } = renderTable({ data: makeRows(4) })
    expect(summary()).toBe('Showing 1–4 of 4 records')
    expect(button('Next page')).toBeDisabled()
    expect(button('Previous page')).toBeDisabled()

    rerender(<DataTable columns={columns} data={[]} getRowId={getRowId} enablePagination pageSize={10} />)
    expect(summary()).toBe('Showing 0–0 of 0 records')
    expect(indicator()).toBe('Page 1 of 1')
    expect(screen.getByText('No records found')).toBeInTheDocument()
  })

  it('filters the full dataset, then pages it, and resets to page 1', async () => {
    const { user } = renderTable()
    await user.click(button('Last page'))
    await user.click(screen.getByRole('button', { name: /^Filters/ }))
    await user.selectOptions(screen.getByLabelText('Group'), 'even')

    expect(indicator()).toBe('Page 1 of 2')
    expect(summary()).toBe('Showing 1–10 of 11 records') // 11 even numbers in 1…23
    expect(visibleNumbers()).toEqual([2, 4, 6, 8, 10, 12, 14, 16, 18, 20])
  })

  it('sorts the full dataset before paging, and resets to page 1', async () => {
    const { user } = renderTable({ enableSorting: true })
    await user.click(button('Next page'))
    const sortNumber = within(screen.getByRole('columnheader', { name: /Number/ })).getByRole('button')
    await user.click(sortNumber) // ascending
    await user.click(sortNumber) // descending
    expect(indicator()).toBe('Page 1 of 3')
    expect(visibleNumbers()).toEqual([23, 22, 21, 20, 19, 18, 17, 16, 15, 14])
    await user.click(button('Last page'))
    expect(visibleNumbers()).toEqual([3, 2, 1])
  })

  it('moves to the last page when rows are removed and the page no longer exists', async () => {
    const { user, rerender } = renderTable()
    await user.click(button('Last page'))
    expect(indicator()).toBe('Page 3 of 3')

    rerender(<DataTable columns={columns} data={makeRows(12)} getRowId={getRowId} enablePagination pageSize={10} />)
    expect(indicator()).toBe('Page 2 of 2')
    expect(visibleNumbers()).toEqual([11, 12])
  })

  it('keeps the page when rows are added', async () => {
    const { user, rerender } = renderTable()
    await user.click(button('Next page'))
    rerender(<DataTable columns={columns} data={makeRows(40)} getRowId={getRowId} enablePagination pageSize={10} />)
    expect(indicator()).toBe('Page 2 of 4')
  })

  it('reports changes in controlled mode and clamps an invalid page index', () => {
    const onPaginationChange = vi.fn()
    renderTable({ pagination: { pageIndex: 99, pageSize: 10 }, onPaginationChange })
    expect(onPaginationChange).toHaveBeenCalledWith({ pageIndex: 2, pageSize: 10 })
  })

  it('shows every row and no footer when pagination is off', () => {
    renderTable({ enablePagination: false })
    expect(visibleNumbers()).toHaveLength(23)
    expect(screen.queryByRole('navigation', { name: 'Pagination' })).toBeNull()
  })

  it('is keyboard operable', async () => {
    const { user } = renderTable()
    button('Next page').focus()
    await user.keyboard('{Enter}')
    expect(indicator()).toBe('Page 2 of 3')
  })
})

describe('server-side pagination', () => {
  it('shows the server page as-is and uses the server total', () => {
    renderTable({
      mode: 'server',
      data: makeRows(25, 25), // rows 26…50, i.e. page 2 of the server result
      rowCount: 156,
      pagination: { pageIndex: 1, pageSize: 25 },
      pageSizeOptions: [10, 25, 50],
    })
    expect(visibleNumbers()).toHaveLength(25) // not sliced locally
    expect(visibleNumbers()[0]).toBe(26)
    expect(summary()).toBe('Showing 26–50 of 156 records')
    expect(indicator()).toBe('Page 2 of 7')
  })

  it('asks the parent for the next page instead of slicing', async () => {
    const onPaginationChange = vi.fn()
    const { user } = renderTable({
      mode: 'server',
      data: makeRows(10),
      rowCount: 23,
      pagination: { pageIndex: 0, pageSize: 10 },
      onPaginationChange,
    })
    await user.click(button('Next page'))
    expect(onPaginationChange).toHaveBeenCalledWith({ pageIndex: 1, pageSize: 10 })
    expect(visibleNumbers()[0]).toBe(1) // still the data we were given
  })

  it('sends filter and page reset together, in one render of the parent', async () => {
    const renders: Array<{ filters: DataTableColumnFilter[]; pagination: DataTablePagination }> = []
    function Parent() {
      const [filters, setFilters] = useState<DataTableColumnFilter[]>([])
      const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 2, pageSize: 10 })
      renders.push({ filters, pagination })
      return (
        <DataTable
          mode="server"
          columns={columns}
          data={makeRows(10, 20)}
          getRowId={getRowId}
          rowCount={60}
          enablePagination
          columnFilters={filters}
          onColumnFiltersChange={setFilters}
          pagination={pagination}
          onPaginationChange={setPagination}
        />
      )
    }
    const user = userEvent.setup()
    render(<Parent />)
    await user.click(screen.getByRole('button', { name: /^Filters/ }))
    const before = renders.length
    await user.selectOptions(screen.getByLabelText('Group'), 'odd')

    const after = renders.slice(before)
    // No intermediate render with the new filter but the old page.
    expect(after.some((r) => r.filters.length === 1 && r.pagination.pageIndex === 2)).toBe(false)
    expect(after.at(-1)).toEqual({
      filters: [{ id: 'group', value: { type: 'select', value: 'odd' } }],
      pagination: { pageIndex: 0, pageSize: 10 },
    })
  })

  it('clamps to the last page when the server total shrinks, but not while loading', () => {
    const onPaginationChange = vi.fn()
    const props = {
      mode: 'server' as const,
      columns,
      getRowId,
      enablePagination: true,
      pagination: { pageIndex: 5, pageSize: 10 },
      onPaginationChange,
    }
    const { rerender } = render(<DataTable {...props} data={makeRows(10)} rowCount={100} />)
    rerender(<DataTable {...props} data={[]} rowCount={20} loading />)
    expect(onPaginationChange).not.toHaveBeenCalled()
    rerender(<DataTable {...props} data={[]} rowCount={20} />)
    expect(onPaginationChange).toHaveBeenCalledWith({ pageIndex: 1, pageSize: 10 })
  })

  it('works with an unknown total (pageCount -1)', async () => {
    const onPaginationChange = vi.fn()
    const { user } = renderTable({
      mode: 'server',
      data: makeRows(10, 20),
      pageCount: -1,
      pagination: { pageIndex: 2, pageSize: 10 },
      onPaginationChange,
    })
    expect(summary()).toBe('Showing 21–30')
    expect(indicator()).toBe('Page 3')
    expect(button('Last page')).toBeDisabled()
    await user.click(button('Next page'))
    expect(onPaginationChange).toHaveBeenCalledWith({ pageIndex: 3, pageSize: 10 })
  })
})

describe('compatibility', () => {
  it('keeps search working with pagination (client)', async () => {
    const { user } = renderTable({ enableGlobalSearch: true })
    await user.click(button('Next page'))
    await user.type(screen.getByRole('searchbox', { name: 'Search' }), '2')
    // 2, 12, 20, 21, 22, 23 → back on page 1
    expect(indicator()).toBe('Page 1 of 1')
    expect(visibleNumbers()).toEqual([2, 12, 20, 21, 22, 23])
  })
})
