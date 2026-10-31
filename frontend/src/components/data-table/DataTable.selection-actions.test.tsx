import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableBulkAction,
  type DataTableProps,
  type DataTableRowAction,
} from '@/components/data-table'

type Item = { id: string; name: string; locked: boolean; status: 'draft' | 'posted' }

const items: Item[] = Array.from({ length: 6 }, (_, i) => ({
  id: `i${i + 1}`,
  name: `Item ${i + 1}`,
  locked: i === 2, // Item 3 can't be selected
  status: i % 2 === 0 ? 'draft' : 'posted',
}))

const helper = createDataTableColumnHelper<Item>()
const columns = helper.columns([
  helper.accessor('name', { header: 'Name' }),
  helper.accessor('status', {
    header: 'Status',
    meta: {
      filter: {
        enabled: true,
        type: 'select',
        options: [
          { label: 'Draft', value: 'draft' },
          { label: 'Posted', value: 'posted' },
        ],
      },
    },
  }),
])
const getRowId = (item: Item) => item.id
const getRowLabel = (item: Item) => item.name
const canSelect = (item: Item) => !item.locked

function renderTable(props: Partial<DataTableProps<Item>> = {}) {
  const user = userEvent.setup()
  const result = render(
    <DataTable
      columns={columns}
      data={items}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      enableRowSelection={canSelect}
      searchDebounceMs={0}
      {...props}
    />,
  )
  return { user, ...result }
}

const rowCheckbox = (name: string) => screen.getByRole('checkbox', { name: `Select ${name}` })
const headerCheckbox = () => screen.getByRole('checkbox', { name: 'Select all rows on this page' }) as HTMLInputElement
const bulkBar = () => screen.queryByRole('region', { name: 'Selected rows' })

describe('row selection', () => {
  it('selects and deselects single rows and reports ids and rows', async () => {
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ onSelectionChange })

    await user.click(rowCheckbox('Item 1'))
    expect(onSelectionChange).toHaveBeenLastCalledWith(['i1'], [items[0]])
    expect(rowCheckbox('Item 1')).toBeChecked()
    expect(rowCheckbox('Item 1').closest('tr')).toHaveClass('data-table__row--selected')
    expect(bulkBar()).toHaveTextContent('1 selected')

    await user.click(rowCheckbox('Item 1'))
    expect(onSelectionChange).toHaveBeenLastCalledWith([], [])
    expect(bulkBar()).toBeNull()
  })

  it('shows the header checkbox as indeterminate, then checked', async () => {
    const { user } = renderTable()
    await user.click(rowCheckbox('Item 2'))
    expect(headerCheckbox().indeterminate).toBe(true)
    expect(headerCheckbox()).not.toBeChecked()

    await user.click(headerCheckbox())
    expect(headerCheckbox()).toBeChecked()
    expect(headerCheckbox().indeterminate).toBe(false)
  })

  it('select-all skips rows that cannot be selected', async () => {
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ onSelectionChange })
    expect(rowCheckbox('Item 3')).toBeDisabled()

    await user.click(headerCheckbox())
    const [ids] = onSelectionChange.mock.lastCall!
    expect(ids).toEqual(['i1', 'i2', 'i4', 'i5', 'i6'])
    expect(rowCheckbox('Item 3')).not.toBeChecked()
  })

  it('select-all affects only the current page and keeps other pages', async () => {
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ onSelectionChange, enablePagination: true, pageSize: 2 })

    await user.click(headerCheckbox()) // page 1: i1, i2
    await user.click(screen.getByRole('button', { name: 'Next page' }))
    expect(headerCheckbox()).not.toBeChecked()
    await user.click(rowCheckbox('Item 4')) // page 2: i3 (locked), i4
    expect(headerCheckbox()).toBeChecked() // every selectable row on this page
    expect(bulkBar()).toHaveTextContent('3 selected (2 not on this page)')

    await user.click(headerCheckbox()) // deselect page 2 only
    expect(onSelectionChange.mock.lastCall![0]).toEqual(['i1', 'i2'])
    await user.click(screen.getByRole('button', { name: 'Previous page' }))
    expect(rowCheckbox('Item 1')).toBeChecked()
  })

  it('keeps selections hidden by a filter', async () => {
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ onSelectionChange })
    await user.click(rowCheckbox('Item 1')) // draft
    await user.click(rowCheckbox('Item 2')) // posted

    await user.click(screen.getByRole('button', { name: /^Filters/ }))
    await user.selectOptions(screen.getByLabelText('Status'), 'posted')
    expect(screen.queryByRole('checkbox', { name: 'Select Item 1' })).toBeNull()
    expect(bulkBar()).toHaveTextContent('2 selected (1 not on this page)')

    await user.selectOptions(screen.getByLabelText('Status'), '')
    expect(rowCheckbox('Item 1')).toBeChecked()
  })

  it('drops ids of rows removed from the data and tells the parent (client mode)', async () => {
    const onSelectionChange = vi.fn()
    const { user, rerender } = renderTable({ onSelectionChange })
    await user.click(rowCheckbox('Item 1'))
    await user.click(rowCheckbox('Item 2'))

    const remaining = items.filter((item) => item.id !== 'i1')
    rerender(
      <DataTable
        columns={columns}
        data={remaining}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        enableRowSelection={canSelect}
        onSelectionChange={onSelectionChange}
      />,
    )
    expect(bulkBar()).toHaveTextContent('1 selected')
    // The parent hears about the dropped id without any user action.
    expect(onSelectionChange).toHaveBeenLastCalledWith(['i2'], [items[1]])
    await user.click(rowCheckbox('Item 4'))
    expect(onSelectionChange).toHaveBeenLastCalledWith(['i2', 'i4'], [items[1], items[3]])
  })

  it('supports controlled selection and clearing it', async () => {
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ selectedRowIds: ['i5'], onSelectionChange })
    expect(rowCheckbox('Item 5')).toBeChecked()

    await user.click(screen.getByRole('button', { name: 'Clear selection' }))
    expect(onSelectionChange).toHaveBeenLastCalledWith([], [])
    expect(rowCheckbox('Item 5')).toBeChecked() // still controlled by the (unchanged) prop
  })

  it('does not trigger row clicks from checkboxes', async () => {
    const onRowClick = vi.fn()
    const { user } = renderTable({ onRowClick })
    await user.click(rowCheckbox('Item 1'))
    expect(onRowClick).not.toHaveBeenCalled()
  })
})

describe('server-mode selection', () => {
  it('keeps ids across pages and passes unloaded rows by id to bulk actions', async () => {
    const onClick = vi.fn()
    const bulkActions: DataTableBulkAction<Item>[] = [{ id: 'export', label: 'Export', onClick }]
    const props = {
      mode: 'server' as const,
      columns,
      getRowId,
      getRowLabel,
      enableRowSelection: true,
      bulkActions,
      enablePagination: true,
      rowCount: 6,
      pagination: { pageIndex: 0, pageSize: 3 },
    }
    const user = userEvent.setup()
    const { rerender } = render(<DataTable {...props} data={items.slice(0, 3)} />)
    await user.click(rowCheckbox('Item 1'))

    // The parent loads page 2.
    rerender(<DataTable {...props} data={items.slice(3)} pagination={{ pageIndex: 1, pageSize: 3 }} />)
    await user.click(rowCheckbox('Item 5'))
    expect(bulkBar()).toHaveTextContent('2 selected (1 not on this page)')

    await user.click(within(bulkBar()!).getByRole('button', { name: 'Export' }))
    const [selection] = onClick.mock.lastCall!
    expect(selection.ids).toEqual(['i1', 'i5'])
    // Item 1 isn't loaded any more, but the table remembers the record it saw.
    expect(selection.rows).toEqual([items[0], items[4]])
  })
})

describe('row actions', () => {
  const view = vi.fn()
  const edit = vi.fn()
  const post = vi.fn()
  const remove = vi.fn()

  const rowActions: DataTableRowAction<Item>[] = [
    { id: 'view', label: 'View', onClick: view },
    { id: 'edit', label: 'Edit', visible: (row) => row.status === 'draft', onClick: edit },
    {
      id: 'post',
      label: 'Post',
      disabled: (row) => row.status === 'posted',
      tooltip: (row) => (row.status === 'posted' ? 'Already posted' : undefined),
      onClick: post,
    },
    { id: 'delete', label: 'Delete', variant: 'danger', requiresConfirmation: true, onClick: remove },
  ]

  beforeEach(() => vi.clearAllMocks())

  const trigger = (name: string) => screen.getByRole('button', { name: `Actions for ${name}` })
  const menuItems = () => within(screen.getByRole('menu')).getAllByRole('menuitem').map((item) => item.textContent)

  it('shows only visible actions, in order, and runs the chosen one', async () => {
    const onRowClick = vi.fn()
    const { user } = renderTable({ rowActions, onRowClick })

    await user.click(trigger('Item 1')) // draft
    expect(menuItems()).toEqual(['View', 'Edit', 'Post', 'Delete'])
    await user.click(screen.getByRole('menuitem', { name: 'View' }))
    expect(view).toHaveBeenCalledWith(items[0])
    expect(screen.queryByRole('menu')).toBeNull()
    expect(trigger('Item 1')).toHaveFocus()
    expect(onRowClick).not.toHaveBeenCalled() // menu clicks don't reach the row

    await user.click(trigger('Item 2')) // posted: no Edit
    expect(menuItems()).toEqual(['View', 'Post', 'Delete'])
  })

  it('does not run disabled actions', async () => {
    const { user } = renderTable({ rowActions })
    await user.click(trigger('Item 2'))
    const postItem = screen.getByRole('menuitem', { name: 'Post' })
    expect(postItem).toHaveAttribute('aria-disabled', 'true')
    expect(postItem).toHaveAttribute('title', 'Already posted')
    await user.click(postItem)
    expect(post).not.toHaveBeenCalled()

    await user.click(trigger('Item 1')) // draft: enabled, no hint
    expect(screen.getByRole('menuitem', { name: 'Post' })).not.toHaveAttribute('title')
  })

  it('works with the keyboard', async () => {
    const { user } = renderTable({ rowActions })
    trigger('Item 1').focus()
    await user.keyboard('{ArrowDown}')
    expect(screen.getByRole('menuitem', { name: 'View' })).toHaveFocus()
    await user.keyboard('{ArrowDown}{ArrowDown}')
    expect(screen.getByRole('menuitem', { name: 'Post' })).toHaveFocus()
    await user.keyboard('{End}')
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toHaveFocus()
    await user.keyboard('{ArrowDown}') // wraps
    expect(screen.getByRole('menuitem', { name: 'View' })).toHaveFocus()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).toBeNull()
    expect(trigger('Item 1')).toHaveFocus()

    await user.keyboard('{ArrowUp}') // opens on the last item
    expect(screen.getByRole('menuitem', { name: 'Delete' })).toHaveFocus()
    await user.keyboard('{Home}{Enter}')
    expect(view).toHaveBeenCalledWith(items[0])
  })

  it('closes when clicking outside', async () => {
    const { user } = renderTable({ rowActions })
    await user.click(trigger('Item 1'))
    await user.click(document.body)
    expect(screen.queryByRole('menu')).toBeNull()
  })

  it('asks for confirmation before a destructive action', async () => {
    const { user } = renderTable({ rowActions })
    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))

    const dialog = screen.getByRole('alertdialog', { name: 'Delete?' })
    expect(within(dialog).getByText('This cannot be undone.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toHaveFocus()
    expect(remove).not.toHaveBeenCalled()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(remove).not.toHaveBeenCalled()
    expect(trigger('Item 1')).toHaveFocus()

    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(remove).toHaveBeenCalledWith(items[0])
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('keeps the dialog open with the error when an async action fails, and blocks double submits', async () => {
    let attempts = 0
    let finish: (() => void) | undefined
    const actions: DataTableRowAction<Item>[] = [
      {
        id: 'delete',
        label: 'Delete',
        variant: 'danger',
        requiresConfirmation: { title: 'Delete item?', message: (row) => `Remove ${row.name}?`, confirmLabel: 'Yes, delete' },
        onClick: () =>
          new Promise<void>((resolve, reject) => {
            attempts += 1
            if (attempts === 1) reject(new Error('Server said no'))
            else finish = resolve
          }),
      },
    ]
    const { user } = renderTable({ rowActions: actions })
    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    expect(screen.getByRole('alertdialog', { name: 'Delete item?' })).toHaveTextContent('Remove Item 1?')

    await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Server said no')
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    // Focus stayed inside the dialog, so Tab and Escape still work.
    expect(screen.getByRole('alertdialog').contains(document.activeElement)).toBe(true)

    await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
    const confirm = screen.getByRole('button', { name: /Yes, delete/ })
    expect(confirm).toHaveAttribute('aria-disabled', 'true') // pending: can't submit twice
    expect(confirm).toHaveFocus()
    await user.click(confirm)
    expect(attempts).toBe(2)
    await user.keyboard('{Escape}') // can't dismiss while working
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    finish!()
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(attempts).toBe(2)
  })

  it('closes with Escape after a failed attempt', async () => {
    const actions: DataTableRowAction<Item>[] = [
      { id: 'delete', label: 'Delete', requiresConfirmation: true, onClick: () => Promise.reject(new Error('Nope')) },
    ]
    const { user } = renderTable({ rowActions: actions })
    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Nope')
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).toBeNull()
    expect(trigger('Item 1')).toHaveFocus()
  })

  it('moves focus to the table when the confirmed action removed its row', async () => {
    function Parent() {
      const [rows, setRows] = useState(items)
      return (
        <DataTable
          columns={columns}
          data={rows}
          getRowId={getRowId}
          getRowLabel={getRowLabel}
          rowActions={[
            {
              id: 'delete',
              label: 'Delete',
              requiresConfirmation: true,
              onClick: (row) => setRows((current) => current.filter((item) => item.id !== row.id)),
            },
          ]}
        />
      )
    }
    const user = userEvent.setup()
    render(<Parent />)
    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(screen.queryByText('Item 1')).toBeNull()
    expect(screen.getByRole('region', { name: 'Table' })).toHaveFocus()
  })

  it('keeps Tab inside the dialog', async () => {
    const { user } = renderTable({ rowActions })
    await user.click(trigger('Item 1'))
    await user.click(screen.getByRole('menuitem', { name: 'Delete' }))
    await user.tab()
    expect(screen.getByRole('button', { name: 'Delete' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
  })

  it('hides the menu button when no action is visible for a row', () => {
    renderTable({ rowActions: [{ id: 'edit', label: 'Edit', visible: () => false, onClick: edit }] })
    expect(screen.queryByRole('button', { name: /^Actions for/ })).toBeNull()
  })
})

describe('bulk actions', () => {
  it('passes the selection, honours disabled rules and can clear the selection', async () => {
    const archive = vi.fn((_selection, helpers: { clearSelection: () => void }) => helpers.clearSelection())
    const bulkActions: DataTableBulkAction<Item>[] = [
      { id: 'archive', label: 'Archive', onClick: archive },
      { id: 'post', label: 'Post', disabled: ({ rows }) => rows.some((row) => row.status === 'posted'), onClick: vi.fn() },
    ]
    const onSelectionChange = vi.fn()
    const { user } = renderTable({ bulkActions, onSelectionChange })

    expect(bulkBar()).toBeNull() // hidden with nothing selected
    await user.click(rowCheckbox('Item 1'))
    expect(within(bulkBar()!).getByRole('button', { name: 'Post' })).toBeEnabled()
    await user.click(rowCheckbox('Item 2')) // posted
    expect(within(bulkBar()!).getByRole('button', { name: 'Post' })).toBeDisabled()

    await user.click(within(bulkBar()!).getByRole('button', { name: 'Archive' }))
    expect(archive.mock.lastCall![0]).toEqual({ ids: ['i1', 'i2'], rows: [items[0], items[1]] })
    expect(onSelectionChange).toHaveBeenLastCalledWith([], [])
    expect(bulkBar()).toBeNull()
  })

  it('confirms destructive bulk actions with the selected count', async () => {
    const remove = vi.fn()
    const { user } = renderTable({
      bulkActions: [{ id: 'delete', label: 'Delete selected', variant: 'danger', requiresConfirmation: true, onClick: remove }],
    })
    await user.click(rowCheckbox('Item 1'))
    await user.click(rowCheckbox('Item 4'))
    await user.click(within(bulkBar()!).getByRole('button', { name: 'Delete selected' }))
    expect(screen.getByRole('alertdialog')).toHaveTextContent('This applies to 2 selected rows.')
    expect(remove).not.toHaveBeenCalled()
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete selected' }))
    expect(remove).toHaveBeenCalledTimes(1)
  })
})

describe('compatibility', () => {
  it('keeps sorting working and does not make the built-in columns sortable', async () => {
    const { user } = renderTable({ enableSorting: true, rowActions: [{ id: 'view', label: 'View', onClick: vi.fn() }] })
    const headers = screen.getAllByRole('columnheader')
    expect(within(headers[0]!).queryByRole('button')).toBeNull() // checkbox column
    expect(within(headers.at(-1)!).queryByRole('button')).toBeNull() // actions column
    await user.click(within(screen.getByRole('columnheader', { name: /Name/ })).getByRole('button'))
    await user.click(within(screen.getByRole('columnheader', { name: /Name/ })).getByRole('button'))
    expect(screen.getAllByRole('checkbox', { name: /^Select Item/ })[0]).toHaveAccessibleName('Select Item 6')
  })
})
