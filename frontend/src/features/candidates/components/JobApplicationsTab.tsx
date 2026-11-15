import { useState } from 'react'
import { useNavigate } from 'react-router'

import { createDataTableColumnHelper, DataTable, type DataTablePagination } from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import { CallCell } from '@/features/calls/components/CallCell'
import { CvButton } from '@/features/candidates/components/CvButton'
import { useApplications } from '@/features/candidates/hooks'
import { APPLICATION_STATUS_VARIANT } from '@/features/candidates/status'
import { ScreeningCell } from '@/features/screening/components/ScreeningCell'
import { friendlyError, isForbidden } from '@/lib/api-errors'
import type { Application, ApplicationListParams } from '@/services/api/candidates'
import type { Job } from '@/services/api/jobs'

const helper = createDataTableColumnHelper<Application>()

const columns = helper.columns([
  helper.accessor((row) => `${row.candidate.first_name} ${row.candidate.last_name}`, {
    id: 'candidate',
    header: 'Candidate',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
  }),
  helper.accessor((row) => row.candidate.email, { id: 'email', header: 'Email' }),
  helper.accessor((row) => row.candidate.phone, {
    id: 'phone',
    header: 'Phone',
    cell: (context) => <span className="whitespace-nowrap">{context.getValue()}</span>,
  }),
  helper.accessor('job_version', { header: 'Version', cell: (context) => `v${context.getValue()}` }),
  helper.accessor('received_at', {
    header: 'Received',
    cell: (context) => <span className="whitespace-nowrap">{formatUtc(context.getValue())}</span>,
  }),
  helper.display({
    id: 'screening',
    header: 'CV screening',
    cell: ({ row }) => <ScreeningCell application={row.original} />,
  }),
  helper.display({
    id: 'call',
    header: 'Screening call',
    cell: ({ row }) => <CallCell application={row.original} />,
  }),
  helper.accessor('status', {
    header: 'Status',
    cell: ({ row }) => row.original.status_name,
    meta: { badge: { enabled: true, variant: ({ value }) => APPLICATION_STATUS_VARIANT[value as Application['status']] } },
  }),
  helper.display({
    id: 'cv',
    header: 'Resume',
    cell: ({ row }) => <CvButton applicationId={row.original.id} filename={row.original.cv_filename} />,
  }),
])

const getRowId = (row: Application) => String(row.id)
const getRowLabel = (row: Application) => `${row.candidate.first_name} ${row.candidate.last_name}`

/** Applications for this job code (every version), newest first. */
export function JobApplicationsTab({ job }: { job: Job }) {
  const navigate = useNavigate()
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 25 })
  const [search, setSearch] = useState('')
  const [order, setOrder] = useState<NonNullable<ApplicationListParams['order']>>('newest')
  const [suggestion, setSuggestion] = useState<ApplicationListParams['suggestion']>()
  const applications = useApplications({
    jobCode: job.job_code,
    search,
    order,
    suggestion,
    skip: pagination.pageIndex * pagination.pageSize,
    limit: pagination.pageSize,
  })

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-500">
        Candidates apply by mailing their resume with <span className="font-mono">job id: {job.job_code}</span> while the
        job is published. Applications to every version of this job are listed.
      </p>
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <label className="flex items-center gap-2 text-slate-600">
          Order
          <select
            value={order}
            onChange={(event) => {
              setOrder(event.target.value as typeof order)
              setPagination((page) => ({ ...page, pageIndex: 0 }))
            }}
            className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-slate-900"
          >
            <option value="newest">Newest first</option>
            <option value="score">Highest screening score</option>
          </select>
        </label>
        <label className="flex items-center gap-2 text-slate-600">
          Suggestion
          <select
            value={suggestion ?? ''}
            onChange={(event) => {
              setSuggestion((event.target.value || undefined) as typeof suggestion)
              setPagination((page) => ({ ...page, pageIndex: 0 }))
            }}
            className="h-9 rounded-lg border border-slate-300 bg-white px-2 text-slate-900"
          >
            <option value="">Any</option>
            <option value="PASS">Pass</option>
            <option value="BELOW">Below</option>
          </select>
        </label>
        <p className="text-xs text-slate-500">
          CV screening scores are suggestions from an AI reading of the resume: a person decides.
        </p>
      </div>
      <DataTable
        caption={`Applications for ${job.job_code}`}
        columns={columns}
        data={applications.data?.items ?? []}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        mode="server"
        rowCount={applications.data?.total}
        loading={applications.isFetching}
        error={applications.isError ? friendlyError(applications.error, 'view applications') : undefined}
        onRetry={applications.isError && !isForbidden(applications.error) ? () => void applications.refetch() : undefined}
        onRowClick={(row) => navigate(`/candidates/${row.candidate.id}`)}
        enableGlobalSearch
        searchPlaceholder="Search by name or email"
        globalFilter={search}
        onGlobalFilterChange={setSearch}
        enablePagination
        pageSizeOptions={[10, 25, 50, 100]}
        pagination={pagination}
        onPaginationChange={setPagination}
        emptyMessage={
          job.status.code === 'PUBLISHED'
            ? 'No applications yet.'
            : 'No applications. Mails are only accepted while the job is published.'
        }
      />
    </div>
  )
}
