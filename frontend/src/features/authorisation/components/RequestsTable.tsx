import type { UseQueryResult } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useNavigate } from 'react-router'

import { createDataTableColumnHelper, DataTable, DataTableEmptyValue } from '@/components/data-table'
import { currentStepLabel, recordLabel, REQUEST_STATUS_VARIANT, statusLabel } from '@/features/authorisation/status'
import { friendlyError, isForbidden } from '@/lib/api-errors'
import type { AuthorisationRequest, RequestStatus } from '@/services/api/authorisation'

const helper = createDataTableColumnHelper<AuthorisationRequest>()
const STATUS_OPTIONS = (['PENDING', 'APPROVED', 'REJECTED', 'CANCELLED'] as RequestStatus[]).map((status) => ({
  label: statusLabel(status),
  value: status,
}))

function buildColumns(templateCodes: string[]) {
  return helper.columns([
    helper.accessor('id', {
      header: 'Request',
      cell: (context) => <span className="font-mono text-xs">#{context.getValue()}</span>,
    }),
    helper.accessor((row) => recordLabel(row), {
      id: 'record',
      header: 'Record',
      cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    }),
    helper.accessor('template_code', {
      header: 'Template',
      meta: {
        filter: {
          enabled: templateCodes.length > 1,
          type: 'select',
          options: templateCodes.map((code) => ({ label: code, value: code })),
          allLabel: 'All templates',
        },
      },
    }),
    helper.accessor('status', {
      header: 'Status',
      meta: {
        badge: {
          enabled: true,
          variant: ({ value }) => REQUEST_STATUS_VARIANT[value as RequestStatus],
          label: ({ value }) => statusLabel(value as RequestStatus),
        },
        filter: { enabled: true, type: 'select', options: STATUS_OPTIONS, allLabel: 'All statuses' },
      },
    }),
    helper.accessor((row) => currentStepLabel(row), {
      id: 'current_step',
      header: 'Current step',
      enableSorting: false,
      cell: (context) => context.getValue() ?? <DataTableEmptyValue />,
    }),
    helper.accessor((row) => row.requested_by_name ?? row.requested_by, { id: 'requested_by', header: 'Requested by' }),
    helper.accessor('created_at', { header: 'Requested', meta: { format: { type: 'date', dateStyle: 'medium' } } }),
  ])
}

const getRowId = (row: AuthorisationRequest) => String(row.id)
const getRowLabel = (row: AuthorisationRequest) => `request ${row.id} for ${recordLabel(row)}`

interface RequestsTableProps {
  caption: string
  query: UseQueryResult<AuthorisationRequest[]>
  /** Finishes "You don't have permission to …" */
  viewAction: string
  emptyMessage: string
}

/** A list of approval requests; clicking a row opens it. */
export function RequestsTable({ caption, query, viewAction, emptyMessage }: RequestsTableProps) {
  const navigate = useNavigate()
  const data = useMemo(() => query.data ?? [], [query.data])
  const templateCodes = useMemo(() => [...new Set(data.map((row) => row.template_code))].sort(), [data])
  const columns = useMemo(() => buildColumns(templateCodes), [templateCodes])

  return (
    <DataTable
      caption={caption}
      columns={columns}
      data={data}
      getRowId={getRowId}
      getRowLabel={getRowLabel}
      loading={query.isFetching}
      error={query.isError ? friendlyError(query.error, viewAction) : undefined}
      // Retrying won't help without the permission.
      onRetry={query.isError && !isForbidden(query.error) ? () => void query.refetch() : undefined}
      onRowClick={(row) => navigate(`/approvals/${row.id}`)}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search by record, template or requester"
      enablePagination
      emptyMessage={emptyMessage}
    />
  )
}
