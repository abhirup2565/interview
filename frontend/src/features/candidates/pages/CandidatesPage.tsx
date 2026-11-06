import { useState } from 'react'
import { useNavigate } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { createDataTableColumnHelper, DataTable, type DataTablePagination } from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import { useCandidates } from '@/features/candidates/hooks'
import { friendlyError, isForbidden } from '@/lib/api-errors'
import type { Candidate } from '@/services/api/candidates'

const helper = createDataTableColumnHelper<Candidate>()

const columns = helper.columns([
  helper.accessor((row) => `${row.first_name} ${row.last_name}`, {
    id: 'name',
    header: 'Name',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
  }),
  helper.accessor('email', { header: 'Email' }),
  helper.accessor('phone', { header: 'Phone', cell: (context) => <span className="whitespace-nowrap">{context.getValue()}</span> }),
  helper.accessor((row) => row.applications.map((a) => a.job_code).join(', '), {
    id: 'applied_to',
    header: 'Applied to',
    cell: ({ row }) => (
      <span className="flex flex-wrap gap-1">
        {row.original.applications.map((application) => (
          <span
            key={application.id}
            title={application.job_title}
            className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs whitespace-nowrap text-slate-700"
          >
            {application.job_code}
          </span>
        ))}
      </span>
    ),
  }),
  helper.accessor('created_at', {
    header: 'First applied',
    cell: (context) => <span className="whitespace-nowrap">{formatUtc(context.getValue())}</span>,
  }),
])

const getRowId = (row: Candidate) => String(row.id)
const getRowLabel = (row: Candidate) => `${row.first_name} ${row.last_name}`

export function CandidatesPage() {
  const navigate = useNavigate()
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 25 })
  const [search, setSearch] = useState('')
  const candidates = useCandidates({ skip: pagination.pageIndex * pagination.pageSize, limit: pagination.pageSize, search })

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Candidates"
        description="People who applied by email. A candidate is created from their first application mail; see Incoming mails for every mail received."
      />
      <DataTable
        caption="Candidates"
        columns={columns}
        data={candidates.data?.items ?? []}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        mode="server"
        rowCount={candidates.data?.total}
        loading={candidates.isFetching}
        error={candidates.isError ? friendlyError(candidates.error, 'view candidates') : undefined}
        onRetry={candidates.isError && !isForbidden(candidates.error) ? () => void candidates.refetch() : undefined}
        onRowClick={(row) => navigate(`/candidates/${row.id}`)}
        enableGlobalSearch
        searchPlaceholder="Search by name, email or phone"
        globalFilter={search}
        onGlobalFilterChange={setSearch}
        enablePagination
        pageSizeOptions={[10, 25, 50, 100]}
        pagination={pagination}
        onPaginationChange={setPagination}
        emptyMessage="No candidates yet. They appear here when someone applies by email."
      />
    </div>
  )
}
