import { useMemo } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import { useAuthorisers, useCreateAuthoriser, useDeleteAuthoriser, useUpdateAuthoriser } from '@/features/authorisation/hooks'
import { useAllUsers } from '@/features/users/hooks'
import { friendlyError, isForbidden, withEditErrors } from '@/lib/api-errors'
import type { Authoriser } from '@/services/api/authorisation'
import type { User } from '@/services/api/users'

const helper = createDataTableColumnHelper<Authoriser>()

function buildColumns(users: User[], authorisers: Authoriser[]) {
  const taken = new Set(authorisers.map((authoriser) => authoriser.employee_id))
  const employeeOptions = users
    .filter((user) => user.is_active && !taken.has(user.employee_id))
    .sort((a, b) => a.name.localeCompare(b.name))
    .map((user) => ({ label: `${user.name} (${user.employee_id})`, value: user.employee_id }))

  return helper.columns([
    helper.accessor('name', {
      header: 'Employee',
      cell: ({ row }) => (
        <span className="flex flex-col">
          <span className="font-medium">{row.original.name}</span>
          <span className="font-mono text-xs text-slate-500">{row.original.employee_id}</span>
        </span>
      ),
      meta: {
        // Chosen once, when adding.
        editor: {
          type: 'select',
          field: 'employee_id',
          label: 'Employee',
          required: true,
          editable: false,
          options: employeeOptions,
          placeholder: employeeOptions.length ? 'Select employee…' : 'No other active users',
        },
      },
    }),
    helper.accessor('department', {
      header: 'Department',
      meta: { editor: { type: 'text', required: true, maxLength: 100, placeholder: 'e.g. Finance' } },
    }),
    helper.accessor('is_active', {
      header: 'Can approve',
      meta: {
        badge: {
          enabled: true,
          variant: ({ value }) => (value ? 'success' : 'default'),
          label: ({ value }) => (value ? 'Active' : 'Inactive'),
        },
        editor: { type: 'checkbox', label: 'Active', creatable: false },
      },
    }),
    helper.accessor('created_at', { header: 'Added', meta: { format: { type: 'date', dateStyle: 'medium' } } }),
  ])
}

const getRowId = (row: Authoriser) => String(row.id)
const getRowLabel = (row: Authoriser) => row.name

export function AuthorisersTab() {
  const authorisers = useAuthorisers()
  const users = useAllUsers()
  const create = useCreateAuthoriser()
  const update = useUpdateAuthoriser()
  const remove = useDeleteAuthoriser()

  const data = useMemo(() => authorisers.data ?? [], [authorisers.data])
  const columns = useMemo(() => buildColumns(users.data ?? [], data), [users.data, data])

  const editing: DataTableEditingConfig<Authoriser> = {
    addLabel: 'Add authoriser',
    onCreate: (values) =>
      withEditErrors(() =>
        create.mutateAsync({ employee_id: String(values.employee_id), department: String(values.department) }),
      ),
    onUpdate: (row, changes) =>
      withEditErrors(() =>
        update.mutateAsync({
          id: row.id,
          changes: changes as { department?: string; is_active?: boolean },
        }),
      ),
    createSuccessMessage: () => 'Authoriser added. Add them to a group or a template step.',
    updateSuccessMessage: (row) => `Saved changes to ${row.name}.`,
  }

  const rowActions: DataTableRowAction<Authoriser>[] = [
    {
      id: 'delete',
      label: 'Delete',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Delete authoriser?',
        message: (row) =>
          `${row.name} will be removed from every group. If a template still uses them, deactivate them instead.`,
        confirmLabel: 'Delete',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync(row.id)
        } catch (error) {
          throw new Error(friendlyError(error, 'delete authorisers'), { cause: error })
        }
      },
    },
  ]

  const failed = authorisers.isError ? authorisers.error : null
  return (
    <DataTable
      caption="Authorisers"
      columns={columns}
      data={data}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      loading={authorisers.isFetching || users.isFetching}
      error={failed ? friendlyError(failed, 'view authorisers') : undefined}
      onRetry={failed && !isForbidden(failed) ? () => void authorisers.refetch() : undefined}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search by name, ID or department"
      enablePagination
      emptyMessage="No authorisers yet. Use “Add authoriser” to pick an employee who can approve."
      editing={editing}
      rowActions={rowActions}
    />
  )
}
