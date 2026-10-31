import { useMemo } from 'react'

import { createDataTableColumnHelper, DataTable } from '@/components/data-table'
import { ReadOnlyNote } from '@/features/role-access/components'
import { useActions, useResources } from '@/features/role-access/hooks'
import { auditDateMeta } from '@/features/role-access/shared'
import { errorMessage } from '@/lib/api-errors'
import type { Action, Resource } from '@/services/api/roleAccess'

// Actions and resources are the building blocks of permissions. The API
// protects itself with the built-in codes, so these tables are read only.

const actionHelper = createDataTableColumnHelper<Action>()
const actionColumns = actionHelper.columns([
  actionHelper.accessor('action_code', { header: 'Action', meta: { badge: { enabled: true, variant: 'info' } } }),
  actionHelper.accessor('created_by', { header: 'Created by' }),
  actionHelper.accessor('created_at', { header: 'Created', meta: auditDateMeta }),
])

const resourceHelper = createDataTableColumnHelper<Resource>()
const resourceColumns = resourceHelper.columns([
  resourceHelper.accessor('resource_code', {
    header: 'Resource',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
  }),
  resourceHelper.accessor('resource_description', { header: 'Description', meta: { wrap: true } }),
  resourceHelper.accessor('created_by', { header: 'Created by' }),
  resourceHelper.accessor('created_at', { header: 'Created', meta: auditDateMeta }),
])

const getId = (row: { id: number }) => String(row.id)

export function ActionsTab() {
  const actions = useActions()
  const data = useMemo(() => actions.data ?? [], [actions.data])
  return (
    <>
      <ReadOnlyNote>Actions are what a permission allows, such as READ or CREATE. This list is read only.</ReadOnlyNote>
      <DataTable
        caption="Actions"
        columns={actionColumns}
        data={data}
        getRowId={getId}
        loading={actions.isFetching}
        error={actions.isError ? `Could not load actions: ${errorMessage(actions.error)}` : undefined}
        onRetry={() => void actions.refetch()}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search actions"
      />
    </>
  )
}

export function ResourcesTab() {
  const resources = useResources()
  const data = useMemo(() => resources.data ?? [], [resources.data])
  return (
    <>
      <ReadOnlyNote>Resources are the parts of the system a permission applies to. This list is read only.</ReadOnlyNote>
      <DataTable
        caption="Resources"
        columns={resourceColumns}
        data={data}
        getRowId={getId}
        loading={resources.isFetching}
        error={resources.isError ? `Could not load resources: ${errorMessage(resources.error)}` : undefined}
        onRetry={() => void resources.refetch()}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search resources"
      />
    </>
  )
}
