import {
  FlexRender,
  useTable,
  type Cell,
  type CellContext,
  type Column,
  type ColumnFiltersState,
  type ColumnSizingState,
  type ColumnVisibilityState,
  type RowData,
  type RowSelectionState,
  type Updater,
} from '@tanstack/react-table'
import { Fragment, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react'

import { toBadgeVariant } from '@/components/data-table/data-table.constants'
import {
  DataTableContext,
  useDataTableContext,
  type DataTableContextValue,
} from '@/components/data-table/data-table.context'
import {
  createDataTableColumnHelper,
  dataTableColumnFilterFn,
  dataTableGlobalFilterFn,
  dataTableSortFn,
  getDataTableFeatures,
  type DataTableFeatures,
} from '@/components/data-table/data-table.features'
import { createDuplicatePayload } from '@/components/data-table/data-table.duplicate'
import {
  changedValues,
  DataTableEditError,
  hiddenFieldErrors,
  initialRawDraft,
  isEditorActive,
  parseDraft,
  type EditorSpec,
  type RawDraft,
  type RawValue,
} from '@/components/data-table/data-table.editing'
import { defaultExportValue, downloadCsv, exportFileName, toCsv } from '@/components/data-table/data-table.export'
import { formatCellValue, formatDisplayValue, hasContent } from '@/components/data-table/data-table.format'
import {
  clampPageIndex,
  DEFAULT_PAGE_SIZE_OPTIONS,
  getPageCount,
  getPageSummary,
  withCurrentPageSize,
} from '@/components/data-table/data-table.pagination'
import {
  collectColumnIds,
  sanitizePreferences,
  type DataTablePreferences,
} from '@/components/data-table/data-table.preferences'
import type {
  DataTableBulkAction,
  DataTableCellContext,
  DataTableColumnDef,
  DataTableColumnFilter,
  DataTableColumnMeta,
  DataTableFilterValue,
  DataTablePagination as DataTablePaginationState,
  DataTableConfirmConfig,
  DataTableProps,
  DataTableRowAction,
  DataTableSelection,
  DataTableSorting,
} from '@/components/data-table/data-table.types'
import { DataTableBadge } from '@/components/data-table/DataTableBadge'
import { DataTableBulkBar } from '@/components/data-table/DataTableBulkBar'
import { DataTableCellEditor } from '@/components/data-table/DataTableCellEditor'
import { DataTableCheckbox } from '@/components/data-table/DataTableCheckbox'
import { DataTableConfirmDialog, type ConfirmRequest } from '@/components/data-table/DataTableConfirmDialog'
import { DataTableDuplicateDialog, type DuplicateRequest } from '@/components/data-table/DataTableDuplicateDialog'
import { DataTableMenu, type DataTableMenuItem } from '@/components/data-table/DataTableMenu'
import { DataTablePagination } from '@/components/data-table/DataTablePagination'
import { DataTableRowActions } from '@/components/data-table/DataTableRowActions'
import { DataTableToolbar, type ToolbarFilter } from '@/components/data-table/DataTableToolbar'
import { DataTableTooltip } from '@/components/data-table/DataTableTooltip'
import { cn } from '@/lib/utils'

import './data-table.css'

/** Placeholder for a missing value. Use it in custom cell renderers too. */
export function DataTableEmptyValue() {
  return (
    <span className="data-table__empty-value" aria-label="No value">
      —
    </span>
  )
}

function isEmptyValue(value: unknown) {
  return value === null || value === undefined || (typeof value === 'string' && value.trim() === '')
}

/**
 * Cell used when a column has no `cell` renderer: applies `meta.format` (or
 * plain display) and shows the placeholder when there is nothing to show
 * (null, undefined, blank text, invalid numbers/dates, objects).
 */
function DefaultCell<TData extends RowData>(context: CellContext<DataTableFeatures<TData>, TData, unknown>) {
  const value = context.getValue()
  const content = formatCellValue(value, context.column.columnDef.meta?.format, { value, row: context.row.original })
  return hasContent(content) ? content : <DataTableEmptyValue />
}

/**
 * The single cell pipeline:
 * 1. raw value
 * 2. content: the column's custom `cell`, or DefaultCell (format / plain value)
 * 3. badge (meta.badge): wraps that content, or shows `badge.label` instead of it;
 *    skipped for empty values unless a label is given
 * 4. tooltip (meta.tooltip): wraps the result; skipped when its content is empty
 * Conditional classes (meta.cellClassName) go on the <td> (see DataTable).
 */
function renderCell<TData extends RowData>(
  cell: Cell<DataTableFeatures<TData>, TData, unknown>,
  context: DataTableCellContext<TData>,
): ReactNode {
  const meta = cell.column.columnDef.meta
  let content: ReactNode = <FlexRender cell={cell} />

  const badge = meta?.badge
  if (badge?.enabled && (!isEmptyValue(context.value) || badge.label)) {
    const variant = toBadgeVariant(typeof badge.variant === 'function' ? badge.variant(context) : badge.variant)
    content = <DataTableBadge variant={variant}>{badge.label ? badge.label(context) : content}</DataTableBadge>
  }

  const tooltip = meta?.tooltip
  if (tooltip?.enabled) {
    const tip =
      tooltip.content === undefined
        ? formatDisplayValue(context.value)
        : typeof tooltip.content === 'function'
          ? tooltip.content(context)
          : tooltip.content
    if (hasContent(tip)) content = <DataTableTooltip content={tip}>{content}</DataTableTooltip>
  }

  return content
}

function resolveCellClassName<TData>(
  meta: DataTableColumnMeta<TData> | undefined,
  context: DataTableCellContext<TData>,
) {
  const className = meta?.cellClassName
  const result = typeof className === 'function' ? className(context) : className
  return typeof result === 'string' ? result : undefined
}

// Clicks on these (or inside them) are the element's own interaction, not a row click.
const INTERACTIVE_SELECTOR = [
  'a',
  'button',
  'input',
  'select',
  'textarea',
  'label',
  'summary',
  '[role="button"]',
  '[role="link"]',
  '[role="checkbox"]',
  '[role="menuitem"]',
  '[contenteditable="true"]',
  '[data-row-click-ignore]',
].join(',')

function isInteractiveTarget(event: MouseEvent<HTMLTableRowElement>) {
  const target = event.target
  if (!(target instanceof Element)) return false
  const interactive = target.closest(INTERACTIVE_SELECTOR)
  return interactive !== null && event.currentTarget.contains(interactive)
}

function sizeStyle<TData extends RowData>(column: Column<DataTableFeatures<TData>, TData, unknown>): CSSProperties | undefined {
  const { size, minSize, maxSize } = column.columnDef
  if (size === undefined && minSize === undefined && maxSize === undefined) return undefined
  return {
    width: size !== undefined ? column.getSize() : undefined,
    minWidth: minSize,
    maxWidth: maxSize,
  }
}

function alignClass<TData>(meta: DataTableColumnMeta<TData> | undefined) {
  if (meta?.align === 'right') return 'data-table__cell--align-right'
  if (meta?.align === 'center') return 'data-table__cell--align-center'
  return undefined
}

/** Human label for a column: filter label, else a string header, else the id. */
function columnLabel<TData extends RowData>(column: Column<DataTableFeatures<TData>, TData, unknown>) {
  const header = column.columnDef.header
  return column.columnDef.meta?.filter?.label ?? (typeof header === 'string' ? header : column.id)
}

function SortIcon({ direction }: { direction: false | 'asc' | 'desc' }) {
  return (
    <svg viewBox="0 0 12 16" className="data-table__sort-icon" data-direction={direction || 'none'} aria-hidden="true">
      <path d="M6 2 10 6H2Z" className="data-table__sort-icon-up" />
      <path d="M6 14 2 10h8Z" className="data-table__sort-icon-down" />
    </svg>
  )
}

const sameJson = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b)

/**
 * One slice of state that is controlled when `controlled` is defined and
 * internal otherwise. `onChange` fires only for real changes, so clearing an
 * already-empty filter doesn't trigger a request. The setter returns whether
 * the value changed.
 */
function useControllableState<T>(controlled: T | undefined, initial: T, onChange?: (value: T) => void) {
  const [internal, setInternal] = useState(initial)
  const value = controlled !== undefined ? controlled : internal
  const setValue = useCallback(
    (updater: Updater<T>) => {
      const next = typeof updater === 'function' ? (updater as (previous: T) => T)(value) : updater
      if (sameJson(next, value)) return false
      if (controlled === undefined) setInternal(next)
      onChange?.(next)
      return true
    },
    [controlled, onChange, value],
  )
  return [value, setValue] as const
}

const NO_SORTING: DataTableSorting = []
const NO_FILTERS: DataTableColumnFilter[] = []
const NO_IDS: string[] = []
const NO_VISIBILITY: ColumnVisibilityState = {}
const NO_SIZING: ColumnSizingState = {}
const RESIZE_MIN = 60
const RESIZE_MAX = 800
const RESIZE_STEP = 10

function ChevronDown() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" width="14" height="14" aria-hidden="true">
      <path d="m5 7.5 5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export const SELECT_COLUMN_ID = '__select'
export const ACTIONS_COLUMN_ID = '__actions'
export const DUPLICATE_ACTION_ID = '__duplicate'
export const EDIT_ACTION_ID = '__edit'

function PencilIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" width="16" height="16" aria-hidden="true">
      <path d="M13.5 3.5a2.1 2.1 0 0 1 3 3L7 16l-4 1 1-4Z" strokeLinejoin="round" />
    </svg>
  )
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16" aria-hidden="true">
      <path d="m4.5 10.5 3.5 3.5 7.5-8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" width="16" height="16" aria-hidden="true">
      <path d="m5.5 5.5 9 9m0-9-9 9" strokeLinecap="round" />
    </svg>
  )
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14" aria-hidden="true">
      <path d="M10 4v12M4 10h12" strokeLinecap="round" />
    </svg>
  )
}

/** The row being edited inline: `row` is null for a new row. */
interface EditSession<TData> {
  key: number
  row: TData | null
  rowId: string | null
  raw: RawDraft
  errors: Partial<Record<string, string>>
  formError: string | null
  saving: boolean
  returnFocus: HTMLElement | null
}

function CopyIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" width="16" height="16" aria-hidden="true">
      <rect x="7" y="7" width="10" height="10" rx="2" />
      <path d="M13 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2" />
    </svg>
  )
}

type Notice = { tone: 'info' | 'success' | 'error'; text: string }

function errorText(caught: unknown) {
  return caught instanceof Error && caught.message ? caught.message : 'Something went wrong.'
}

/** Row checkbox; gets its accessible label from the table context. */
function SelectRowCheckbox({
  row,
  rowId,
  checked,
  disabled,
  onToggle,
}: {
  row: unknown
  rowId: string
  checked: boolean
  disabled: boolean
  onToggle: (event: unknown) => void
}) {
  const { getRowLabel } = useDataTableContext()
  return (
    <DataTableCheckbox
      checked={checked}
      disabled={disabled}
      label={`Select ${getRowLabel(row, rowId)}`}
      onChange={onToggle}
    />
  )
}

/** Default dialog text, overridable per action. */
function confirmText<TArg>(
  config: boolean | DataTableConfirmConfig<TArg>,
  target: TArg,
  label: string,
  danger: boolean,
  defaultMessage: string,
) {
  const custom = typeof config === 'object' ? config : {}
  const message = typeof custom.message === 'function' ? custom.message(target) : custom.message
  return {
    title: custom.title ?? `${label}?`,
    message: message ?? defaultMessage,
    confirmLabel: custom.confirmLabel ?? label,
    cancelLabel: custom.cancelLabel ?? 'Cancel',
    danger,
  }
}

/** Run an action without a dialog; failures are logged rather than lost. */
function runAndReport(run: () => void | Promise<void>) {
  try {
    const result = run()
    if (result instanceof Promise) result.catch((error: unknown) => console.error('DataTable action failed', error))
  } catch (error) {
    console.error('DataTable action failed', error)
  }
}

export function DataTable<TData extends RowData, TDraft extends object = Partial<TData>>({
  columns,
  data,
  getRowId,
  loading = false,
  loadingRowCount = 5,
  loadingLabel = 'Loading records',
  emptyMessage = 'No records found',
  noResultsMessage = 'No records match your search or filters.',
  caption,
  className,
  getRowClassName,
  maxHeight,
  onRowClick,
  mode = 'client',
  enableSorting = false,
  sorting: sortingProp,
  onSortingChange,
  enableGlobalSearch = false,
  searchPlaceholder = 'Search…',
  searchDebounceMs,
  globalFilter: globalFilterProp,
  onGlobalFilterChange,
  columnFilters: columnFiltersProp,
  onColumnFiltersChange,
  enablePagination = false,
  pageSize: pageSizeProp,
  pageSizeOptions = DEFAULT_PAGE_SIZE_OPTIONS,
  pagination: paginationProp,
  onPaginationChange,
  rowCount,
  pageCount: pageCountProp,
  enableRowSelection = false,
  selectedRowIds: selectedRowIdsProp,
  onSelectionChange,
  getRowLabel,
  rowActions: rowActionsProp,
  bulkActions,
  duplicate,
  editing,
  enableColumnVisibility = false,
  columnVisibility: columnVisibilityProp,
  onColumnVisibilityChange,
  enableColumnResizing = false,
  density = 'comfortable',
  error,
  onRetry,
  enableExport = false,
  exportOptions,
  preferences,
  initialState,
}: DataTableProps<TData, TDraft>) {
  const isServer = mode === 'server'
  const debounceMs = searchDebounceMs ?? (isServer ? 300 : 150)

  // ----- Saved preferences: synchronous storage applies before the first render -----

  const preferenceIds = useMemo(() => collectColumnIds(columns), [columns])
  const [preferenceLoad] = useState(() => {
    const none = { saved: null as DataTablePreferences | null, pending: null as PromiseLike<unknown> | null }
    if (!preferences) return none
    try {
      const result = preferences.storage.load(preferences.key)
      if (result && typeof (result as PromiseLike<unknown>).then === 'function') {
        return { ...none, pending: result as PromiseLike<unknown> }
      }
      return { ...none, saved: sanitizePreferences(result, { columnIds: preferenceIds, pageSizeOptions }) }
    } catch {
      return none
    }
  })
  const saved = preferenceLoad.saved

  const [sorting, setSortingState] = useControllableState(
    sortingProp,
    saved?.sorting ?? initialState?.sorting ?? NO_SORTING,
    onSortingChange,
  )
  const [globalFilter, setGlobalFilterState] = useControllableState(
    globalFilterProp,
    initialState?.globalFilter ?? '',
    onGlobalFilterChange,
  )
  const [columnFilters, setColumnFiltersState] = useControllableState(
    columnFiltersProp,
    initialState?.columnFilters ?? NO_FILTERS,
    onColumnFiltersChange,
  )
  const [pagination, setPagination] = useControllableState<DataTablePaginationState>(
    paginationProp,
    initialState?.pagination ?? { pageIndex: 0, pageSize: saved?.pageSize ?? pageSizeProp ?? pageSizeOptions[0] ?? 10 },
    onPaginationChange,
  )
  const [columnVisibility, setColumnVisibility] = useControllableState(
    columnVisibilityProp,
    saved?.columnVisibility ?? initialState?.columnVisibility ?? NO_VISIBILITY,
    onColumnVisibilityChange,
  )
  const [columnSizing, setColumnSizing] = useControllableState<ColumnSizingState>(
    undefined,
    saved?.columnSizing ?? initialState?.columnSizing ?? NO_SIZING,
  )

  // Any change to what is being listed starts again from the first page.
  // Both updates happen in the same event, so a server-mode parent re-renders
  // (and fetches) once with the combined state.
  const goToFirstPage = () => {
    if (enablePagination && pagination.pageIndex !== 0) setPagination({ ...pagination, pageIndex: 0 })
  }
  const setSorting = (updater: Updater<DataTableSorting>) => {
    if (setSortingState(updater)) goToFirstPage()
  }
  const setGlobalFilter = (updater: Updater<string>) => {
    if (setGlobalFilterState(updater)) goToFirstPage()
  }
  const setColumnFilters = (updater: Updater<DataTableColumnFilter[]>) => {
    if (setColumnFiltersState(updater)) goToFirstPage()
  }

  // ----- Duplicate: a built-in row action, placed before any danger actions -----

  const [duplicatingId, setDuplicatingId] = useState<string | null>(null)
  const duplicateEnabled = Boolean(duplicate) && duplicate?.enabled !== false

  // ----- Inline editing state (one row at a time) -----

  const [editSession, setEditSession] = useState<EditSession<TData> | null>(null)
  const isEditing = editSession !== null
  const canCreate = Boolean(editing?.onCreate)
  const canUpdate = Boolean(editing?.onUpdate)
  const editLabel = editing?.editLabel
  const canEditRow = editing?.canEdit
  const editTooltip = editing?.editTooltip

  const rowActions = useMemo(() => {
    let list = rowActionsProp
    if (canUpdate) {
      const editAction: DataTableRowAction<TData> = {
        id: EDIT_ACTION_ID,
        label: editLabel ?? 'Edit',
        icon: <PencilIcon />,
        tooltip: editTooltip,
        disabled: (row) => isEditing || (canEditRow ? !canEditRow(row) : false),
        onClick: () => {}, // handled by startEdit (needs the menu trigger for focus)
      }
      list = [editAction, ...(list ?? [])]
    }
    if (!duplicateEnabled || !duplicate) return list
    const action: DataTableRowAction<TData> = {
      id: DUPLICATE_ACTION_ID,
      label: duplicate.label ?? 'Duplicate',
      icon: duplicate.icon ?? <CopyIcon />,
      tooltip: duplicate.tooltip,
      visible: duplicate.visible,
      // Also disabled while this row's duplicate is being saved (no double submits).
      disabled: (row) => (duplicate.disabled?.(row) ?? false) || (duplicatingId !== null && getRowId(row, 0) === duplicatingId),
      onClick: () => {}, // handled by startDuplicate (needs the menu trigger for focus)
    }
    list = [...(list ?? [])]
    const firstDanger = list.findIndex((item) => item.variant === 'danger')
    list.splice(firstDanger === -1 ? list.length : firstDanger, 0, action)
    return list
  }, [canEditRow, canUpdate, duplicate, duplicateEnabled, duplicatingId, editLabel, editTooltip, getRowId, isEditing, rowActionsProp])

  // ----- Selection (stored as row ids, so it survives paging and filtering) -----

  const selectionEnabled = Boolean(enableRowSelection)
  const [storedSelectedIds, setSelectedIdsState] = useControllableState(
    selectedRowIdsProp,
    initialState?.selectedRowIds ?? NO_IDS,
  )
  // Client mode has every row, so ids whose rows left `data` (e.g. deleted)
  // are ignored here and dropped on the next selection change. Server mode
  // can't tell a deleted row from one on another page, so it keeps them.
  const dataIds = useMemo(
    () => (isServer || !selectionEnabled ? null : new Set(data.map((row, index) => getRowId(row, index)))),
    [data, getRowId, isServer, selectionEnabled],
  )
  const selectedIds = useMemo(
    () => (dataIds ? storedSelectedIds.filter((id) => dataIds.has(id)) : storedSelectedIds),
    [dataIds, storedSelectedIds],
  )
  // Records of selected rows the table has seen, for rows on pages that are
  // no longer loaded (server mode). Updated only when the selection changes.
  const [selectedRowCache, setSelectedRowCache] = useState<Map<string, TData>>(() => new Map())
  const rowSelection = useMemo<RowSelectionState>(
    () => Object.fromEntries(selectedIds.map((id) => [id, true])),
    [selectedIds],
  )

  /** Loaded records for `ids` (current data first, then the cache). */
  const resolveSelectedRows = (ids: string[], cache = selectedRowCache): TData[] => {
    const loaded = table.getCoreRowModel().rowsById
    const rows: TData[] = []
    for (const id of ids) {
      const record = loaded[id]?.original ?? cache.get(id)
      if (record !== undefined) rows.push(record)
    }
    return rows
  }

  const setSelectedIds = (ids: string[]) => {
    if (!setSelectedIdsState(ids)) return
    const loaded = table.getCoreRowModel().rowsById
    const nextCache = new Map<string, TData>()
    for (const id of ids) {
      const record = loaded[id]?.original ?? selectedRowCache.get(id)
      if (record !== undefined) nextCache.set(id, record)
    }
    setSelectedRowCache(nextCache)
    onSelectionChange?.(ids, resolveSelectedRows(ids, nextCache))
  }

  const onRowSelectionChange = (updater: Updater<RowSelectionState>) => {
    const next = typeof updater === 'function' ? updater(rowSelection) : updater
    setSelectedIds(Object.keys(next).filter((id) => next[id]))
  }

  // ----- Built-in columns: checkbox first, actions last -----

  const hasRowActions = (rowActions?.length ?? 0) > 0
  // The editing row puts its Save / Cancel buttons in the actions column.
  const hasActionsColumn = hasRowActions || canCreate
  const allColumns = useMemo(() => {
    if (!selectionEnabled && !hasActionsColumn) return columns
    const helper = createDataTableColumnHelper<TData>()
    const list: DataTableColumnDef<TData>[] = []
    if (selectionEnabled) {
      list.push(
        helper.display({
          id: SELECT_COLUMN_ID,
          size: 48,
          enableHiding: false,
          enableResizing: false,
          header: ({ table: instance }) => {
            const all = instance.getIsAllPageRowsSelected()
            return (
              <DataTableCheckbox
                checked={all}
                indeterminate={!all && instance.getIsSomePageRowsSelected()}
                disabled={!instance.getRowModel().rows.some((row) => row.getCanSelect())}
                label="Select all rows on this page"
                onChange={instance.getToggleAllPageRowsSelectedHandler()}
              />
            )
          },
          cell: ({ row }) => (
            <SelectRowCheckbox
              row={row.original}
              rowId={row.id}
              checked={row.getIsSelected()}
              disabled={!row.getCanSelect()}
              onToggle={row.getToggleSelectedHandler()}
            />
          ),
          meta: { align: 'center', headerClassName: 'data-table__select-cell', cellClassName: 'data-table__select-cell' },
        }),
      )
    }
    list.push(...columns)
    if (hasActionsColumn) {
      list.push(
        helper.display({
          id: ACTIONS_COLUMN_ID,
          size: canCreate || canUpdate ? 88 : 56,
          enableHiding: false,
          enableResizing: false,
          header: () => <span className="data-table__sr-only">Actions</span>,
          cell: ({ row }) => (hasRowActions ? <DataTableRowActions row={row.original} rowId={row.id} /> : null),
          meta: { align: 'right', headerClassName: 'data-table__actions-cell', cellClassName: 'data-table__actions-cell' },
        }),
      )
    }
    return list
  }, [columns, selectionEnabled, hasActionsColumn, hasRowActions, canCreate, canUpdate])

  const defaultColumn = useMemo(
    () => ({
      cell: DefaultCell<TData>,
      filterFn: dataTableColumnFilterFn,
      sortFn: dataTableSortFn,
      // The sizing feature gives every column size 150 by default. Without
      // resizing, clear that so only columns that configure a size get a width
      // and the rest size to their content. With resizing, every column needs a
      // width, so keep the default and add sensible limits.
      size: undefined,
      minSize: enableColumnResizing ? RESIZE_MIN : undefined,
      maxSize: enableColumnResizing ? RESIZE_MAX : undefined,
    }),
    [enableColumnResizing],
  )

  const table = useTable({
    features: getDataTableFeatures<TData>(),
    columns: allColumns,
    data,
    getRowId,
    defaultColumn,
    state: {
      sorting,
      globalFilter,
      columnFilters: columnFilters as ColumnFiltersState,
      pagination,
      rowSelection,
      columnVisibility,
      columnSizing,
    },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    onColumnFiltersChange: setColumnFilters as (updater: Updater<ColumnFiltersState>) => void,
    onPaginationChange: setPagination,
    onRowSelectionChange,
    onColumnVisibilityChange: setColumnVisibility,
    onColumnSizingChange: setColumnSizing,
    enableHiding: enableColumnVisibility,
    enableColumnResizing,
    columnResizeMode: 'onChange',
    enableRowSelection:
      typeof enableRowSelection === 'function' ? (row) => enableRowSelection(row.original) : enableRowSelection,
    // Server mode: data arrives already sorted/filtered/paged, so skip local processing.
    // Without pagination, manual mode also means "show every row".
    manualSorting: isServer,
    manualFiltering: isServer,
    manualPagination: isServer || !enablePagination,
    // Page resets are handled above, only for changes that alter the listing,
    // so e.g. a refetch or an added row doesn't jump back to page 1.
    autoResetPageIndex: false,
    rowCount: isServer ? rowCount : undefined,
    pageCount: isServer && rowCount === undefined ? pageCountProp : undefined,
    enableSorting,
    enableMultiSort: false,
    enableSortingRemoval: true, // asc → desc → unsorted
    sortDescFirst: false,
    globalFilterFn: dataTableGlobalFilterFn,
  })

  // When rows leave `data` (client mode), tell the parent once that their ids
  // were dropped, so its copy of the selection stays accurate. This syncs the
  // parent (an outside system), it doesn't feed React state back into itself.
  const hasStaleSelection = storedSelectedIds.length !== selectedIds.length
  useEffect(() => {
    if (!hasStaleSelection) return
    setSelectedIdsState(selectedIds)
    onSelectionChange?.(selectedIds, resolveSelectedRows(selectedIds))
    // Only when the stale state appears; the callbacks themselves may change every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasStaleSelection, selectedIds])

  const headerGroups = table.getHeaderGroups()
  const leafColumns = table.getAllLeafColumns()
  const visibleColumns = table.getVisibleLeafColumns()
  const rows = table.getRowModel().rows
  const columnCount = Math.max(visibleColumns.length, 1)
  const isFiltering = globalFilter !== '' || columnFilters.length > 0

  // ----- Preferences: async load, debounced save, reset -----

  const applyPreferences = (prefs: DataTablePreferences) => {
    // Only slices the table manages itself; a parent that controls a slice owns it.
    if (prefs.columnVisibility && columnVisibilityProp === undefined) setColumnVisibility(prefs.columnVisibility)
    if (prefs.columnSizing) setColumnSizing(prefs.columnSizing)
    if (prefs.pageSize && paginationProp === undefined) setPagination({ pageIndex: 0, pageSize: prefs.pageSize })
    if (prefs.sorting && sortingProp === undefined) setSortingState(prefs.sorting)
  }

  const [preferencesReady, setPreferencesReady] = useState(() => !preferenceLoad.pending)
  useEffect(() => {
    const pending = preferenceLoad.pending
    if (!pending) return
    let cancelled = false
    pending.then(
      (raw) => {
        if (cancelled) return
        const prefs = sanitizePreferences(raw, { columnIds: preferenceIds, pageSizeOptions })
        if (prefs) applyPreferences(prefs)
        setPreferencesReady(true)
      },
      () => {
        if (!cancelled) setPreferencesReady(true)
      },
    )
    return () => {
      cancelled = true
    }
    // Load once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preferenceLoad])

  const preferenceSnapshot = JSON.stringify({
    version: 1,
    ...(columnVisibilityProp === undefined ? { columnVisibility } : {}),
    columnSizing,
    ...(paginationProp === undefined && enablePagination ? { pageSize: pagination.pageSize } : {}),
    ...(sortingProp === undefined ? { sorting } : {}),
  })
  const lastSavedSnapshot = useRef(preferenceSnapshot)
  useEffect(() => {
    if (!preferences || !preferencesReady || preferenceSnapshot === lastSavedSnapshot.current) return
    const timer = setTimeout(() => {
      lastSavedSnapshot.current = preferenceSnapshot
      Promise.resolve(preferences.storage.save(preferences.key, JSON.parse(preferenceSnapshot) as DataTablePreferences)).catch(
        (caught: unknown) => console.warn('DataTable: could not save preferences', caught),
      )
    }, 300)
    return () => clearTimeout(timer)
  }, [preferences, preferencesReady, preferenceSnapshot])

  /** Back to the default columns, widths, page size and sort (also overwrites saved preferences). */
  const resetLayout = () => {
    setColumnVisibility(initialState?.columnVisibility ?? NO_VISIBILITY)
    setColumnSizing(initialState?.columnSizing ?? NO_SIZING)
    if (paginationProp === undefined) setPagination({ pageIndex: 0, pageSize: pageSizeProp ?? pageSizeOptions[0] ?? 10 })
    if (sortingProp === undefined) setSortingState(initialState?.sorting ?? NO_SORTING)
  }

  // ----- Column widths -----

  const columnStyle = (column: Column<DataTableFeatures<TData>, TData, unknown>): CSSProperties | undefined =>
    enableColumnResizing ? { width: column.getSize() } : sizeStyle(column)

  const resizeColumnBy = (column: Column<DataTableFeatures<TData>, TData, unknown>, delta: number) => {
    const min = column.columnDef.minSize ?? RESIZE_MIN
    const max = column.columnDef.maxSize ?? RESIZE_MAX
    const next = Math.min(Math.max(column.getSize() + delta, min), max)
    setColumnSizing((old) => ({ ...old, [column.id]: next }))
  }
  const isResizing = Boolean(table.state.columnResizing?.isResizingColumn)

  // ----- Pagination numbers -----

  const totalRows = isServer ? (rowCount ?? null) : table.getPrePaginatedRowModel().rows.length
  const knownPageCount = getPageCount(totalRows, pagination.pageSize, isServer ? pageCountProp : undefined)
  const pageSummary = getPageSummary({
    pageIndex: pagination.pageIndex,
    pageSize: pagination.pageSize,
    pageRowCount: rows.length,
    totalRows,
    pageCount: knownPageCount,
  })

  // If the listing shrank (rows deleted, smaller server total), the current page
  // may no longer exist: move to the last one. Skipped while loading, when the
  // count may be stale.
  const safePageIndex = clampPageIndex(pagination.pageIndex, loading ? null : knownPageCount)
  useLayoutEffect(() => {
    if (enablePagination && safePageIndex !== pagination.pageIndex) {
      setPagination({ ...pagination, pageIndex: safePageIndex })
    }
  }, [enablePagination, safePageIndex, pagination, setPagination])

  // ----- Actions and confirmation -----

  const [confirmState, setConfirmState] = useState<{ key: number; request: ConfirmRequest } | null>(null)
  const [rootElement, setRootElement] = useState<HTMLDivElement | null>(null)
  const openConfirm = (request: ConfirmRequest) =>
    setConfirmState((previous) => ({ key: (previous?.key ?? 0) + 1, request }))

  const runRowAction = (action: DataTableRowAction<TData>, row: TData, trigger: HTMLElement | null) => {
    if (action.disabled?.(row)) return
    if (action.id === DUPLICATE_ACTION_ID) {
      startDuplicate(row, trigger)
      return
    }
    if (action.id === EDIT_ACTION_ID) {
      startEdit(row, trigger)
      return
    }
    const run = () => action.onClick(row)
    if (action.requiresConfirmation) {
      const danger = action.variant === 'danger'
      openConfirm({
        ...confirmText(action.requiresConfirmation, row, action.label, danger, danger ? 'This cannot be undone.' : 'Do you want to continue?'),
        run,
        returnFocus: trigger,
      })
      return
    }
    trigger?.focus()
    runAndReport(run)
  }

  // ----- Duplication workflow -----

  const [notice, setNotice] = useState<Notice | null>(null)
  const [duplicateState, setDuplicateState] = useState<{ key: number; request: DuplicateRequest<TData, TDraft> } | null>(
    null,
  )

  // Success messages clear themselves; errors stay until dismissed.
  useEffect(() => {
    if (notice?.tone !== 'success') return
    const timer = setTimeout(() => setNotice(null), 6000)
    return () => clearTimeout(timer)
  }, [notice])

  const rowLabelOf = (row: TData) => (getRowLabel ? getRowLabel(row) : getRowId(row, 0))
  const announceDuplicated = (draft: TDraft, original: TData) =>
    setNotice({
      tone: 'success',
      text: duplicate?.successMessage?.(draft, original) ?? `Created a copy of ${rowLabelOf(original)}.`,
    })

  /** copy → exclude fields → transform. The original row is never modified. */
  const buildDuplicateDraft = (row: TData): TDraft => {
    const copy = createDuplicatePayload(row, duplicate?.excludeFields ?? [])
    return duplicate?.transform ? duplicate.transform(copy, row) : (copy as TDraft)
  }

  function startDuplicate(row: TData, trigger: HTMLElement | null) {
    if (!duplicate) return
    let draft: TDraft
    try {
      draft = buildDuplicateDraft(row)
    } catch (caught) {
      setNotice({ tone: 'error', text: `Could not prepare a copy of ${rowLabelOf(row)}: ${errorText(caught)}` })
      return
    }

    if (duplicate.editable) {
      setDuplicateState((previous) => ({
        key: (previous?.key ?? 0) + 1,
        request: { original: row, draft, rowLabel: rowLabelOf(row), returnFocus: trigger },
      }))
      return
    }

    const save = async () => {
      await duplicate.onDuplicate(draft, row)
      announceDuplicated(draft, row)
    }
    if (duplicate.requiresConfirmation) {
      openConfirm({
        ...confirmText(
          duplicate.requiresConfirmation,
          row,
          duplicate.label ?? 'Duplicate',
          false,
          `A copy of ${rowLabelOf(row)} will be created.`,
        ),
        run: save,
        returnFocus: trigger,
      })
      return
    }

    // Direct duplication: show progress in the notice, block repeats for this row.
    const rowId = getRowId(row, 0)
    trigger?.focus()
    setDuplicatingId(rowId)
    setNotice({ tone: 'info', text: `Creating a copy of ${rowLabelOf(row)}…` })
    Promise.resolve()
      .then(save)
      .catch((caught: unknown) =>
        setNotice({ tone: 'error', text: `Could not duplicate ${rowLabelOf(row)}: ${errorText(caught)}` }),
      )
      .finally(() => setDuplicatingId(null))
  }

  // ----- Inline editing workflow -----

  const editIdPrefix = useId()
  const editorSpecs: EditorSpec<TData>[] = leafColumns.flatMap((column) => {
    const editor = column.columnDef.meta?.editor
    if (!editor) return []
    return [
      {
        columnId: column.id,
        field: editor.field ?? column.id,
        label: editor.label ?? columnLabel(column),
        editor,
        visible: column.getIsVisible(),
        getColumnValue: (row: TData) => (column.accessorFn ? column.accessorFn(row, 0) : undefined),
      },
    ]
  })
  const specByColumn = new Map(editorSpecs.map((spec) => [spec.columnId, spec]))

  const focusLater = (find: () => HTMLElement | null | undefined) => {
    setTimeout(() => {
      const element = find()
      if (element?.isConnected) element.focus()
    }, 0)
  }

  const openEditor = (row: TData | null, trigger: HTMLElement | null) => {
    if (editSession) return
    setEditSession({
      key: Date.now(),
      row,
      rowId: row === null ? null : getRowId(row, 0),
      raw: initialRawDraft(editorSpecs, row),
      errors: {},
      formError: null,
      saving: false,
      returnFocus: trigger,
    })
  }
  const startCreate = (trigger: HTMLElement | null) => openEditor(null, trigger)
  function startEdit(row: TData, trigger: HTMLElement | null) {
    openEditor(row, trigger)
  }

  const closeEditor = (session: EditSession<TData>) => {
    setEditSession(null)
    // Back to what opened the editor: the Add button, or the row's menu button
    // (re-created when the row leaves edit mode, so look it up again). Else the table.
    focusLater(() => {
      if (session.returnFocus?.isConnected) return session.returnFocus
      const rowTrigger =
        session.rowId !== null
          ? rootElement?.querySelector<HTMLElement>(
              `[data-row-id="${CSS.escape(session.rowId)}"] .data-table__actions-trigger`,
            )
          : null
      return rowTrigger ?? rootElement?.querySelector<HTMLElement>('.data-table__scroll')
    })
  }

  const setEditValue = (field: string, value: RawValue) =>
    setEditSession((current) =>
      current ? { ...current, raw: { ...current.raw, [field]: value }, errors: { ...current.errors, [field]: undefined } } : current,
    )

  const focusFirstInvalid = () =>
    focusLater(() => rootElement?.querySelector<HTMLElement>('.data-table__row--editing [aria-invalid="true"]'))

  const saveEdit = async () => {
    const session = editSession
    if (!session || session.saving || !editing) return
    const { values, errors } = parseDraft(editorSpecs, session.raw, session.row, editing.validate)

    if (Object.values(errors).some(Boolean)) {
      const hidden = hiddenFieldErrors(editorSpecs, errors)
      setEditSession({
        ...session,
        errors,
        formError:
          hidden.length > 0 ? `Fix the highlighted fields. In hidden columns: ${hidden.join('; ')}` : 'Fix the highlighted fields.',
      })
      focusFirstInvalid()
      return
    }

    let run: () => void | Promise<unknown>
    let successText: string
    const editedRow = session.row
    if (editedRow === null) {
      const onCreate = editing.onCreate
      if (!onCreate) return
      run = () => onCreate(values)
      successText = editing.createSuccessMessage?.(values) ?? 'Row added.'
    } else {
      const onUpdate = editing.onUpdate
      if (!onUpdate) return
      const before = parseDraft(editorSpecs, initialRawDraft(editorSpecs, editedRow), editedRow).values
      const changes = changedValues(before, values)
      if (Object.keys(changes).length === 0) {
        closeEditor(session) // nothing changed: nothing to save
        return
      }
      run = () => onUpdate(editedRow, changes, values)
      successText = editing.updateSuccessMessage?.(editedRow, values) ?? 'Changes saved.'
    }

    setEditSession({ ...session, errors: {}, formError: null, saving: true })
    try {
      await run()
      closeEditor(session)
      setNotice({ tone: 'success', text: successText })
    } catch (caught) {
      const fieldErrors = caught instanceof DataTableEditError ? caught.fieldErrors : {}
      setEditSession((current) =>
        current?.key === session.key ? { ...current, saving: false, errors: fieldErrors, formError: errorText(caught) } : current,
      )
      if (Object.values(fieldErrors).some(Boolean)) focusFirstInvalid()
    }
  }

  const cancelEdit = () => {
    if (editSession && !editSession.saving) closeEditor(editSession)
  }

  const firstEditorField = editSession
    ? visibleColumns
        .map((column) => specByColumn.get(column.id))
        .find((spec) => spec !== undefined && isEditorActive(spec, editSession.row))?.field
    : undefined

  /** The control for an editable cell of the editing row, or null if the column isn't edited there. */
  const renderEditorCell = (columnId: string, session: EditSession<TData>) => {
    const spec = specByColumn.get(columnId)
    if (!spec || !isEditorActive(spec, session.row)) return null
    return (
      <DataTableCellEditor
        spec={spec}
        row={session.row}
        value={session.raw[spec.field] ?? ''}
        error={session.errors[spec.field]}
        saving={session.saving}
        autoFocus={spec.field === firstEditorField}
        id={`${editIdPrefix}-${session.key}-${spec.field}`}
        onChange={(value) => setEditValue(spec.field, value)}
        onSave={() => void saveEdit()}
        onCancel={cancelEdit}
      />
    )
  }

  const renderEditActions = (session: EditSession<TData>) => {
    const name = session.row === null ? 'new row' : rowLabelOf(session.row)
    return (
      <div className="data-table__edit-actions">
        <button
          type="button"
          className="data-table__icon-button data-table__edit-save"
          aria-label={`Save ${name}`}
          title="Save (Enter)"
          aria-busy={session.saving || undefined}
          disabled={session.saving}
          onClick={() => void saveEdit()}
        >
          {session.saving ? <span className="data-table__edit-spinner" aria-hidden="true" /> : <CheckIcon />}
        </button>
        <button
          type="button"
          className="data-table__icon-button"
          aria-label={`Cancel editing ${name}`}
          title="Cancel (Esc)"
          disabled={session.saving}
          onClick={cancelEdit}
        >
          <CloseIcon />
        </button>
      </div>
    )
  }

  /** Message under the editing row (validation summary or save error). */
  const renderEditMessage = (session: EditSession<TData>) =>
    session.formError ? (
      <tr className="data-table__edit-message-row">
        <td colSpan={columnCount} className="data-table__edit-message" role="alert">
          {session.formError}
        </td>
      </tr>
    ) : null

  const isCreatingRow = editSession !== null && editSession.row === null
  const newRow =
    editSession && editSession.row === null ? (
      <>
        <tr className="data-table__row data-table__row--editing" data-new-row="true">
          {visibleColumns.map((column) => (
            <td
              key={column.id}
              style={columnStyle(column)}
              className={cn(
                'data-table__cell',
                alignClass(column.columnDef.meta),
                column.id === ACTIONS_COLUMN_ID && 'data-table__actions-cell',
              )}
            >
              {column.id === ACTIONS_COLUMN_ID ? renderEditActions(editSession) : renderEditorCell(column.id, editSession)}
            </td>
          ))}
        </tr>
        {renderEditMessage(editSession)}
      </>
    ) : null
  const editingRowId = editSession && editSession.row !== null ? editSession.rowId : null

  const currentSelection = (): DataTableSelection<TData> => ({ ids: selectedIds, rows: resolveSelectedRows(selectedIds) })

  const runBulkAction = (action: DataTableBulkAction<TData>, trigger: HTMLElement) => {
    const selection = currentSelection()
    if (action.disabled?.(selection)) return
    const run = () => action.onClick(selection, { clearSelection: () => setSelectedIds([]) })
    if (action.requiresConfirmation) {
      const count = selection.ids.length
      openConfirm({
        ...confirmText(
          action.requiresConfirmation,
          selection,
          action.label,
          action.variant === 'danger',
          `This applies to ${count} selected ${count === 1 ? 'row' : 'rows'}.`,
        ),
        run,
        returnFocus: trigger,
      })
      return
    }
    runAndReport(run)
  }

  // ----- Export -----

  const exportColumns = visibleColumns.filter(
    (column) =>
      column.id !== SELECT_COLUMN_ID &&
      column.id !== ACTIONS_COLUMN_ID &&
      column.columnDef.meta?.exportable !== false &&
      (column.accessorFn !== undefined || column.columnDef.meta?.exportValue !== undefined),
  )
  const exportHeader = (column: (typeof exportColumns)[number]) => column.columnDef.meta?.exportHeader ?? columnLabel(column)

  const buildCsv = (records: TData[]) =>
    toCsv(
      exportColumns.map(exportHeader),
      records.map((record, index) =>
        exportColumns.map((column) => {
          const value = column.accessorFn ? column.accessorFn(record, index) : undefined
          const exportValue = column.columnDef.meta?.exportValue
          return exportValue ? exportValue({ value, row: record }) : defaultExportValue(value)
        }),
      ),
    )

  const exportRecords = (records: TData[], scope: string, note?: string) => {
    if (records.length === 0) {
      setNotice({ tone: 'error', text: 'There are no rows to export.' })
      return
    }
    const fileName = exportFileName(exportOptions?.fileName ?? 'export', scope)
    downloadCsv(buildCsv(records), fileName)
    const count = `${records.length} ${records.length === 1 ? 'row' : 'rows'}`
    setNotice({ tone: 'success', text: `Exported ${count} to ${fileName}.${note ? ` ${note}` : ''}` })
  }

  const exportItems: DataTableMenuItem[] = []
  if (enableExport) {
    if (isServer || enablePagination) {
      exportItems.push({
        id: 'page',
        label: `Current page (${rows.length})`,
        disabled: rows.length === 0,
        onSelect: () => exportRecords(rows.map((row) => row.original), 'page'),
      })
    }
    if (selectionEnabled) {
      const selection = currentSelection()
      const missing = selection.ids.length - selection.rows.length
      exportItems.push({
        id: 'selected',
        label:
          missing > 0
            ? `Selected rows (${selection.rows.length} of ${selection.ids.length} loaded)`
            : `Selected rows (${selection.ids.length})`,
        disabled: selection.rows.length === 0,
        onSelect: () =>
          exportRecords(
            selection.rows,
            'selected',
            missing > 0 ? `${missing} selected rows on pages that aren't loaded were not included.` : undefined,
          ),
      })
    }
    if (!isServer) {
      // Client mode has every row: export the full filtered + sorted result.
      const all = table.getPrePaginatedRowModel().rows
      exportItems.push({
        id: 'all',
        label: isFiltering ? `All filtered rows (${all.length})` : `All rows (${all.length})`,
        disabled: all.length === 0,
        onSelect: () => exportRecords(all.map((row) => row.original), isFiltering ? 'filtered' : 'all'),
      })
    } else if (exportOptions?.onExportAll) {
      // Server mode only has the current page, so the parent exports everything.
      const onExportAll = exportOptions.onExportAll
      exportItems.push({
        id: 'all',
        label: `All matching rows${rowCount !== undefined ? ` (${rowCount})` : ''}`,
        onSelect: () => {
          setNotice({ tone: 'info', text: 'Preparing the export…' })
          Promise.resolve()
            .then(() =>
              onExportAll({
                sorting,
                globalFilter,
                columnFilters,
                columns: exportColumns.map((column) => ({ id: column.id, header: exportHeader(column) })),
              }),
            )
            .then(
              () => setNotice({ tone: 'success', text: 'Export finished.' }),
              (caught: unknown) => setNotice({ tone: 'error', text: `Export failed: ${errorText(caught)}` }),
            )
        },
      })
    }
  }

  // ----- Columns panel -----

  const columnsPanel = enableColumnVisibility
    ? {
        columns: leafColumns
          .filter((column) => column.id !== SELECT_COLUMN_ID && column.id !== ACTIONS_COLUMN_ID)
          .map((column) => ({
            id: column.id,
            label: columnLabel(column),
            visible: column.getIsVisible(),
            canHide: column.getCanHide(),
          })),
        onToggle: (id: string, visible: boolean) => table.getColumn(id)?.toggleVisibility(visible),
        onShowAll: () => setColumnVisibility(NO_VISIBILITY),
        onReset: resetLayout,
      }
    : undefined

  const contextValue: DataTableContextValue = {
    getRowLabel: (row, rowId) => (getRowLabel ? getRowLabel(row as TData) : rowId),
    rowActions: (rowActions ?? []) as unknown as DataTableContextValue['rowActions'],
    runRowAction: runRowAction as unknown as DataTableContextValue['runRowAction'],
    portalContainer: rootElement,
  }
  const visibleSelectedCount = selectionEnabled ? rows.filter((row) => row.getIsSelected()).length : 0
  const showBulkBar = selectionEnabled && selectedIds.length > 0

  const hasError = Boolean(error) && !loading
  const showSkeleton = loading && rows.length === 0
  const showErrorRow = hasError && rows.length === 0
  const hasNoResults = !loading && !hasError && rows.length === 0 && (isServer ? isFiltering : data.length > 0)
  const showEmpty = !loading && !hasError && rows.length === 0 && !hasNoResults
  const isRefreshing = loading && rows.length > 0

  // ----- Toolbar wiring -----

  const filterColumns = leafColumns.filter((column) => column.columnDef.meta?.filter?.enabled && column.getCanFilter())
  const filterValues = new Map(columnFilters.map((filter) => [filter.id, filter.value]))
  const toolbarFilters: ToolbarFilter[] = filterColumns.map((column) => ({
    id: column.id,
    label: columnLabel(column),
    config: column.columnDef.meta!.filter!,
    value: filterValues.get(column.id),
    onChange: (value: DataTableFilterValue | undefined) => column.setFilterValue(value),
  }))
  const activeSort = sorting[0]
  const sortedColumn = activeSort ? leafColumns.find((column) => column.id === activeSort.id) : undefined
  const clearAll = () => {
    setGlobalFilter('')
    setColumnFilters([])
  }
  const showToolbar = enableGlobalSearch || toolbarFilters.length > 0 || enableColumnVisibility || enableExport || canCreate

  const scrollStyle =
    maxHeight !== undefined
      ? ({ '--data-table-max-height': typeof maxHeight === 'number' ? `${maxHeight}px` : maxHeight } as CSSProperties)
      : undefined

  function handleRowKeyDown(event: KeyboardEvent<HTMLTableRowElement>, row: TData) {
    if (event.target !== event.currentTarget) return // a control inside the row has focus
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onRowClick?.(row)
    }
  }

  return (
    <DataTableContext.Provider value={contextValue}>
    <div
      ref={setRootElement}
      data-density={density}
      className={cn(
        'data-table',
        isRefreshing && 'data-table--refreshing',
        enableColumnResizing && 'data-table--resizable',
        isResizing && 'data-table--resizing',
        className,
      )}
    >
      <div role="status" aria-live="polite" className="data-table__sr-only">
        {loading ? loadingLabel : ''}
      </div>

      {showBulkBar && (
        <DataTableBulkBar
          selectedCount={selectedIds.length}
          visibleSelectedCount={visibleSelectedCount}
          actions={bulkActions ?? []}
          getSelection={currentSelection}
          onAction={runBulkAction}
          onClear={() => setSelectedIds([])}
        />
      )}

      {notice && (
        <div className="data-table__notice" data-tone={notice.tone} role={notice.tone === 'error' ? 'alert' : 'status'}>
          <span>{notice.text}</span>
          <button type="button" className="data-table__icon-button" aria-label="Dismiss message" onClick={() => setNotice(null)}>
            ×
          </button>
        </div>
      )}

      {hasError && rows.length > 0 && (
        <div className="data-table__notice" data-tone="error" role="alert">
          <span>{error}</span>
          {onRetry && (
            <button type="button" className="data-table__link-button" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      )}

      {showToolbar && (
        <DataTableToolbar
          search={
            enableGlobalSearch ? { value: globalFilter, placeholder: searchPlaceholder, onChange: setGlobalFilter } : undefined
          }
          debounceMs={debounceMs}
          filters={toolbarFilters}
          activeFilterCount={columnFilters.length}
          sort={
            activeSort && sortedColumn
              ? { label: columnLabel(sortedColumn), desc: activeSort.desc, onClear: () => setSorting([]) }
              : null
          }
          resultCount={isServer ? null : { shown: rows.length, total: data.length }}
          onClearFilters={() => setColumnFilters([])}
          onClearAll={clearAll}
          columnsPanel={columnsPanel}
          addButton={
            canCreate ? (
              <button
                type="button"
                className="data-table__button data-table__button--primary"
                disabled={isEditing}
                title={isEditing ? 'Save or cancel the row being edited first' : undefined}
                onClick={(event) => startCreate(event.currentTarget)}
              >
                <PlusIcon /> {editing?.addLabel ?? 'Add row'}
              </button>
            ) : undefined
          }
          exportMenu={
            enableExport ? (
              <DataTableMenu
                items={exportItems}
                portalContainer={rootElement}
                triggerClassName="data-table__button"
                triggerContent={
                  <>
                    Export <ChevronDown />
                  </>
                }
              />
            ) : undefined
          }
        />
      )}

      <div className="data-table__scroll-wrap">
        {isRefreshing && <div className="data-table__progress" aria-hidden="true" />}
        <div className="data-table__scroll" style={scrollStyle} role="region" aria-label={caption ?? 'Table'} tabIndex={0}>
          <table
            className="data-table__table"
            aria-busy={loading || undefined}
            style={enableColumnResizing ? { width: table.getTotalSize() } : undefined}
          >
            {caption && <caption className="data-table__sr-only">{caption}</caption>}

            <thead className="data-table__head">
              {headerGroups.map((headerGroup) => (
                <tr key={headerGroup.id}>
                  {headerGroup.headers.map((header) => {
                    const meta = header.column.columnDef.meta
                    const canSort = !header.isPlaceholder && header.column.getCanSort()
                    const direction = header.column.getIsSorted()
                    return (
                      <th
                        key={header.id}
                        scope="col"
                        colSpan={header.colSpan > 1 ? header.colSpan : undefined}
                        style={columnStyle(header.column)}
                        aria-sort={
                          canSort ? (direction === 'asc' ? 'ascending' : direction === 'desc' ? 'descending' : 'none') : undefined
                        }
                        className={cn('data-table__header-cell', alignClass(meta), meta?.headerClassName)}
                      >
                        {header.isPlaceholder ? null : canSort ? (
                          <button
                            type="button"
                            className="data-table__sort-button"
                            onClick={header.column.getToggleSortingHandler()}
                          >
                            <span>
                              <FlexRender header={header} />
                            </span>
                            <SortIcon direction={direction} />
                          </button>
                        ) : (
                          <FlexRender header={header} />
                        )}
                        {enableColumnResizing && !header.isPlaceholder && header.column.getCanResize() && (
                          <div
                            role="separator"
                            aria-orientation="vertical"
                            aria-label={`Resize ${columnLabel(header.column)} column`}
                            aria-valuenow={header.column.getSize()}
                            aria-valuemin={header.column.columnDef.minSize ?? RESIZE_MIN}
                            aria-valuemax={header.column.columnDef.maxSize ?? RESIZE_MAX}
                            tabIndex={0}
                            title="Drag to resize, double-click to reset"
                            className={cn(
                              'data-table__resizer',
                              header.column.getIsResizing() && 'data-table__resizer--active',
                            )}
                            onMouseDown={header.getResizeHandler()}
                            onTouchStart={header.getResizeHandler()}
                            onDoubleClick={() => header.column.resetSize()}
                            onClick={(event) => event.stopPropagation()}
                            onKeyDown={(event) => {
                              const step = event.shiftKey ? RESIZE_STEP * 5 : RESIZE_STEP
                              if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                                event.preventDefault()
                                resizeColumnBy(header.column, event.key === 'ArrowLeft' ? -step : step)
                              } else if (event.key === 'Home') {
                                event.preventDefault()
                                header.column.resetSize()
                              }
                            }}
                          />
                        )}
                      </th>
                    )
                  })}
                </tr>
              ))}
            </thead>

            <tbody className="data-table__body">
              {showSkeleton &&
                Array.from({ length: loadingRowCount }, (_, index) => (
                  <tr key={`skeleton-${index}`} className="data-table__row" aria-hidden="true">
                    {visibleColumns.map((column) => (
                      <td key={column.id} className="data-table__cell" style={columnStyle(column)}>
                        <span className="data-table__skeleton" />
                      </td>
                    ))}
                  </tr>
                ))}

              {showErrorRow && (
                <tr>
                  <td colSpan={columnCount} className="data-table__empty data-table__error" role="alert">
                    <p>{error}</p>
                    {onRetry && (
                      <button type="button" className="data-table__button data-table__empty-action" onClick={onRetry}>
                        Try again
                      </button>
                    )}
                  </td>
                </tr>
              )}

              {editing?.newRowPosition !== 'bottom' && newRow}

              {showEmpty && !isCreatingRow && (
                <tr>
                  <td colSpan={columnCount} className="data-table__empty">
                    {emptyMessage}
                  </td>
                </tr>
              )}

              {hasNoResults && !isCreatingRow && (
                <tr>
                  <td colSpan={columnCount} className="data-table__empty">
                    <p>{noResultsMessage}</p>
                    {isFiltering && (
                      <button type="button" className="data-table__button data-table__empty-action" onClick={clearAll}>
                        Clear search and filters
                      </button>
                    )}
                  </td>
                </tr>
              )}

              {rows.map((row) => {
                const session = editSession && row.id === editingRowId ? editSession : null
                const clickable = Boolean(onRowClick) && !session
                return (
                  <Fragment key={row.id}>
                    <tr
                      data-row-id={row.id}
                      data-selected={row.getIsSelected() || undefined}
                      className={cn(
                        'data-table__row',
                        clickable && 'data-table__row--clickable',
                        row.getIsSelected() && 'data-table__row--selected',
                        session && 'data-table__row--editing',
                        getRowClassName?.(row.original),
                      )}
                      tabIndex={clickable ? 0 : undefined}
                      onClick={
                        clickable
                          ? (event) => {
                              if (!isInteractiveTarget(event)) onRowClick?.(row.original)
                            }
                          : undefined
                      }
                      onKeyDown={clickable ? (event) => handleRowKeyDown(event, row.original) : undefined}
                    >
                      {row.getVisibleCells().map((cell) => {
                        const meta = cell.column.columnDef.meta
                        const context = { value: cell.getValue(), row: row.original }
                        const editorCell = session ? renderEditorCell(cell.column.id, session) : null
                        return (
                          <td
                            key={cell.id}
                            style={columnStyle(cell.column)}
                            className={cn(
                              'data-table__cell',
                              meta?.wrap ? 'data-table__cell--wrap' : undefined,
                              alignClass(meta),
                              !editorCell && resolveCellClassName(meta, context),
                            )}
                          >
                            {session && cell.column.id === ACTIONS_COLUMN_ID
                              ? renderEditActions(session)
                              : (editorCell ?? renderCell(cell, context))}
                          </td>
                        )
                      })}
                    </tr>
                    {session && renderEditMessage(session)}
                  </Fragment>
                )
              })}

              {editing?.newRowPosition === 'bottom' && newRow}
            </tbody>
          </table>
        </div>
      </div>

      {enablePagination && (
        <DataTablePagination
          summary={pageSummary}
          pageIndex={pagination.pageIndex}
          pageSize={pagination.pageSize}
          pageSizeOptions={withCurrentPageSize(pageSizeOptions, pagination.pageSize)}
          onPageIndexChange={(pageIndex) =>
            setPagination({ ...pagination, pageIndex: clampPageIndex(pageIndex, knownPageCount) })
          }
          // A new page size changes which rows are on each page, so start from page 1.
          onPageSizeChange={(pageSize) => setPagination({ pageIndex: 0, pageSize })}
        />
      )}

      {duplicateState && duplicate && (
        <DataTableDuplicateDialog
          key={duplicateState.key}
          request={duplicateState.request}
          config={duplicate}
          container={rootElement}
          onClose={() => setDuplicateState(null)}
          onSaved={(draft) => {
            announceDuplicated(draft, duplicateState.request.original)
            setDuplicateState(null)
          }}
        />
      )}

      {confirmState && (
        <DataTableConfirmDialog
          key={confirmState.key}
          request={confirmState.request}
          container={rootElement}
          onClose={() => setConfirmState(null)}
        />
      )}
    </div>
    </DataTableContext.Provider>
  )
}
