import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'

import {
  createLocalStoragePreferenceStorage,
  DataTable,
  dataTableRowClass,
  downloadCsv,
  exportFileName,
  toCsv,
  type DataTableDensity,
  type DataTableExportRequest,
  type DataTablePreferencesConfig,
  type DataTableBulkAction,
  type DataTableDuplicateConfig,
  type DataTableColumnFilter,
  type DataTablePagination,
  type DataTableSorting,
} from '@/components/data-table'
import { demoColumns } from '@/features/data-table-demo/demo-columns'
import { demoRecords, getLargeDataset, type DemoRecord } from '@/features/data-table-demo/demo-data'
import { DownloadIcon } from '@/features/data-table-demo/demo-icons'
import { createDemoRecord, fetchDemoRecords, toQueryParams } from '@/features/data-table-demo/mock-server'
import { useDemoActions } from '@/features/data-table-demo/use-demo-actions'
import { useDemoDuplicate } from '@/features/data-table-demo/use-demo-duplicate'
import { cn } from '@/lib/utils'

type PreviewState = 'data' | 'large' | 'loading' | 'refreshing' | 'empty' | 'error'

// Column layout, widths, page size and sort are remembered in this browser.
const MAIN_TABLE_PREFERENCES: DataTablePreferencesConfig = {
  key: 'demo-records',
  storage: createLocalStoragePreferenceStorage('hr-data-table'),
}
const EXPORT_OPTIONS = { fileName: 'demo-records' }
type PreviewTheme = 'light' | 'dark'

const NO_RECORDS: DemoRecord[] = []
const getRowId = (row: DemoRecord) => row.id
const getRowLabel = (row: DemoRecord) => row.reference
// Rejected records can't be selected in this demo.
const canSelect = (row: DemoRecord) => row.status !== 'Rejected'

function SegmentedControl<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: T
  options: { value: T; label: string }[]
  onChange: (value: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
          className={cn(
            'rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
            'focus-visible:outline-2 focus-visible:outline-brand-600',
            value === option.value ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100',
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  )
}

/**
 * Server mode: the parent owns sorting/search/filter state, fetches with it
 * (TanStack Query dedupes identical queries and ignores stale responses),
 * and passes the returned rows straight to the table.
 */
function ServerModeDemo({ theme }: { theme: PreviewTheme }) {
  const [sorting, setSorting] = useState<DataTableSorting>([])
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState<DataTableColumnFilter[]>([])
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 10 })
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [exportMessage, setExportMessage] = useState('')
  const queryClient = useQueryClient()
  const serverDuplicate = useMemo<DataTableDuplicateConfig<DemoRecord, Omit<DemoRecord, 'id'>>>(
    () => ({
      excludeFields: ['id', 'createdAt', 'status'],
      transform: (copy, original) => ({
        ...(copy as Omit<DemoRecord, 'id'>),
        reference: `${original.reference}-COPY`,
        status: 'Draft',
        createdAt: new Date().toISOString().slice(0, 10),
      }),
      requiresConfirmation: {
        title: 'Duplicate on the server?',
        message: (row) => `The API will create a draft copy of ${row.reference}.`,
        confirmLabel: 'Duplicate',
      },
      onDuplicate: async (draft, original) => {
        // The server validates and assigns the id; then the list is refetched.
        const created = await createDemoRecord(draft, original.id)
        await queryClient.invalidateQueries({ queryKey: ['data-table-demo', 'records'] })
        setExportMessage(`Server created ${created.reference} with id ${created.id}.`)
      },
    }),
    [queryClient],
  )
  const bulkActions = useMemo<DataTableBulkAction<DemoRecord>[]>(
    () => [
      {
        id: 'export',
        label: 'Export',
        icon: <DownloadIcon />,
        // In server mode, use the ids: rows on other pages aren't loaded.
        onClick: ({ ids }) => setExportMessage(`Would request an export of ${ids.length} ids: ${ids.join(', ')}`),
      },
    ],
    [],
  )
  const exportOptions = useMemo(
    () => ({
      fileName: 'server-records',
      // Server mode only has one page: ask the "API" for every matching row.
      // A real app would call a backend export endpoint that also checks access.
      onExportAll: async (request: DataTableExportRequest) => {
        const all = await fetchDemoRecords({
          sorting: request.sorting,
          search: request.globalFilter,
          filters: request.columnFilters,
          pagination: { pageIndex: 0, pageSize: Number.MAX_SAFE_INTEGER },
        })
        const csv = toCsv(
          request.columns.map((column) => column.header),
          all.items.map((record) => request.columns.map((column) => record[column.id as keyof DemoRecord])),
        )
        downloadCsv(csv, exportFileName('server-records', 'all'))
      },
    }),
    [],
  )
  const query = useMemo(
    () => ({ sorting, search, filters, pagination }),
    [sorting, search, filters, pagination],
  )

  const { data: response, isFetching, isError } = useQuery({
    queryKey: ['data-table-demo', 'records', query],
    queryFn: ({ signal }) => fetchDemoRecords(query, signal),
    placeholderData: keepPreviousData,
  })

  const params = toQueryParams(query).toString()
  const muted = theme === 'dark' ? 'text-slate-300' : 'text-slate-600'

  return (
    <section
      data-theme={theme}
      aria-labelledby="server-demo-heading"
      className={cn('space-y-3 rounded-2xl p-4 sm:p-6', theme === 'dark' ? 'bg-slate-950' : 'bg-slate-100')}
    >
      <div className="space-y-1">
        <h2 id="server-demo-heading" className={cn('text-lg font-semibold', theme === 'dark' ? 'text-slate-100' : 'text-slate-900')}>
          Server mode (mock API)
        </h2>
        <p className={cn('text-sm', muted)}>
          The table only reports state changes; a fake API filters, sorts and pages the full dataset after a
          400 ms delay and returns one page plus the total count. Selections are kept as ids across pages.
          Duplicate (⋯ menu) asks the API to create the copy; duplicating the same row twice shows the
          server's validation error.
        </p>
      </div>
      <DataTable
        mode="server"
        columns={demoColumns}
        data={response?.items ?? NO_RECORDS}
        getRowId={getRowId}
        loading={isFetching}
        caption="Demo business records from a mock server"
        maxHeight={320}
        enableSorting
        sorting={sorting}
        onSortingChange={setSorting}
        enableGlobalSearch
        searchPlaceholder="Search on the server…"
        globalFilter={search}
        onGlobalFilterChange={setSearch}
        columnFilters={filters}
        onColumnFiltersChange={setFilters}
        enablePagination
        pagination={pagination}
        onPaginationChange={setPagination}
        rowCount={response?.total}
        enableRowSelection
        selectedRowIds={selectedIds}
        onSelectionChange={(ids) => setSelectedIds(ids)}
        getRowLabel={getRowLabel}
        bulkActions={bulkActions}
        duplicate={serverDuplicate}
        enableExport
        exportOptions={exportOptions}
        error={isError ? 'Could not load records from the server.' : undefined}
      />
      <p className={cn('font-mono text-xs break-all', muted)}>
        GET /records{params ? `?${params}` : ''}
        {response ? ` → ${response.total} matching records` : ''}
      </p>
      {exportMessage && <p className={cn('text-sm break-all', muted)}>{exportMessage}</p>}
    </section>
  )
}

/** Development page for checking the DataTable's layout, states and theming. */
export function DataTableDemo() {
  const [state, setState] = useState<PreviewState>('data')
  const [theme, setTheme] = useState<PreviewTheme>('light')
  const [density, setDensity] = useState<DataTableDensity>('comfortable')
  const [clicked, setClicked] = useState<DemoRecord | null>(null)
  // Local copy so actions (approve, delete) can change it.
  const [records, setRecords] = useState<DemoRecord[]>(demoRecords)
  const [selected, setSelected] = useState<string[]>([])
  const [lastAction, setLastAction] = useState('')
  const log = useCallback((message: string) => setLastAction(message), [])
  const { rowActions, bulkActions } = useDemoActions(setRecords, log)
  const [highlightId, setHighlightId] = useState<string | null>(null)
  const onDuplicated = useCallback(
    (created: DemoRecord, original: DemoRecord) => {
      setHighlightId(created.id)
      log(`Created ${created.reference} (id ${created.id}) from ${original.reference} (id ${original.id}, unchanged)`)
    },
    [log],
  )
  const duplicate = useDemoDuplicate(records, setRecords, onDuplicated)

  const largeRecords = useMemo(() => (state === 'large' ? getLargeDataset() : NO_RECORDS), [state])
  const data =
    state === 'empty' || state === 'loading' || state === 'error' ? NO_RECORDS : state === 'large' ? largeRecords : records

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-8">
      <header className="space-y-2">
        <p className="text-sm font-semibold text-brand-600">Component demo</p>
        <h1 className="text-2xl font-semibold text-slate-900">DataTable</h1>
        <p className="max-w-3xl text-slate-600">
          A reusable table built on TanStack Table. It takes any row type and column definitions; formatting,
          badges, tooltips, sorting and filters are configured per column. Colors come from{' '}
          <code className="text-sm">--data-table-*</code> CSS variables, so a theme can restyle it without touching
          the component. Click a header to sort, search, or open Filters. Select rows for bulk actions, or use a
          row's ⋯ menu (Duplicate opens an editable copy; put "[fail]" in the name to see a save error).
          Use Columns to hide columns, drag a header edge to resize, and Export for CSV; the layout is remembered
          in this browser. Hover or tab to a reference or status to see tooltips. The controls switch between
          sample states (including 5,000 rows), density and the dark theme.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-3">
        <SegmentedControl
          label="Preview state"
          value={state}
          onChange={setState}
          options={[
            { value: 'data', label: 'Data' },
            { value: 'large', label: '5,000 rows' },
            { value: 'loading', label: 'Loading' },
            { value: 'refreshing', label: 'Refreshing' },
            { value: 'empty', label: 'Empty' },
            { value: 'error', label: 'Error' },
          ]}
        />
        <SegmentedControl
          label="Row density"
          value={density}
          onChange={setDensity}
          options={[
            { value: 'compact', label: 'Compact' },
            { value: 'comfortable', label: 'Comfortable' },
            { value: 'spacious', label: 'Spacious' },
          ]}
        />
        <SegmentedControl
          label="Preview theme"
          value={theme}
          onChange={setTheme}
          options={[
            { value: 'light', label: 'Light' },
            { value: 'dark', label: 'Dark' },
          ]}
        />
      </div>

      {/* data-theme only applies to this preview area, not the rest of the app. */}
      <section
        data-theme={theme}
        aria-label="DataTable preview"
        className={cn('space-y-3 rounded-2xl p-4 sm:p-6', theme === 'dark' ? 'bg-slate-950' : 'bg-slate-100')}
      >
        <DataTable
          columns={demoColumns}
          data={data}
          getRowId={getRowId}
          loading={state === 'loading' || state === 'refreshing'}
          enableSorting
          enableGlobalSearch
          searchPlaceholder="Search records…"
          enablePagination
          pageSize={10}
          emptyMessage="No records found. Try another preview state."
          caption="Demo business records"
          maxHeight={420}
          onRowClick={setClicked}
          enableRowSelection={canSelect}
          onSelectionChange={(ids) => setSelected(ids)}
          getRowLabel={getRowLabel}
          rowActions={rowActions}
          bulkActions={bulkActions}
          duplicate={duplicate}
          getRowClassName={(row) => (row.id === highlightId ? dataTableRowClass.highlight : undefined)}
          density={density}
          enableColumnVisibility
          enableColumnResizing
          enableExport
          exportOptions={EXPORT_OPTIONS}
          preferences={MAIN_TABLE_PREFERENCES}
          error={state === 'error' ? 'Could not load records (simulated error).' : undefined}
          onRetry={() => setState('data')}
        />
        <div className={cn('space-y-1 text-sm', theme === 'dark' ? 'text-slate-300' : 'text-slate-600')} aria-live="polite">
          <p>
            {clicked
              ? `Last clicked row: ${clicked.reference} (${clicked.name})`
              : 'Click a row, or focus it and press Enter, to test the row-click callback.'}
          </p>
          <p>
            {selected.length > 0 ? `Selected ids: ${selected.join(', ')}` : 'No rows selected. Rejected rows cannot be selected.'}
          </p>
          {lastAction && <p>Last action: {lastAction}</p>}
          {records !== demoRecords && (
            <button
              type="button"
              className="font-medium text-brand-600 underline-offset-2 hover:underline"
              onClick={() => {
                setRecords(demoRecords)
                setLastAction('Demo data reset')
              }}
            >
              Reset demo data
            </button>
          )}
        </div>
      </section>

      <ServerModeDemo theme={theme} />
    </div>
  )
}
