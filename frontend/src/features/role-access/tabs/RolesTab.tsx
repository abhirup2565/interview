import { useMemo } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import { useCreateRole, useDeleteRole, useRoles, useUpdateRole } from '@/features/role-access/hooks'
import { auditDateMeta, sameText } from '@/features/role-access/shared'
import { errorMessage, withEditErrors } from '@/lib/api-errors'
import type { Role } from '@/services/api/roleAccess'

const helper = createDataTableColumnHelper<Role>()
const columns = helper.columns([
  helper.accessor('role', {
    header: 'Role',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: { editor: { type: 'text', required: true, maxLength: 100, placeholder: 'e.g. RECRUITER' } },
  }),
  helper.accessor('created_by', { header: 'Created by' }),
  helper.accessor('created_at', { header: 'Created', meta: auditDateMeta }),
  helper.accessor('modified_at', { header: 'Last changed', meta: auditDateMeta }),
])

const getRowId = (row: Role) => String(row.id)
const getRowLabel = (row: Role) => row.role

export function RolesTab() {
  const roles = useRoles()
  const createRole = useCreateRole()
  const updateRole = useUpdateRole()
  const deleteRole = useDeleteRole()
  const data = useMemo(() => roles.data ?? [], [roles.data])

  const editing: DataTableEditingConfig<Role> = {
    addLabel: 'Add role',
    onCreate: (values) => withEditErrors(() => createRole.mutateAsync(String(values.role))),
    onUpdate: (row, changes) => withEditErrors(() => updateRole.mutateAsync({ id: row.id, role: String(changes.role) })),
    // Catch duplicates before the round trip; the server checks again.
    validate: (values, row) =>
      data.some((role) => role.id !== row?.id && sameText(role.role, values.role))
        ? { role: 'A role with this name already exists' }
        : {},
    createSuccessMessage: (values) => `Role ${String(values.role)} created.`,
    updateSuccessMessage: () => 'Role renamed.',
  }

  const rowActions: DataTableRowAction<Role>[] = [
    {
      id: 'delete',
      label: 'Delete',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Delete role?',
        message: (row) => `Deleting ${row.role} also removes its permissions and takes it away from every member.`,
        confirmLabel: 'Delete role',
      },
      onClick: async (row) => {
        await deleteRole.mutateAsync(row.id)
      },
    },
  ]

  return (
    <DataTable
      caption="Roles"
      columns={columns}
      data={data}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      loading={roles.isFetching}
      error={roles.isError ? `Could not load roles: ${errorMessage(roles.error)}` : undefined}
      onRetry={() => void roles.refetch()}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search roles"
      enablePagination
      emptyMessage="No roles yet. Use “Add role” to create one."
      editing={editing}
      rowActions={rowActions}
    />
  )
}
