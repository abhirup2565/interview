import { useMemo } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import { useAssignRole, useRemoveMember, useRoleMembers, useRoles } from '@/features/role-access/hooks'
import { auditDateMeta } from '@/features/role-access/shared'
import { useAllUsers } from '@/features/users/hooks'
import { errorMessage, withEditErrors } from '@/lib/api-errors'
import type { Role, RoleMember } from '@/services/api/roleAccess'
import type { User } from '@/services/api/users'

const helper = createDataTableColumnHelper<RoleMember>()

function buildColumns(users: User[], roles: Role[]) {
  // Inactive users can't sign in, so they are listed last and marked.
  const userOptions = [...users]
    .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.name.localeCompare(b.name))
    .map((user) => ({
      label: `${user.name} (${user.employee_id})${user.is_active ? '' : ' – inactive'}`,
      value: user.employee_id,
    }))
  const roleOptions = roles.map((role) => ({ label: role.role, value: role.id }))

  return helper.columns([
    helper.accessor('user_name', {
      id: 'employee',
      header: 'Employee',
      cell: ({ row }) => (
        <span className="flex flex-col">
          <span className="font-medium">{row.original.user_name}</span>
          <span className="font-mono text-xs text-slate-500">{row.original.employee_id}</span>
        </span>
      ),
      meta: {
        exportValue: ({ row }) => `${row.user_name} (${row.employee_id})`,
        editor: { type: 'select', field: 'employee_id', label: 'Employee', required: true, options: userOptions, placeholder: 'Select employee…' },
      },
    }),
    helper.accessor('role_name', {
      header: 'Role',
      meta: {
        badge: { enabled: true, variant: 'info' },
        filter: { enabled: true, type: 'select', options: roles.map((role) => ({ label: role.role, value: role.role })), allLabel: 'All roles' },
        editor: { type: 'select', field: 'role_id', label: 'Role', required: true, options: roleOptions, placeholder: 'Select role…' },
      },
    }),
    helper.accessor('created_by', { header: 'Assigned by' }),
    helper.accessor('created_at', { header: 'Assigned', meta: auditDateMeta }),
  ])
}

const getRowId = (row: RoleMember) => String(row.id)
const getRowLabel = (row: RoleMember) => `${row.user_name} – ${row.role_name}`

export function RoleMembersTab() {
  const members = useRoleMembers()
  const roles = useRoles()
  const users = useAllUsers()
  const assignRole = useAssignRole()
  const removeMember = useRemoveMember()

  const data = useMemo(() => members.data ?? [], [members.data])
  const columns = useMemo(() => buildColumns(users.data ?? [], roles.data ?? []), [users.data, roles.data])

  const queries = [members, roles, users]
  const failed = queries.find((query) => query.isError)

  const editing: DataTableEditingConfig<RoleMember> = {
    addLabel: 'Assign role',
    onCreate: (values) =>
      withEditErrors(() =>
        assignRole.mutateAsync({ employeeId: String(values.employee_id), roleId: Number(values.role_id) }),
      ),
    validate: (values) =>
      data.some((member) => member.employee_id === values.employee_id && member.role_id === values.role_id)
        ? { role_id: 'This employee already has this role' }
        : {},
    createSuccessMessage: () => 'Role assigned.',
  }

  const rowActions: DataTableRowAction<RoleMember>[] = [
    {
      id: 'remove',
      label: 'Remove from role',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Remove from role?',
        message: (row) => `${row.user_name} will lose the ${row.role_name} role and its permissions.`,
        confirmLabel: 'Remove',
      },
      onClick: async (row) => {
        await removeMember.mutateAsync({ employeeId: row.employee_id, roleId: row.role_id })
      },
    },
  ]

  return (
    <DataTable
      caption="Role members"
      columns={columns}
      data={data}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      loading={queries.some((query) => query.isFetching)}
      error={failed ? `Could not load role members: ${errorMessage(failed.error)}` : undefined}
      onRetry={() => queries.forEach((query) => void query.refetch())}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search by employee or role"
      enablePagination
      emptyMessage="Nobody has a role yet. Use “Assign role” to add one."
      editing={editing}
      rowActions={rowActions}
    />
  )
}
