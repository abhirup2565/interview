import { useNavigate } from 'react-router'

import { createDataTableColumnHelper, DataTable, dataTableRowClass } from '@/components/data-table'
import { useJobVersions } from '@/features/jobs/hooks'
import { formatSalary, JOB_STATUS_VARIANT, jobStatusLabel } from '@/features/jobs/status'
import { friendlyError } from '@/lib/api-errors'
import type { Job, JobStatusCode, JobSummary } from '@/services/api/jobs'

const helper = createDataTableColumnHelper<JobSummary>()
const columns = helper.columns([
  helper.accessor('version', { header: 'Version', cell: (context) => `v${context.getValue()}`, size: 90 }),
  helper.accessor('title', { header: 'Title' }),
  helper.accessor((row) => row.status.code, {
    id: 'status',
    header: 'Status',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => JOB_STATUS_VARIANT[value as JobStatusCode],
        label: ({ value }) => jobStatusLabel(value as JobStatusCode),
      },
    },
  }),
  helper.accessor('vacancy', { header: 'Vacancies', meta: { align: 'right' } }),
  helper.display({
    id: 'salary',
    header: 'Salary',
    cell: ({ row }) => formatSalary(row.original.salary_min, row.original.salary_max),
    meta: { align: 'right' },
  }),
  helper.accessor('created_at', { header: 'Created', meta: { format: { type: 'date', dateStyle: 'medium' } } }),
])

export function VersionsTab({ job }: { job: Job }) {
  const navigate = useNavigate()
  const versions = useJobVersions(job.job_code)
  return (
    <DataTable
      caption={`Versions of ${job.job_code}`}
      columns={columns}
      data={versions.data ?? []}
      getRowId={(row) => String(row.id)}
      getRowLabel={(row) => `version ${row.version}`}
      getRowClassName={(row) => (row.id === job.id ? dataTableRowClass.highlight : undefined)}
      onRowClick={(row) => navigate(`/jobs/${row.id}`)}
      loading={versions.isFetching}
      error={versions.isError ? friendlyError(versions.error, 'view jobs') : undefined}
      emptyMessage="No versions."
    />
  )
}
