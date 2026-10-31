import { useMemo } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  type DataTableEditingConfig,
  type DataTableEditorOption,
  type DataTableRowAction,
} from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import {
  useActions,
  useCreatePermission,
  useDeletePermission,
  usePermissions,
  useResources,
  useRoles,
  useUpdatePermission,
} from '@/features/role-access/hooks'
import { auditDateMeta } from '@/features/role-access/shared'
import { errorMessage, withEditErrors } from '@/lib/api-errors'
import type { Permission, PermissionCreate } from '@/services/api/roleAccess'

/** A permission with names looked up, for display, sorting, search and filters. */
type PermissionRow = Permission & { role_name: string; action_code: string; resource_code: string }

const helper = createDataTableColumnHelper<PermissionRow>()

interface Options {
  roles: DataTableEditorOption[]
  actions: DataTableEditorOption[]
  resources: DataTableEditorOption[]
}

/** Filter options use the names shown in the cells. */
const byLabel = (options: DataTableEditorOption[]) => options.map((option) => ({ label: option.label, value: option.label }))

function buildColumns(options: Options) {
  return helper.columns([
    helper.accessor('role_name', {
      header: 'Role',
      cell: (context) => <span className="font-medium">{context.getValue()}</span>,
      meta: {
        filter: { enabled: true, type: 'select', options: byLabel(options.roles), allLabel: 'All roles' },
        editor: { type: 'select', field: 'role_id', label: 'Role', required: true, options: options.roles, getValue: (row) => row.role_id },
      },
    }),
    helper.accessor('action_code', {
      header: 'Action',
      meta: {
        badge: { enabled: true, variant: 'info' },
        filter: { enabled: true, type: 'select', options: byLabel(options.actions), allLabel: 'All actions' },
        editor: { type: 'select', field: 'action_id', label: 'Action', required: true, options: options.actions, getValue: (row) => row.action_id },
      },
    }),
    helper.accessor('resource_code', {
      header: 'Resource',
      meta: {
        filter: { enabled: true, type: 'select', options: byLabel(options.resources), allLabel: 'All resources' },
        editor: { type: 'select', field: 'resource_id', label: 'Resource', required: true, options: options.resources, getValue: (row) => row.resource_id },
      },
    }),
    helper.accessor('created_by', { header: 'Created by' }),
    helper.accessor('created_at', { header: 'Created', meta: auditDateMeta }),
  ])
}

const getRowId = (row: PermissionRow) => String(row.id)
const getRowLabel = (row: PermissionRow) => `${row.role_name} ${row.action_code} ${row.resource_code}`
const UNKNOWN = '(deleted)'

export function RolePermissionsTab() {
  const permissions = usePermissions()
  const roles = useRoles()
  const actions = useActions()
  const resources = useResources()
  const createPermission = useCreatePermission()
  const updatePermission = useUpdatePermission()
  const deletePermission = useDeletePermission()

  const options = useMemo<Options>(
    () => ({
      roles: (roles.data ?? []).map((role) => ({ label: role.role, value: role.id })),
      actions: (actions.data ?? []).map((action) => ({ label: action.action_code, value: action.id })),
      resources: (resources.data ?? []).map((resource) => ({ label: resource.resource_code, value: resource.id })),
    }),
    [roles.data, actions.data, resources.data],
  )
  const columns = useMemo(() => buildColumns(options), [options])

  const data = useMemo<PermissionRow[]>(() => {
    const name = (list: DataTableEditorOption[], id: number) => list.find((option) => option.value === id)?.label ?? UNKNOWN
    return (permissions.data ?? []).map((permission) => ({
      ...permission,
      role_name: name(options.roles, permission.role_id),
      action_code: name(options.actions, permission.action_id),
      resource_code: name(options.resources, permission.resource_id),
    }))
  }, [permissions.data, options])

  const queries = [permissions, roles, actions, resources]
  const failed = queries.find((query) => query.isError)

  const editing: DataTableEditingConfig<PermissionRow> = {
    addLabel: 'Add permission',
    onCreate: (values) => withEditErrors(() => createPermission.mutateAsync(values as unknown as PermissionCreate)),
    onUpdate: (row, changes) =>
      withEditErrors(() =>
        updatePermission.mutateAsync({ id: row.id, changes: changes as Partial<PermissionCreate> }),
      ),
    // One permission per role + action + resource; the server checks again.
    validate: (values, row) =>
      data.some(
        (permission) =>
          permission.id !== row?.id &&
          permission.role_id === values.role_id &&
          permission.action_id === values.action_id &&
          permission.resource_id === values.resource_id,
      )
        ? { resource_id: 'This role already has this permission' }
        : {},
    createSuccessMessage: () => 'Permission added.',
    updateSuccessMessage: () => 'Permission updated.',
  }

  const rowActions: DataTableRowAction<PermissionRow>[] = [
    {
      id: 'delete',
      label: 'Delete',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Delete permission?',
        message: (row) => `${row.role_name} will no longer be allowed to ${row.action_code} ${row.resource_code}.`,
        confirmLabel: 'Delete permission',
      },
      onClick: async (row) => {
        await deletePermission.mutateAsync(row.id)
      },
    },
  ]

  return (
    <DataTable
      caption="Role permissions"
      columns={columns}
      data={data}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      loading={queries.some((query) => query.isFetching)}
      error={failed ? `Could not load permissions: ${errorMessage(failed.error)}` : undefined}
      onRetry={() => queries.forEach((query) => void query.refetch())}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search by role, action or resource"
      enablePagination
      pageSize={25}
      emptyMessage="No permissions yet. Use “Add permission” to grant one."
      editing={editing}
      rowActions={rowActions}
    />
  )
}
