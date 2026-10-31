import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import {
  createDataTableColumnHelper,
  DataTable,
  DataTableEditError,
  type DataTableEditingConfig,
  type DataTableProps,
} from '@/components/data-table'

type Person = { id: string; code: string; name: string; age: number | null; role: number; active: boolean }

const people: Person[] = [
  { id: 'p1', code: 'E1', name: 'Ada', age: 36, role: 1, active: true },
  { id: 'p2', code: 'E2', name: 'Grace', age: null, role: 2, active: false },
]
const ROLES = [
  { label: 'Admin', value: 1 },
  { label: 'Viewer', value: 2 },
]

const helper = createDataTableColumnHelper<Person>()
const columns = helper.columns([
  // Only set when creating.
  helper.accessor('code', { header: 'Code', meta: { editor: { type: 'text', required: true, editable: false } } }),
  helper.accessor('name', { header: 'Name', meta: { editor: { type: 'text', required: true, maxLength: 20 } } }),
  helper.accessor('age', { header: 'Age', meta: { editor: { type: 'number', min: 18 } } }),
  helper.accessor((row) => ROLES.find((role) => role.value === row.role)?.label, {
    id: 'role',
    header: 'Role',
    meta: { editor: { type: 'select', required: true, options: ROLES, getValue: (row) => row.role } },
  }),
  helper.accessor('active', {
    header: 'Active',
    cell: (context) => (context.getValue() ? 'Yes' : 'No'),
    meta: { editor: { type: 'checkbox', defaultValue: true } },
  }),
])
const getRowId = (row: Person) => row.id
const getRowLabel = (row: Person) => row.name

function renderTable(editing: DataTableEditingConfig<Person>, props: Partial<DataTableProps<Person>> = {}) {
  const user = userEvent.setup()
  render(
    <DataTable columns={columns} data={people} getRowId={getRowId} getRowLabel={getRowLabel} editing={editing} {...props} />,
  )
  return { user }
}

const newRow = () => document.querySelector<HTMLElement>('[data-new-row="true"]')!
const ROLE_BY_FIELD: Record<string, string> = { Role: 'combobox', Active: 'checkbox', Age: 'spinbutton' }
const field = (name: string) => screen.getByRole(ROLE_BY_FIELD[name] ?? 'textbox', { name })

describe('adding a row', () => {
  it('opens a blank row with defaults and focuses the first input', async () => {
    const { user } = renderTable({ onCreate: vi.fn() })
    await user.click(screen.getByRole('button', { name: 'Add row' }))

    expect(newRow()).toBeInTheDocument()
    expect(within(newRow()).getByRole('textbox', { name: 'Code' })).toHaveFocus()
    expect(within(newRow()).getByRole('textbox', { name: 'Name' })).toHaveValue('')
    expect(within(newRow()).getByRole('combobox', { name: 'Role' })).toHaveValue('')
    expect(within(newRow()).getByRole('checkbox', { name: 'Active' })).toBeChecked()
    expect(within(newRow()).getAllByRole('option').map((option) => option.textContent)).toEqual(['Select…', 'Admin', 'Viewer'])
    // One row at a time.
    expect(screen.getByRole('button', { name: 'Add row' })).toBeDisabled()
  })

  it('shows required and type errors and does not save', async () => {
    const onCreate = vi.fn()
    const { user } = renderTable({ onCreate })
    await user.click(screen.getByRole('button', { name: 'Add row' }))
    await user.type(within(newRow()).getByRole('spinbutton', { name: 'Age' }), '12')
    await user.click(screen.getByRole('button', { name: 'Save new row' }))

    expect(onCreate).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('Fix the highlighted fields.')
    const code = within(newRow()).getByRole('textbox', { name: 'Code' })
    expect(code).toHaveAttribute('aria-invalid', 'true')
    expect(code).toHaveAccessibleDescription('Code is required')
    expect(within(newRow()).getByRole('spinbutton', { name: 'Age' })).toHaveAccessibleDescription('Age must be at least 18')
    expect(within(newRow()).getByRole('combobox', { name: 'Role' })).toHaveAccessibleDescription('Role is required')
    await waitFor(() => expect(code).toHaveFocus())

    // Typing into a field clears its error.
    await user.type(code, 'E9')
    expect(code).not.toHaveAttribute('aria-invalid')
  })

  it('saves parsed values with Enter, announces it and returns focus to the Add button', async () => {
    const onCreate = vi.fn()
    const { user } = renderTable({ onCreate })
    const add = screen.getByRole('button', { name: 'Add row' })
    await user.click(add)
    await user.type(field('Code'), ' E3 ')
    await user.type(field('Name'), 'Linus')
    await user.type(field('Age'), '40')
    await user.selectOptions(field('Role'), 'Viewer')
    await user.click(field('Active'))
    await user.type(field('Name'), '{Enter}')

    expect(onCreate).toHaveBeenCalledWith({ code: 'E3', name: 'Linus', age: 40, role: 2, active: false })
    await waitFor(() => expect(document.querySelector('[data-new-row="true"]')).toBeNull())
    expect(screen.getByText('Row added.')).toBeInTheDocument()
    await waitFor(() => expect(add).toHaveFocus())
  })

  it('keeps the row open with the server error and marks fields from DataTableEditError', async () => {
    const onCreate = vi
      .fn()
      .mockRejectedValueOnce(new Error('Server is down'))
      .mockRejectedValueOnce(new DataTableEditError('Code already exists', { code: 'Already used' }))
    const { user } = renderTable({ onCreate })
    await user.click(screen.getByRole('button', { name: 'Add row' }))
    await user.type(field('Code'), 'E1')
    await user.type(field('Name'), 'Dup')
    await user.selectOptions(field('Role'), 'Admin')

    await user.click(screen.getByRole('button', { name: 'Save new row' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Server is down')
    expect(field('Name')).toHaveValue('Dup')

    await user.click(screen.getByRole('button', { name: 'Save new row' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Code already exists')
    expect(field('Code')).toHaveAccessibleDescription('Already used')
    await waitFor(() => expect(field('Code')).toHaveFocus())
  })

  it('disables the controls while saving', async () => {
    let finish!: () => void
    const onCreate = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)))
    const { user } = renderTable({ onCreate })
    await user.click(screen.getByRole('button', { name: 'Add row' }))
    await user.type(field('Code'), 'E5')
    await user.type(field('Name'), 'Slow')
    await user.selectOptions(field('Role'), 'Admin')
    await user.click(screen.getByRole('button', { name: 'Save new row' }))

    expect(screen.getByRole('button', { name: 'Save new row' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Cancel editing new row' })).toBeDisabled()
    expect(field('Name')).toHaveAttribute('readonly')
    finish()
    await waitFor(() => expect(document.querySelector('[data-new-row="true"]')).toBeNull())
  })

  it('cancels with Escape without saving', async () => {
    const onCreate = vi.fn()
    const { user } = renderTable({ onCreate })
    const add = screen.getByRole('button', { name: 'Add row' })
    await user.click(add)
    await user.type(field('Code'), 'E7{Escape}')

    expect(document.querySelector('[data-new-row="true"]')).toBeNull()
    expect(onCreate).not.toHaveBeenCalled()
    await waitFor(() => expect(add).toHaveFocus())
  })

  it('hides the empty message while adding to an empty table, and can add at the bottom', async () => {
    const { user } = renderTable({ onCreate: vi.fn(), addLabel: 'New person', newRowPosition: 'bottom' }, { data: [] })
    expect(screen.getByText('No records found')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'New person' }))
    expect(screen.queryByText('No records found')).not.toBeInTheDocument()
    expect(newRow()).toBeInTheDocument()
  })
})

describe('editing a row', () => {
  async function openEdit(user: ReturnType<typeof userEvent.setup>, name: string) {
    await user.click(screen.getByRole('button', { name: `Actions for ${name}` }))
    await user.click(screen.getByRole('menuitem', { name: 'Edit' }))
  }

  it('prefills editable cells and leaves non-editable ones as text', async () => {
    const { user } = renderTable({ onUpdate: vi.fn() })
    await openEdit(user, 'Ada')

    const row = document.querySelector<HTMLElement>('[data-row-id="p1"]')!
    expect(row).toHaveClass('data-table__row--editing')
    expect(within(row).getByText('E1')).toBeInTheDocument()
    expect(within(row).queryByRole('textbox', { name: 'Code' })).toBeNull()
    expect(within(row).getByRole('textbox', { name: 'Name' })).toHaveValue('Ada')
    expect(within(row).getByRole('textbox', { name: 'Name' })).toHaveFocus()
    expect(within(row).getByRole('spinbutton', { name: 'Age' })).toHaveValue(36)
    expect(within(row).getByRole('combobox', { name: 'Role' })).toHaveValue('1')
    expect(within(row).getByRole('checkbox', { name: 'Active' })).toBeChecked()
    // No "Add row" button without onCreate.
    expect(screen.queryByRole('button', { name: 'Add row' })).toBeNull()
  })

  it('sends only the changed fields', async () => {
    const onUpdate = vi.fn()
    const { user } = renderTable({ onUpdate })
    await openEdit(user, 'Grace')
    await user.clear(field('Name'))
    await user.type(field('Name'), 'Grace Hopper')
    await user.selectOptions(field('Role'), 'Admin')
    await user.click(screen.getByRole('button', { name: 'Save Grace' }))

    expect(onUpdate).toHaveBeenCalledWith(
      people[1],
      { name: 'Grace Hopper', role: 1 },
      { name: 'Grace Hopper', age: null, role: 1, active: false },
    )
    expect(await screen.findByText('Changes saved.')).toBeInTheDocument()
  })

  it('closes without saving when nothing changed', async () => {
    const onUpdate = vi.fn()
    const { user } = renderTable({ onUpdate })
    await openEdit(user, 'Ada')
    await user.click(screen.getByRole('button', { name: 'Save Ada' }))

    expect(onUpdate).not.toHaveBeenCalled()
    expect(document.querySelector('.data-table__row--editing')).toBeNull()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Actions for Ada' })).toHaveFocus())
  })

  it('blocks a second edit and respects canEdit', async () => {
    const { user } = renderTable({ onUpdate: vi.fn(), onCreate: vi.fn(), canEdit: (row) => row.active })
    await user.click(screen.getByRole('button', { name: 'Actions for Grace' }))
    expect(screen.getByRole('menuitem', { name: 'Edit' })).toHaveAttribute('aria-disabled', 'true')
    await user.keyboard('{Escape}')

    await openEdit(user, 'Ada')
    expect(screen.getByRole('button', { name: 'Add row' })).toBeDisabled()
  })

  it('runs the row-level validate', async () => {
    const onUpdate = vi.fn()
    const { user } = renderTable({
      onUpdate,
      validate: (values) => (values.active && values.age === null ? { age: 'Active people need an age' } : {}),
    })
    await openEdit(user, 'Ada')
    await user.clear(field('Age'))
    await user.click(screen.getByRole('button', { name: 'Save Ada' }))

    expect(onUpdate).not.toHaveBeenCalled()
    expect(field('Age')).toHaveAccessibleDescription('Active people need an age')
  })
})
