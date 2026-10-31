import {
  createDataTableColumnHelper,
  dataTableCellClass,
  DataTableEmptyValue,
  type DataTableBadgeVariant,
} from '@/components/data-table'
import { demoRecords, type DemoRecord } from '@/features/data-table-demo/demo-data'
import { initials } from '@/lib/utils'

// The column owns the status → badge mapping; DataTable knows nothing about statuses.
const STATUS_VARIANTS: Record<DemoRecord['status'], DataTableBadgeVariant> = {
  Approved: 'success',
  Pending: 'warning',
  Rejected: 'danger',
  Submitted: 'info',
  Draft: 'default',
}

const LARGE_AMOUNT = 1_000_000

// Filter options are prepared by the page, not hardcoded in DataTable.
const STATUS_OPTIONS = Object.keys(STATUS_VARIANTS).map((status) => ({ label: status, value: status }))
const CATEGORY_OPTIONS = [...new Set(demoRecords.map((record) => record.category))]
  .sort()
  .map((category) => ({ label: category, value: category }))

// A custom cell: avatar initials next to the name.
function renderOwner(owner: string | null) {
  if (!owner) return <DataTableEmptyValue />
  return (
    <span className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[0.625rem] font-semibold text-brand-700"
      >
        {initials(owner)}
      </span>
      {owner}
    </span>
  )
}

const helper = createDataTableColumnHelper<DemoRecord>()

export const demoColumns = helper.columns([
  // Custom renderer + callback tooltip with rich content.
  helper.accessor('reference', {
    header: 'Reference',
    // Mandatory: can't be hidden from the Columns panel.
    enableHiding: false,
    cell: (context) => <span className="font-mono text-xs">{context.getValue()}</span>,
    meta: {
      filter: { enabled: true, type: 'text', placeholder: 'e.g. REQ-10' },
      tooltip: {
        enabled: true,
        content: ({ row }) => (
          <span className="block space-y-0.5">
            <span className="block font-semibold">{row.reference}</span>
            <span className="block">
              {row.category} · {row.owner ?? 'No owner'}
            </span>
          </span>
        ),
      },
    },
  }),
  // Long text that wraps.
  helper.accessor('name', {
    header: 'Name',
    size: 320,
    minSize: 240,
    meta: { wrap: true },
  }),
  // Plain default cell + dropdown filter.
  helper.accessor('category', {
    header: 'Category',
    meta: { filter: { enabled: true, type: 'select', options: CATEGORY_OPTIONS } },
  }),
  // Locale-aware currency (per-row currency code) + conditional styling.
  helper.accessor('amount', {
    header: 'Amount',
    meta: {
      align: 'right',
      format: { type: 'currency', currency: ({ row }) => row.currency, locale: 'en-IN' },
      filter: { enabled: true, type: 'number', step: 1000 },
      // Exports keep the raw number (good for spreadsheets); this names its currency.
      exportHeader: 'Amount (in record currency)',
      cellClassName: ({ value }) => {
        const amount = Number(value)
        if (amount < 0) return dataTableCellClass.negative
        if (amount >= LARGE_AMOUNT) return dataTableCellClass.strong
        return undefined
      },
    },
  }),
  // Date format; null and invalid dates show the placeholder.
  helper.accessor('createdAt', {
    header: 'Created',
    meta: {
      format: { type: 'date', dateStyle: 'medium', locale: 'en-IN' },
      filter: { enabled: true, type: 'dateRange', label: 'Created date' },
    },
  }),
  // Custom React renderer; null owners show the placeholder.
  helper.accessor('owner', {
    header: 'Owner',
    // Not sortable, to show a plain (non-interactive) header.
    enableSorting: false,
    cell: (context) => renderOwner(context.getValue()),
  }),
  // Badge with a dynamic variant + a static tooltip.
  helper.accessor('status', {
    header: 'Status',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => STATUS_VARIANTS[value as DemoRecord['status']],
      },
      filter: { enabled: true, type: 'select', options: STATUS_OPTIONS },
      tooltip: { enabled: true, content: 'Current approval status' },
    },
  }),
])
