import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableColumnFilter,
  type DataTableProps,
  type DataTableSorting,
} from '@/components/data-table'

type Item = {
  id: string
  code: string
  name: string
  status: 'Open' | 'Closed'
  price: number | null
  date: string | null
}

const items: Item[] = [
  { id: '1', code: 'A-10', name: 'banana', status: 'Open', price: 30, date: '2026-01-10' },
  { id: '2', code: 'A-2', name: 'Apple', status: 'Closed', price: null, date: '2026-03-05' },
  { id: '3', code: 'B-7', name: 'cherry pie', status: 'Open', price: 5, date: null },
  { id: '4', code: 'C-1', name: 'Date', status: 'Closed', price: 120, date: '2026-02-20' },
]

const helper = createDataTableColumnHelper<Item>()
const columns = helper.columns([
  helper.accessor('code', { header: 'Code', meta: { filter: { enabled: true, type: 'text' } } }),
  helper.accessor('name', { header: 'Name' }),
  helper.accessor('status', {
    header: 'Status',
    enableSorting: false,
    enableGlobalFilter: false,
    meta: {
      badge: { enabled: true, variant: ({ value }) => (value === 'Open' ? 'success' : 'default') },
      filter: {
        enabled: true,
        type: 'select',
        options: [
          { label: 'Open', value: 'Open' },
          { label: 'Closed', value: 'Closed' },
        ],
      },
    },
  }),
  helper.accessor('price', { header: 'Price', meta: { filter: { enabled: true, type: 'number' } } }),
  helper.accessor('date', { header: 'Date', meta: { filter: { enabled: true, type: 'dateRange' } } }),
])

const getRowId = (row: Item) => row.id

function renderTable(props: Partial<DataTableProps<Item>> = {}) {
  const user = userEvent.setup()
  const result = render(
    <DataTable
      columns={columns}
      data={items}
      getRowId={getRowId}
      enableSorting
      enableGlobalSearch
      searchDebounceMs={0}
      {...props}
    />,
  )
  return { user, ...result }
}

/** Codes of the visible rows, in order. */
function visibleCodes() {
  const [, body] = screen.getAllByRole('rowgroup')
  return within(body!)
    .queryAllByRole('row')
    .filter((row) => row.hasAttribute('data-row-id'))
    .map((row) => within(row).getAllByRole('cell')[0]!.textContent)
}

/** The toolbar search (filter inputs are search boxes too, so match by name). */
function searchBox() {
  return screen.getByRole('searchbox', { name: 'Search' })
}

function header(name: string) {
  return screen.getByRole('columnheader', { name: new RegExp(name) })
}

async function openFilters(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: /^Filters/ }))
}

describe('sorting (client mode)', () => {
  it('cycles ascending → descending → unsorted on header click', async () => {
    const { user } = renderTable()
    const sortName = within(header('Name')).getByRole('button')

    expect(header('Name')).toHaveAttribute('aria-sort', 'none')
    await user.click(sortName)
    expect(header('Name')).toHaveAttribute('aria-sort', 'ascending')
    expect(visibleCodes()).toEqual(['A-2', 'A-10', 'B-7', 'C-1']) // Apple, banana, cherry, Date

    await user.click(sortName)
    expect(header('Name')).toHaveAttribute('aria-sort', 'descending')
    expect(visibleCodes()).toEqual(['C-1', 'B-7', 'A-10', 'A-2'])

    await user.click(sortName)
    expect(header('Name')).toHaveAttribute('aria-sort', 'none')
    expect(visibleCodes()).toEqual(['A-10', 'A-2', 'B-7', 'C-1']) // original order
  })

  it('sorts numbers and dates by type, keeping blanks last both ways', async () => {
    const { user } = renderTable()
    const sortPrice = within(header('Price')).getByRole('button')
    await user.click(sortPrice)
    expect(visibleCodes()).toEqual(['B-7', 'A-10', 'C-1', 'A-2']) // 5, 30, 120, null
    await user.click(sortPrice)
    expect(visibleCodes()).toEqual(['C-1', 'A-10', 'B-7', 'A-2']) // 120, 30, 5, null

    await user.click(within(header('Date')).getByRole('button'))
    expect(visibleCodes()).toEqual(['A-10', 'C-1', 'A-2', 'B-7']) // Jan, Feb, Mar, null
  })

  it('keeps sorting off for columns that opt out, and when the table has it disabled', () => {
    renderTable()
    expect(within(header('Status')).queryByRole('button')).toBeNull()
    expect(header('Status')).not.toHaveAttribute('aria-sort')
  })

  it('has no sort buttons when enableSorting is false', () => {
    renderTable({ enableSorting: false })
    expect(within(header('Name')).queryByRole('button')).toBeNull()
  })

  it('shows the active sort and clears it from the toolbar', async () => {
    const { user } = renderTable()
    await user.click(within(header('Name')).getByRole('button'))
    expect(screen.getByText(/Sorted by Name/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Clear sorting' }))
    expect(header('Name')).toHaveAttribute('aria-sort', 'none')
  })

  it('does not mutate the input data', async () => {
    const data = [...items]
    const { user } = renderTable({ data })
    await user.click(within(header('Name')).getByRole('button'))
    expect(data.map((item) => item.id)).toEqual(['1', '2', '3', '4'])
  })
})

describe('global search (client mode)', () => {
  it('matches case-insensitively across searchable columns only', async () => {
    const { user } = renderTable()
    const search = searchBox()

    await user.type(search, 'CHERRY')
    expect(visibleCodes()).toEqual(['B-7'])

    // "status" opted out of global search, so "Closed" finds nothing.
    await user.clear(search)
    await user.type(search, 'closed')
    expect(visibleCodes()).toEqual([])
    expect(screen.getByText('No records match your search or filters.')).toBeInTheDocument()
  })

  it('keeps the search when sorting, and clears it with the clear button', async () => {
    const { user } = renderTable()
    await user.type(searchBox(), 'a-')
    await user.click(within(header('Name')).getByRole('button'))
    expect(visibleCodes()).toEqual(['A-2', 'A-10'])
    expect(searchBox()).toHaveValue('a-')
    expect(screen.getByText('2 of 4 records')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear search' }))
    expect(visibleCodes()).toHaveLength(4)
    expect(screen.getByText('4 records')).toBeInTheDocument()
  })
})

describe('column filters (client mode)', () => {
  it('filters by text, select, number and date range', async () => {
    const { user } = renderTable()
    await openFilters(user)

    await user.type(screen.getByLabelText('Code'), 'a-')
    expect(visibleCodes()).toEqual(['A-10', 'A-2'])
    await user.click(screen.getByRole('button', { name: 'Clear Code filter' }))

    await user.selectOptions(screen.getByLabelText('Status'), 'Closed')
    expect(visibleCodes()).toEqual(['A-2', 'C-1'])
    await user.selectOptions(screen.getByLabelText('Status'), '')
    expect(visibleCodes()).toHaveLength(4)

    await user.selectOptions(screen.getByLabelText('Price comparison'), 'gt')
    await user.type(screen.getByLabelText('Price value'), '20')
    expect(visibleCodes()).toEqual(['A-10', 'C-1'])
    await user.selectOptions(screen.getByLabelText('Price comparison'), 'between')
    await user.type(screen.getByLabelText('Price minimum'), '1')
    await user.type(screen.getByLabelText('Price maximum'), '40')
    expect(visibleCodes()).toEqual(['A-10', 'B-7'])
    await user.click(screen.getByRole('button', { name: 'Clear Price filter' }))

    await user.type(screen.getByLabelText('Date from'), '2026-02-01')
    expect(visibleCodes()).toEqual(['A-2', 'C-1'])
    await user.type(screen.getByLabelText('Date to'), '2026-02-28')
    expect(visibleCodes()).toEqual(['C-1'])
  })

  it('does not treat an empty number as zero', async () => {
    const { user } = renderTable()
    await openFilters(user)
    await user.type(screen.getByLabelText('Price value'), '5')
    expect(visibleCodes()).toEqual(['B-7'])
    await user.clear(screen.getByLabelText('Price value'))
    expect(visibleCodes()).toHaveLength(4)
  })

  it('rejects an inverted date range without filtering', async () => {
    const { user } = renderTable()
    await openFilters(user)
    await user.type(screen.getByLabelText('Date from'), '2026-03-01')
    await user.type(screen.getByLabelText('Date to'), '2026-01-01')
    expect(screen.getByRole('alert')).toHaveTextContent('Start date is after end date')
    expect(visibleCodes()).toEqual(['A-2']) // only the valid "from" bound applies
  })

  it('combines search, filters and sorting; clear filters keeps search and sorting', async () => {
    const { user } = renderTable()
    await user.type(searchBox(), '-') // every code contains "-"
    await openFilters(user)
    await user.selectOptions(screen.getByLabelText('Status'), 'Open')
    await user.click(within(header('Price')).getByRole('button'))
    expect(visibleCodes()).toEqual(['B-7', 'A-10']) // open only, by price

    expect(screen.getByRole('button', { name: /^Filters/ })).toHaveTextContent('1')
    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(screen.getByLabelText('Status')).toHaveValue('')
    expect(searchBox()).toHaveValue('-')
    expect(header('Price')).toHaveAttribute('aria-sort', 'ascending')
  })

  it('clears search and filters with "Clear all", and from the no-results state', async () => {
    const { user } = renderTable()
    await openFilters(user)
    await user.type(screen.getByLabelText('Code'), 'zzz')
    expect(screen.getByText('No records match your search or filters.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Clear search and filters' }))
    expect(visibleCodes()).toHaveLength(4)
    expect(screen.getByLabelText('Code')).toHaveValue('')

    await user.type(searchBox(), 'apple')
    await user.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(searchBox()).toHaveValue('')
    expect(visibleCodes()).toHaveLength(4)
  })

  it('keeps badges and other cell rendering while filtering', async () => {
    const { user } = renderTable()
    await user.type(searchBox(), 'banana')
    const body = screen.getAllByRole('rowgroup')[1]!
    expect(within(body).getByText('Open').closest('.data-table-badge')).toHaveAttribute('data-variant', 'success')
  })
})

describe('server mode', () => {
  it('reports state changes and does not sort or filter locally', async () => {
    const onSortingChange = vi.fn()
    const onGlobalFilterChange = vi.fn()
    const onColumnFiltersChange = vi.fn()
    const { user } = renderTable({ mode: 'server', onSortingChange, onGlobalFilterChange, onColumnFiltersChange })

    await user.click(within(header('Name')).getByRole('button'))
    expect(onSortingChange).toHaveBeenLastCalledWith([{ id: 'name', desc: false }])
    expect(visibleCodes()).toEqual(['A-10', 'A-2', 'B-7', 'C-1']) // untouched order

    await user.type(searchBox(), 'cherry')
    expect(onGlobalFilterChange).toHaveBeenLastCalledWith('cherry')
    expect(visibleCodes()).toHaveLength(4) // not filtered locally

    await openFilters(user)
    await user.selectOptions(screen.getByLabelText('Status'), 'Closed')
    expect(onColumnFiltersChange).toHaveBeenLastCalledWith([{ id: 'status', value: { type: 'select', value: 'Closed' } }])
    expect(visibleCodes()).toHaveLength(4)
    expect(screen.queryByText(/of 4 records/)).toBeNull() // no client-side count in server mode
  })

  it('debounces search and skips duplicate or no-op updates', async () => {
    const onGlobalFilterChange = vi.fn()
    const onColumnFiltersChange = vi.fn()
    const { user } = renderTable({
      mode: 'server',
      searchDebounceMs: 50,
      onGlobalFilterChange,
      onColumnFiltersChange,
    })

    await user.type(searchBox(), 'pie')
    expect(onGlobalFilterChange).not.toHaveBeenCalled()
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(onGlobalFilterChange).toHaveBeenCalledTimes(1)
    expect(onGlobalFilterChange).toHaveBeenCalledWith('pie')

    // Adding trailing spaces does not change the settled query.
    await user.type(searchBox(), '   ')
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(onGlobalFilterChange).toHaveBeenCalledTimes(1)

    // Clearing filters that are already empty sends nothing.
    await openFilters(user)
    expect(screen.queryByRole('button', { name: 'Clear filters' })).toBeNull()
    await user.selectOptions(screen.getByLabelText('Status'), '')
    expect(onColumnFiltersChange).not.toHaveBeenCalled()
  })

  it('works with fully controlled state and shows the no-results state for an empty filtered response', async () => {
    function Parent() {
      const [sorting, setSorting] = useState<DataTableSorting>([{ id: 'price', desc: true }])
      const [search, setSearch] = useState('')
      const [filters, setFilters] = useState<DataTableColumnFilter[]>([])
      const data = search ? [] : items // pretend the server found nothing for any search
      return (
        <>
          <output data-testid="state">{JSON.stringify({ sorting, search, filters })}</output>
          <DataTable
            mode="server"
            columns={columns}
            data={data}
            getRowId={getRowId}
            enableSorting
            enableGlobalSearch
            searchDebounceMs={0}
            sorting={sorting}
            onSortingChange={setSorting}
            globalFilter={search}
            onGlobalFilterChange={setSearch}
            columnFilters={filters}
            onColumnFiltersChange={setFilters}
          />
        </>
      )
    }
    const user = userEvent.setup()
    render(<Parent />)

    expect(header('Price')).toHaveAttribute('aria-sort', 'descending')
    await user.type(searchBox(), 'x')
    expect(screen.getByTestId('state')).toHaveTextContent('"search":"x"')
    expect(screen.getByText('No records match your search or filters.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear search and filters' }))
    expect(screen.getByTestId('state')).toHaveTextContent('"search":""')
    expect(searchBox()).toHaveValue('')
    expect(header('Price')).toHaveAttribute('aria-sort', 'descending') // sorting kept
  })
})

describe('keyboard', () => {
  it('sorts with Enter on a focused header button and opens filters with the keyboard', async () => {
    const { user } = renderTable()
    within(header('Name')).getByRole('button').focus()
    await user.keyboard('{Enter}')
    expect(header('Name')).toHaveAttribute('aria-sort', 'ascending')

    const filtersButton = screen.getByRole('button', { name: /^Filters/ })
    filtersButton.focus()
    await user.keyboard('{Enter}')
    expect(filtersButton).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('group', { name: 'Column filters' })).toBeVisible()
  })
})
