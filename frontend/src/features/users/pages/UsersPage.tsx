import { useMemo, useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableEditingConfig,
  type DataTablePagination,
} from '@/components/data-table'
import { PageHeader } from '@/components/common/PageHeader'
import { useCurrentUser } from '@/features/auth/hooks'
import { useCreateUser, useUpdateUser, useUsers } from '@/features/users/hooks'
import { errorMessage, withEditErrors } from '@/lib/api-errors'
import type { User, UserCreate, UserUpdate } from '@/services/api/users'

const helper = createDataTableColumnHelper<User>()

function buildColumns(currentEmployeeId: string | undefined) {
  return helper.columns([
    helper.accessor('employee_id', {
      header: 'Employee ID',
      cell: (context) => <span className="font-mono text-xs">{context.getValue()}</span>,
      // The employee ID identifies the user, so it is set once, when creating.
      meta: { editor: { type: 'text', required: true, maxLength: 50, editable: false, placeholder: 'e.g. EMP002' } },
    }),
    helper.accessor('name', {
      header: 'Name',
      meta: { editor: { type: 'text', required: true, maxLength: 150, placeholder: 'Full name' } },
    }),
    helper.display({
      id: 'password',
      header: 'Password',
      cell: () => (
        <span className="text-slate-400" aria-label="Hidden">
          ••••••••
        </span>
      ),
      // Only asked for when creating a user.
      meta: {
        editor: { type: 'password', field: 'password', required: true, minLength: 8, maxLength: 128, editable: false, placeholder: 'At least 8 characters' },
      },
    }),
    helper.accessor('is_active', {
      header: 'Status',
      meta: {
        badge: {
          enabled: true,
          variant: ({ value }) => (value ? 'success' : 'default'),
          label: ({ value }) => (value ? 'Active' : 'Inactive'),
        },
        exportValue: ({ value }) => (value ? 'Active' : 'Inactive'),
        // New users are always active. You can't deactivate yourself.
        editor: {
          type: 'checkbox',
          label: 'Active',
          creatable: false,
          editable: (row) => row.employee_id !== currentEmployeeId,
        },
      },
    }),
    helper.accessor('created_by', { header: 'Created by' }),
    helper.accessor('created_at', {
      header: 'Created',
      meta: { format: { type: 'date', dateStyle: 'medium' } },
    }),
  ])
}

const getRowId = (row: User) => row.employee_id
const getRowLabel = (row: User) => row.name
const PAGE_SIZES = [10, 25, 50, 100] // the API returns at most 100 per page

export function UsersPage() {
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 10 })
  const [search, setSearch] = useState('')
  const params = { skip: pagination.pageIndex * pagination.pageSize, limit: pagination.pageSize, search }
  const users = useUsers(params)
  const { data: me } = useCurrentUser()
  const createUser = useCreateUser()
  const updateUser = useUpdateUser()

  const columns = useMemo(() => buildColumns(me?.employee_id), [me?.employee_id])

  const editing: DataTableEditingConfig<User> = {
    addLabel: 'Add user',
    onCreate: (values) => withEditErrors(() => createUser.mutateAsync(values as unknown as UserCreate)),
    onUpdate: (row, changes) =>
      withEditErrors(() => updateUser.mutateAsync({ employeeId: row.employee_id, changes: changes as UserUpdate })),
    createSuccessMessage: (values) => `User ${String(values.name)} created.`,
    updateSuccessMessage: (row) => `Saved changes to ${row.name}.`,
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Users"
        description="Create users and update their details. Use Role assignment to give them roles."
      />
      <DataTable
        caption="Users"
        columns={columns}
        data={users.data?.items ?? []}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        mode="server"
        rowCount={users.data?.total}
        loading={users.isFetching}
        error={users.isError ? `Could not load users: ${errorMessage(users.error)}` : undefined}
        onRetry={() => void users.refetch()}
        enableGlobalSearch
        searchPlaceholder="Search by name or employee ID"
        globalFilter={search}
        onGlobalFilterChange={setSearch}
        enablePagination
        pageSizeOptions={PAGE_SIZES}
        pagination={pagination}
        onPaginationChange={setPagination}
        emptyMessage="No users yet. Use “Add user” to create one."
        editing={editing}
      />
    </div>
  )
}
