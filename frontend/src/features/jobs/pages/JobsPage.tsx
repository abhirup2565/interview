import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { createDataTableColumnHelper, DataTable, DataTableEmptyValue } from '@/components/data-table'
import { useJobs } from '@/features/jobs/hooks'
import {
  formatSalary,
  JOB_STATUS_CODES,
  JOB_STATUS_VARIANT,
  jobStatusLabel,
  WORK_MODE_LABELS,
} from '@/features/jobs/status'
import { friendlyError, isForbidden } from '@/lib/api-errors'
import type { JobStatusCode, JobSummary, WorkMode } from '@/services/api/jobs'

const helper = createDataTableColumnHelper<JobSummary>()
const STATUS_OPTIONS = JOB_STATUS_CODES.map((code) => ({ label: jobStatusLabel(code), value: code }))
const MODE_OPTIONS = (Object.keys(WORK_MODE_LABELS) as WorkMode[]).map((mode) => ({ label: WORK_MODE_LABELS[mode], value: mode }))

const columns = helper.columns([
  helper.accessor('job_code', {
    header: 'Code',
    cell: ({ row }) => (
      <span className="font-mono text-xs whitespace-nowrap">
        {row.original.job_code}
        {row.original.version > 1 && <span className="ml-1 text-slate-500">v{row.original.version}</span>}
      </span>
    ),
  }),
  helper.accessor('title', { header: 'Title', cell: (context) => <span className="font-medium">{context.getValue()}</span> }),
  helper.accessor((row) => row.status.code, {
    id: 'status',
    header: 'Status',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => JOB_STATUS_VARIANT[value as JobStatusCode],
        label: ({ value }) => jobStatusLabel(value as JobStatusCode),
      },
      filter: { enabled: true, type: 'select', options: STATUS_OPTIONS, allLabel: 'All statuses' },
    },
  }),
  helper.accessor('work_mode', {
    header: 'Mode',
    cell: (context) => WORK_MODE_LABELS[context.getValue()],
    meta: { filter: { enabled: true, type: 'select', options: MODE_OPTIONS, allLabel: 'All modes' } },
  }),
  helper.accessor('location', { header: 'Location', cell: (context) => context.getValue() ?? <DataTableEmptyValue /> }),
  helper.accessor('vacancy', { header: 'Vacancies', meta: { align: 'right' } }),
  helper.accessor((row) => Number(row.salary_max), {
    id: 'salary',
    header: 'Salary',
    cell: ({ row }) => <span className="whitespace-nowrap">{formatSalary(row.original.salary_min, row.original.salary_max)}</span>,
    meta: { align: 'right' },
  }),
  helper.accessor('has_jd', {
    header: 'JD',
    enableGlobalFilter: false,
    cell: (context) =>
      context.getValue() ? <span aria-label="Uploaded">✓</span> : <DataTableEmptyValue />,
    meta: { align: 'center' },
  }),
  helper.accessor((row) => row.modified_at ?? row.created_at, {
    id: 'updated',
    header: 'Updated',
    enableGlobalFilter: false,
    meta: { format: { type: 'date', dateStyle: 'medium' } },
  }),
])

const getRowId = (row: JobSummary) => String(row.id)
const getRowLabel = (row: JobSummary) => `${row.title} (${row.job_code} v${row.version})`

export function JobsPage() {
  const navigate = useNavigate()
  const [allVersions, setAllVersions] = useState(false)
  const jobs = useJobs({ allVersions })
  const data = useMemo(() => jobs.data ?? [], [jobs.data])

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Jobs"
        description="Job openings and where each one is: draft, waiting for approval, published…"
        actions={
          <Link
            to="/jobs/new"
            className="inline-flex h-10 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600"
          >
            New job
          </Link>
        }
      />
      <label className="inline-flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={allVersions}
          onChange={(event) => setAllVersions(event.target.checked)}
          className="size-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
        />
        Show older versions too
      </label>
      <DataTable
        caption="Jobs"
        columns={columns}
        data={data}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        loading={jobs.isFetching}
        error={jobs.isError ? friendlyError(jobs.error, 'view jobs') : undefined}
        onRetry={jobs.isError && !isForbidden(jobs.error) ? () => void jobs.refetch() : undefined}
        onRowClick={(row) => navigate(`/jobs/${row.id}`)}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search by title, code or location"
        enablePagination
        emptyMessage="No jobs yet. Use “New job” to create one."
      />
    </div>
  )
}
