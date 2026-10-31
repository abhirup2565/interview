import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'

import {
  createDataTableColumnHelper,
  createTemporaryId,
  DataTable,
  DataTableTextField,
  deepCopy,
  insertRow,
  type DataTableDuplicateConfig,
  type DataTableProps,
} from '@/components/data-table'

type Invoice = {
  id: string
  number: string
  customer: string
  status: 'draft' | 'posted'
  postedAt: string | null
  lines: { id: string; amount: number }[]
}

const invoices: Invoice[] = [
  { id: 'inv-1', number: 'INV-1', customer: 'Acme', status: 'posted', postedAt: '2026-01-02', lines: [{ id: 'l1', amount: 10 }] },
  { id: 'inv-2', number: 'INV-2', customer: 'Globex', status: 'draft', postedAt: null, lines: [] },
  { id: 'inv-3', number: 'INV-3', customer: 'Initech', status: 'draft', postedAt: null, lines: [] },
]

type Draft = Omit<Invoice, 'id' | 'postedAt'>

const helper = createDataTableColumnHelper<Invoice>()
const columns = helper.columns([
  helper.accessor('number', { header: 'Number' }),
  helper.accessor('customer', { header: 'Customer' }),
])
const getRowId = (row: Invoice) => row.id
const getRowLabel = (row: Invoice) => row.number

const baseConfig = {
  excludeFields: ['id', 'postedAt', 'lines.id'] as const,
  transform: (copy: Partial<Invoice>, original: Invoice): Draft => ({
    number: `${original.number}-COPY`,
    customer: copy.customer ?? '',
    status: 'draft',
    lines: copy.lines ?? [],
  }),
}

function renderTable(duplicate: DataTableDuplicateConfig<Invoice, Draft>, props: Partial<DataTableProps<Invoice, Draft>> = {}) {
  const user = userEvent.setup()
  render(
    <DataTable
      columns={columns}
      data={invoices}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      duplicate={duplicate}
      {...props}
    />,
  )
  return { user }
}

const trigger = (label: string) => screen.getByRole('button', { name: `Actions for ${label}` })
async function chooseDuplicate(user: ReturnType<typeof userEvent.setup>, label: string) {
  await user.click(trigger(label))
  await user.click(screen.getByRole('menuitem', { name: 'Duplicate' }))
}

describe('duplicate action', () => {
  it('is added to the row menu before danger actions, and respects visible/disabled', async () => {
    const { user } = renderTable(
      {
        ...baseConfig,
        visible: (row) => row.id !== 'inv-3',
        disabled: (row) => row.status === 'posted',
        onDuplicate: vi.fn(),
      },
      {
        rowActions: [
          { id: 'view', label: 'View', onClick: vi.fn() },
          { id: 'delete', label: 'Delete', variant: 'danger', onClick: vi.fn() },
        ],
      },
    )
    await user.click(trigger('INV-1'))
    const items = within(screen.getByRole('menu')).getAllByRole('menuitem')
    expect(items.map((item) => item.textContent)).toEqual(['View', 'Duplicate', 'Delete'])
    expect(screen.getByRole('menuitem', { name: 'Duplicate' })).toHaveAttribute('aria-disabled', 'true')

    await user.keyboard('{Escape}')
    await user.click(trigger('INV-3'))
    expect(within(screen.getByRole('menu')).queryByRole('menuitem', { name: 'Duplicate' })).toBeNull()
  })

  it('is absent when disabled in config', () => {
    renderTable({ ...baseConfig, enabled: false, onDuplicate: vi.fn() })
    expect(screen.queryByRole('button', { name: /^Actions for/ })).toBeNull()
  })
})

describe('direct duplication (not editable)', () => {
  it('passes the excluded + transformed payload and leaves the original unchanged', async () => {
    const before = deepCopy(invoices)
    const onDuplicate = vi.fn()
    const { user } = renderTable({ ...baseConfig, onDuplicate })
    await chooseDuplicate(user, 'INV-1')

    await waitFor(() => expect(onDuplicate).toHaveBeenCalledTimes(1))
    const [draft, original] = onDuplicate.mock.lastCall!
    expect(draft).toEqual({ number: 'INV-1-COPY', customer: 'Acme', status: 'draft', lines: [{ amount: 10 }] })
    expect(draft).not.toHaveProperty('id')
    expect(original).toBe(invoices[0])
    expect(invoices).toEqual(before) // nothing mutated
    expect(draft.lines).not.toBe(invoices[0]!.lines)

    expect(await screen.findByText('Created a copy of INV-1.')).toBeInTheDocument()
  })

  it('shows progress, blocks repeats while saving, and reports failures', async () => {
    let fail: (error: Error) => void = () => {}
    const onDuplicate = vi.fn(
      () =>
        new Promise<void>((_, reject) => {
          fail = reject
        }),
    )
    const { user } = renderTable({ ...baseConfig, onDuplicate })
    await chooseDuplicate(user, 'INV-2')
    expect(screen.getByText('Creating a copy of INV-2…').closest('[role=status]')).toBeInTheDocument()

    await user.click(trigger('INV-2'))
    expect(screen.getByRole('menuitem', { name: 'Duplicate' })).toHaveAttribute('aria-disabled', 'true')
    await user.click(screen.getByRole('menuitem', { name: 'Duplicate' }))
    expect(onDuplicate).toHaveBeenCalledTimes(1)

    fail(new Error('Number already taken'))
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not duplicate INV-2: Number already taken')
    await user.click(screen.getByRole('button', { name: 'Dismiss message' }))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('asks for confirmation first when configured', async () => {
    const onDuplicate = vi.fn()
    const { user } = renderTable({ ...baseConfig, requiresConfirmation: true, onDuplicate })
    await chooseDuplicate(user, 'INV-2')

    const dialog = screen.getByRole('alertdialog', { name: 'Duplicate?' })
    expect(dialog).toHaveTextContent('A copy of INV-2 will be created.')
    expect(onDuplicate).not.toHaveBeenCalled()
    await user.click(within(dialog).getByRole('button', { name: 'Duplicate' }))
    expect(onDuplicate).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Created a copy of INV-2.')).toBeInTheDocument()
  })
})

describe('editable duplication', () => {
  function editableConfig(onDuplicate: DataTableDuplicateConfig<Invoice, Draft>['onDuplicate']): DataTableDuplicateConfig<Invoice, Draft> {
    return {
      ...baseConfig,
      editable: true,
      title: 'Duplicate invoice',
      renderEditor: ({ draft, setField, errors, saving }) => (
        <>
          <DataTableTextField
            label="Number"
            required
            value={draft.number}
            onChange={(value) => setField('number', value)}
            error={errors.number}
            disabled={saving}
          />
          <DataTableTextField
            label="Customer"
            value={draft.customer}
            onChange={(value) => setField('customer', value)}
            disabled={saving}
          />
        </>
      ),
      validate: (draft) => {
        if (!draft.number.trim()) return { number: 'Enter a number' }
        if (invoices.some((invoice) => invoice.number === draft.number)) return { number: 'Number already used' }
        return {}
      },
      onDuplicate,
    }
  }

  it('opens the copy for review, validates, and saves the edited draft', async () => {
    const onDuplicate = vi.fn()
    const { user } = renderTable(editableConfig(onDuplicate))
    await chooseDuplicate(user, 'INV-1')

    const dialog = screen.getByRole('dialog', { name: 'Duplicate invoice' })
    expect(within(dialog).getByLabelText(/Number/)).toHaveValue('INV-1-COPY')
    expect(within(dialog).getByLabelText(/Number/)).toHaveFocus()

    await user.clear(within(dialog).getByLabelText(/Number/))
    await user.type(within(dialog).getByLabelText(/Number/), 'INV-2')
    await user.click(within(dialog).getByRole('button', { name: 'Create copy' }))
    expect(within(dialog).getByText('Number already used')).toBeInTheDocument()
    expect(within(dialog).getByLabelText(/Number/)).toHaveAttribute('aria-invalid', 'true')
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Fix the highlighted field to continue.')
    expect(onDuplicate).not.toHaveBeenCalled()

    await user.type(within(dialog).getByLabelText(/Number/), '-B')
    expect(within(dialog).queryByText('Number already used')).toBeNull() // cleared on edit
    await user.click(within(dialog).getByRole('button', { name: 'Create copy' }))

    expect(onDuplicate).toHaveBeenCalledWith(
      { number: 'INV-2-B', customer: 'Acme', status: 'draft', lines: [{ amount: 10 }] },
      invoices[0],
    )
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(screen.getByText('Created a copy of INV-1.')).toBeInTheDocument()
    expect(trigger('INV-1')).toHaveFocus()
  })

  it('keeps the dialog open on a save error and prevents double submits', async () => {
    let attempts = 0
    let finish: () => void = () => {}
    const onDuplicate = vi.fn(
      () =>
        new Promise<void>((resolve, reject) => {
          attempts += 1
          if (attempts === 1) reject(new Error('Server validation failed'))
          else finish = resolve
        }),
    )
    const { user } = renderTable(editableConfig(onDuplicate))
    await chooseDuplicate(user, 'INV-2')

    await user.click(screen.getByRole('button', { name: 'Create copy' }))
    expect(await screen.findByText('Server validation failed')).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Create copy' }))
    expect(screen.getByRole('button', { name: /Create copy/ })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByLabelText(/Number/)).toHaveAttribute('readonly')
    await user.click(screen.getByRole('button', { name: /Create copy/ }))
    await user.keyboard('{Escape}') // can't dismiss while saving
    expect(attempts).toBe(2)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    finish()
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('changes nothing when cancelled', async () => {
    const onDuplicate = vi.fn()
    const before = deepCopy(invoices)
    const { user } = renderTable(editableConfig(onDuplicate))
    await chooseDuplicate(user, 'INV-1')
    await user.type(screen.getByLabelText(/Customer/), ' edited')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(screen.queryByRole('dialog')).toBeNull()
    expect(onDuplicate).not.toHaveBeenCalled()
    expect(invoices).toEqual(before)
    expect(trigger('INV-1')).toHaveFocus()
  })
})

describe('client-side parent integration', () => {
  it('inserts a new row with a new id after the original, keeping selection and page', async () => {
    const many: Invoice[] = Array.from({ length: 12 }, (_, i) => ({
      id: `inv-${i + 1}`,
      number: `INV-${i + 1}`,
      customer: `Customer ${i + 1}`,
      status: 'draft',
      postedAt: null,
      lines: [],
    }))

    function Parent() {
      const [rows, setRows] = useState(many)
      return (
        <>
          <output data-testid="ids">{rows.map((row) => row.id).join(',')}</output>
          <DataTable
            columns={columns}
            data={rows}
            getRowId={getRowId}
            getRowLabel={getRowLabel}
            enableRowSelection
            enablePagination
            pageSize={5}
            duplicate={{
              ...baseConfig,
              onDuplicate: (draft, original) =>
                setRows((current) =>
                  insertRow(current, { ...draft, id: createTemporaryId('inv'), postedAt: null }, { at: 'after', afterId: original.id, getId: getRowId }),
                ),
            }}
          />
        </>
      )
    }
    const user = userEvent.setup()
    render(<Parent />)
    await user.click(screen.getByRole('button', { name: 'Next page' }))
    await user.click(screen.getByRole('checkbox', { name: 'Select INV-6' }))
    await chooseDuplicate(user, 'INV-7')

    await waitFor(() => expect(screen.getByText('INV-7-COPY')).toBeInTheDocument())
    const ids = screen.getByTestId('ids').textContent!.split(',')
    const index = ids.indexOf('inv-7')
    expect(ids[index + 1]).toMatch(/^inv-/)
    expect(ids[index + 1]).not.toBe('inv-7')
    expect(new Set(ids).size).toBe(13) // all ids distinct
    expect(screen.getByText('Page 2 of 3')).toBeInTheDocument() // page kept
    expect(screen.getByRole('checkbox', { name: 'Select INV-6' })).toBeChecked() // selection kept
    expect(screen.getByText('INV-7')).toBeInTheDocument() // original still there
  })
})
