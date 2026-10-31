import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import {
  createDataTableColumnHelper,
  createMemoryPreferenceStorage,
  DataTable,
  type DataTablePreferences,
  type DataTablePreferenceStorage,
  type DataTableProps,
} from '@/components/data-table'

type Item = { id: string; name: string; qty: number; note: string | null; status: 'open' | 'closed' }

const items: Item[] = Array.from({ length: 12 }, (_, i) => ({
  id: `i${i + 1}`,
  name: i === 0 ? 'Chairs, office' : `Item ${i + 1}`,
  qty: (i + 1) * 10,
  note: i % 3 === 0 ? null : `note ${i + 1}`,
  status: i % 2 === 0 ? 'open' : 'closed',
}))

const helper = createDataTableColumnHelper<Item>()
const columns = helper.columns([
  helper.accessor('name', { header: 'Name', enableHiding: false, size: 200 }),
  helper.accessor('qty', { header: 'Qty', maxSize: 240, meta: { exportHeader: 'Quantity' } }),
  helper.accessor('note', { header: 'Note' }),
  helper.accessor('status', {
    header: 'Status',
    meta: {
      exportValue: ({ value }) => String(value).toUpperCase(),
      filter: {
        enabled: true,
        type: 'select',
        options: [
          { label: 'Open', value: 'open' },
          { label: 'Closed', value: 'closed' },
        ],
      },
    },
  }),
])
const getRowId = (item: Item) => item.id
const BOM = String.fromCharCode(0xfeff)

function renderTable(props: Partial<DataTableProps<Item>> = {}) {
  const user = userEvent.setup()
  const result = render(<DataTable columns={columns} data={items} getRowId={getRowId} {...props} />)
  return { user, ...result }
}

const headerNames = () => screen.getAllByRole('columnheader').map((th) => th.textContent)

describe('column visibility', () => {
  it('hides and shows columns from the Columns panel; mandatory columns stay', async () => {
    const onColumnVisibilityChange = vi.fn()
    const { user } = renderTable({ enableColumnVisibility: true, onColumnVisibilityChange })
    await user.click(screen.getByRole('button', { name: /^Columns/ }))
    const panel = screen.getByRole('group', { name: 'Columns' })

    expect(within(panel).getByRole('checkbox', { name: /Name/ })).toBeDisabled()
    await user.click(within(panel).getByRole('checkbox', { name: 'Note' }))
    expect(headerNames()).toEqual(['Name', 'Qty', 'Status'])
    expect(screen.queryByText('note 2')).toBeNull() // cells hidden too
    expect(onColumnVisibilityChange).toHaveBeenLastCalledWith({ note: false })
    expect(screen.getByRole('button', { name: /^Columns/ })).toHaveTextContent('1')

    await user.click(within(panel).getByRole('button', { name: 'Show all' }))
    expect(headerNames()).toEqual(['Name', 'Qty', 'Note', 'Status'])
  })

  it('keeps at least one column visible', async () => {
    const { user } = renderTable({ enableColumnVisibility: true, initialState: { columnVisibility: { qty: false, note: false } } })
    await user.click(screen.getByRole('button', { name: /^Columns/ }))
    // Name can't be hidden, so Status is hideable; hide it and Name is the only one left.
    await user.click(screen.getByRole('checkbox', { name: 'Status' }))
    expect(headerNames()).toEqual(['Name'])
  })
})

describe('column resizing', () => {
  it('resizes with the keyboard within the limits and resets with Home', async () => {
    const onClickRow = vi.fn()
    const { user } = renderTable({ enableColumnResizing: true, onRowClick: onClickRow })
    const qtyHandle = screen.getByRole('separator', { name: 'Resize Qty column' })
    const qtyHeader = screen.getByRole('columnheader', { name: /Qty/ })
    expect(qtyHandle).toHaveAttribute('aria-valuenow', '150')
    expect(qtyHeader).toHaveStyle({ width: '150px' })

    qtyHandle.focus()
    await user.keyboard('{ArrowRight}')
    expect(qtyHeader).toHaveStyle({ width: '160px' })
    await user.keyboard('{Shift>}{ArrowRight}{ArrowRight}{/Shift}')
    expect(qtyHeader).toHaveStyle({ width: '240px' }) // capped at maxSize
    await user.keyboard('{Home}')
    expect(qtyHeader).toHaveStyle({ width: '150px' })

    expect(screen.getByRole('separator', { name: 'Resize Name column' })).toHaveAttribute('aria-valuenow', '200')
    expect(screen.getByRole('table')).toHaveStyle({ width: `${200 + 150 * 3}px` })
  })

  it('gives built-in columns no handle', () => {
    renderTable({ enableColumnResizing: true, enableRowSelection: true })
    expect(screen.getAllByRole('separator')).toHaveLength(4) // only the 4 data columns
  })
})

describe('density and error state', () => {
  it('sets the density attribute', () => {
    const { container } = renderTable({ density: 'compact' })
    expect(container.querySelector('.data-table')).toHaveAttribute('data-density', 'compact')
  })

  it('shows the error in the body without rows, and as a banner above rows', async () => {
    const onRetry = vi.fn()
    const { user, rerender } = renderTable({ data: [], error: 'Server down', onRetry })
    expect(screen.getByRole('alert')).toHaveTextContent('Server down')
    expect(screen.queryByText('No records found')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledTimes(1)

    rerender(<DataTable columns={columns} data={items} getRowId={getRowId} error="Refresh failed" />)
    expect(screen.getByRole('alert')).toHaveTextContent('Refresh failed')
    expect(screen.getAllByRole('row').length).toBeGreaterThan(10) // rows still shown
  })
})

describe('export', () => {
  const blobs: Blob[] = []
  const fileNames: string[] = []

  beforeEach(() => {
    blobs.length = 0
    fileNames.length = 0
    URL.createObjectURL = vi.fn((blob: Blob) => {
      blobs.push(blob)
      return 'blob:test'
    })
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      fileNames.push(this.download)
    })
  })
  afterEach(() => vi.restoreAllMocks())

  async function exportCsv(user: ReturnType<typeof userEvent.setup>, item: RegExp) {
    await user.click(screen.getByRole('button', { name: /^Export/ }))
    await user.click(screen.getByRole('menuitem', { name: item }))
    const text = await blobs.at(-1)!.text()
    // Blob.text() decodes as UTF-8 and already drops the BOM; strip it defensively.
    return text.startsWith(BOM) ? text.slice(1) : text
  }

  it('offers page, selected and filtered scopes in client mode', async () => {
    const { user } = renderTable({ enableExport: true, enablePagination: true, pageSize: 5, enableRowSelection: true })
    await user.click(screen.getByRole('button', { name: /^Export/ }))
    expect(within(screen.getByRole('menu')).getAllByRole('menuitem').map((item) => item.textContent)).toEqual([
      'Current page (5)',
      'Selected rows (0)',
      'All rows (12)',
    ])
    expect(screen.getByRole('menuitem', { name: 'Selected rows (0)' })).toHaveAttribute('aria-disabled', 'true')
  })

  it('writes visible exportable columns with friendly headers, escaped values and custom values', async () => {
    const { user } = renderTable({
      enableExport: true,
      enablePagination: true,
      pageSize: 2,
      enableColumnVisibility: true,
      initialState: { columnVisibility: { note: false } },
      exportOptions: { fileName: 'items' },
    })
    const csv = await exportCsv(user, /^Current page/)
    expect(csv).toBe('Name,Quantity,Status\r\n"Chairs, office",10,OPEN\r\nItem 2,20,CLOSED')
    expect(fileNames.at(-1)).toMatch(/^items-page-\d{4}-\d{2}-\d{2}\.csv$/)
    expect(screen.getByText(/Exported 2 rows to items-page-/)).toBeInTheDocument()
  })

  it('exports all filtered rows (not just the page) and selected rows', async () => {
    const { user } = renderTable({ enableExport: true, enablePagination: true, pageSize: 2, enableRowSelection: true })
    await user.click(screen.getByRole('button', { name: /^Filters/ }))
    await user.selectOptions(screen.getByLabelText('Status'), 'closed')
    const filtered = await exportCsv(user, /^All filtered rows \(6\)/)
    expect(filtered.split('\r\n')).toHaveLength(7) // header + 6 closed rows

    await user.click(screen.getByRole('checkbox', { name: 'Select i2' }))
    const selected = await exportCsv(user, /^Selected rows \(1\)/)
    expect(selected).toBe('Name,Quantity,Note,Status\r\nItem 2,20,note 2,CLOSED')
  })

  it('asks the parent to export everything in server mode, and labels partly loaded selections', async () => {
    const onExportAll = vi.fn()
    const { user, rerender } = renderTable({
      mode: 'server',
      data: items.slice(0, 3),
      rowCount: 12,
      enableExport: true,
      enableRowSelection: true,
      enablePagination: true,
      pagination: { pageIndex: 0, pageSize: 3 },
      exportOptions: { onExportAll },
    })
    await user.click(screen.getByRole('checkbox', { name: 'Select i1' }))
    rerender(
      <DataTable
        mode="server"
        columns={columns}
        data={items.slice(3, 6)}
        getRowId={getRowId}
        rowCount={12}
        enableExport
        enableRowSelection
        enablePagination
        pagination={{ pageIndex: 1, pageSize: 3 }}
        selectedRowIds={['i1', 'i9']}
        exportOptions={{ onExportAll }}
      />,
    )
    await user.click(screen.getByRole('button', { name: /^Export/ }))
    expect(screen.getByRole('menuitem', { name: /Selected rows/ })).toHaveTextContent('Selected rows (1 of 2 loaded)')
    await user.click(screen.getByRole('menuitem', { name: 'All matching rows (12)' }))
    await waitFor(() => expect(screen.getByText('Export finished.')).toBeInTheDocument())
    expect(onExportAll).toHaveBeenCalledWith({
      sorting: [],
      globalFilter: '',
      columnFilters: [],
      columns: [
        { id: 'name', header: 'Name' },
        { id: 'qty', header: 'Quantity' },
        { id: 'note', header: 'Note' },
        { id: 'status', header: 'Status' },
      ],
    })
  })
})

describe('saved preferences', () => {
  const saved: DataTablePreferences = {
    version: 1,
    columnVisibility: { note: false },
    columnSizing: { qty: 220 },
    pageSize: 10,
    sorting: [{ id: 'qty', desc: true }],
  }

  it('applies stored preferences on first render', () => {
    const storage = createMemoryPreferenceStorage({ items: saved })
    renderTable({
      preferences: { key: 'items', storage },
      enableColumnVisibility: true,
      enableColumnResizing: true,
      enableSorting: true,
      enablePagination: true,
      pageSizeOptions: [5, 10],
    })
    expect(headerNames()).toEqual(['Name', 'Qty', 'Status'])
    expect(screen.getByRole('columnheader', { name: /Qty/ })).toHaveStyle({ width: '220px' })
    expect(screen.getByRole('columnheader', { name: /Qty/ })).toHaveAttribute('aria-sort', 'descending')
    expect(screen.getByLabelText('Rows per page')).toHaveValue('10')
  })

  it('saves layout changes (debounced) and resets to defaults', async () => {
    const storage = createMemoryPreferenceStorage()
    const { user } = renderTable({
      preferences: { key: 'items', storage },
      enableColumnVisibility: true,
      enableSorting: true,
    })
    await user.click(screen.getByRole('button', { name: /^Columns/ }))
    await user.click(screen.getByRole('checkbox', { name: 'Qty' }))
    await user.click(within(screen.getByRole('columnheader', { name: /Name/ })).getByRole('button'))
    expect(storage.snapshot().items).toBeUndefined() // not yet: debounced
    await waitFor(() =>
      expect(storage.snapshot().items).toEqual({
        version: 1,
        columnVisibility: { qty: false },
        columnSizing: {},
        sorting: [{ id: 'name', desc: false }],
      }),
    )

    await user.click(screen.getByRole('button', { name: 'Reset layout' }))
    expect(headerNames()).toEqual(['Name', 'Qty', 'Note', 'Status'])
    await waitFor(() => expect(storage.snapshot().items).toEqual({ version: 1, columnVisibility: {}, columnSizing: {}, sorting: [] }))
  })

  it('supports async storage and never overrides a controlled slice', async () => {
    let resolve: (value: DataTablePreferences) => void = () => {}
    const storage: DataTablePreferenceStorage = {
      load: () => new Promise<DataTablePreferences>((done) => (resolve = done)),
      save: vi.fn(),
    }
    renderTable({
      preferences: { key: 'items', storage },
      enableColumnVisibility: true,
      enableSorting: true,
      sorting: [{ id: 'name', desc: false }], // controlled by the parent
    })
    expect(headerNames()).toEqual(['Name', 'Qty', 'Note', 'Status'])
    await act(async () => resolve(saved))
    expect(headerNames()).toEqual(['Name', 'Qty', 'Status'])
    expect(screen.getByRole('columnheader', { name: /Name/ })).toHaveAttribute('aria-sort', 'ascending')
  })
})
