import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import {
  createDataTableColumnHelper,
  DataTable,
  DataTableEmptyValue,
  type DataTableColumnFilter,
  type DataTablePagination,
} from '@/components/data-table'
import { formatUtc } from '@/features/authorisation/status'
import { useInboundEmails } from '@/features/candidates/hooks'
import { MAIL_STATUS_CODES, MAIL_STATUS_VARIANT, mailStatusLabel, personName } from '@/features/candidates/status'
import { friendlyError, isForbidden } from '@/lib/api-errors'
import type { InboundEmail, InboundEmailStatus } from '@/services/api/inboundEmails'

const helper = createDataTableColumnHelper<InboundEmail>()
const STATUS_OPTIONS = MAIL_STATUS_CODES.map((code) => ({ label: mailStatusLabel(code), value: code }))

/** The outcome in words: the reason for a rejection, or what was created. */
function Outcome({ mail }: { mail: InboundEmail }) {
  if (mail.reason) return <span className="text-slate-700">{mail.reason}</span>
  if (mail.status === 'ACCEPTED' && mail.candidate_id) {
    return (
      <Link to={`/candidates/${mail.candidate_id}`} className="text-brand-700 hover:underline">
        Application created
      </Link>
    )
  }
  if (mail.status === 'FORWARDED') return <span className="text-slate-500">Waiting for Recruitment…</span>
  return <DataTableEmptyValue />
}

const columns = helper.columns([
  helper.accessor('received_at', {
    header: 'Received',
    cell: (context) => <span className="whitespace-nowrap">{formatUtc(context.getValue())}</span>,
  }),
  helper.accessor('from_address', {
    header: 'From',
    cell: ({ row }) => (
      <span className="block max-w-64">
        <span className="block font-medium">{personName(row.original) ?? <DataTableEmptyValue />}</span>
        <span className="block truncate text-xs text-slate-500" title={row.original.from_address}>
          {row.original.from_address}
        </span>
      </span>
    ),
  }),
  helper.accessor('subject', {
    header: 'Subject',
    cell: (context) => (
      <span className="block max-w-56 truncate" title={context.getValue()}>
        {context.getValue() || <DataTableEmptyValue />}
      </span>
    ),
  }),
  helper.accessor('job_code', {
    header: 'Job',
    cell: (context) => (context.getValue() ? <span className="font-mono text-xs">{context.getValue()}</span> : <DataTableEmptyValue />),
  }),
  helper.accessor('status', {
    header: 'Status',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => MAIL_STATUS_VARIANT[value as InboundEmailStatus],
        label: ({ value }) => mailStatusLabel(value as InboundEmailStatus),
      },
      filter: { enabled: true, type: 'select', options: STATUS_OPTIONS, allLabel: 'All statuses' },
    },
  }),
  helper.display({
    id: 'outcome',
    header: 'Outcome',
    cell: ({ row }) => (
      <span className="block max-w-96 min-w-56 text-sm whitespace-normal">
        <Outcome mail={row.original} />
      </span>
    ),
  }),
])

const getRowId = (row: InboundEmail) => String(row.id)
const getRowLabel = (row: InboundEmail) => `${row.from_address}: ${row.subject}`

export function InboundEmailsPage() {
  const navigate = useNavigate()
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 25 })
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState<DataTableColumnFilter[]>([])
  const statusFilter = filters.find((filter) => filter.id === 'status')?.value
  const status = statusFilter?.type === 'select' ? (statusFilter.value as InboundEmailStatus) : undefined
  const mails = useInboundEmails({
    skip: pagination.pageIndex * pagination.pageSize,
    limit: pagination.pageSize,
    search,
    status,
  })

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Incoming mails"
        description="Every application mail received, and what happened to it. Rejected mails show why, so you can tell a candidate what to fix."
      />
      <DataTable
        caption="Incoming mails"
        columns={columns}
        data={mails.data?.items ?? []}
        getRowId={getRowId}
        getRowLabel={getRowLabel}
        mode="server"
        rowCount={mails.data?.total}
        loading={mails.isFetching}
        error={mails.isError ? friendlyError(mails.error, 'view incoming mails') : undefined}
        onRetry={mails.isError && !isForbidden(mails.error) ? () => void mails.refetch() : undefined}
        onRowClick={(row) => {
          if (row.candidate_id) navigate(`/candidates/${row.candidate_id}`)
        }}
        enableGlobalSearch
        searchPlaceholder="Search by sender, name or subject"
        globalFilter={search}
        onGlobalFilterChange={setSearch}
        columnFilters={filters}
        onColumnFiltersChange={setFilters}
        enablePagination
        pageSizeOptions={[10, 25, 50, 100]}
        pagination={pagination}
        onPaginationChange={setPagination}
        emptyMessage="No mails yet. They appear here once the mailbox is read."
      />
    </div>
  )
}
