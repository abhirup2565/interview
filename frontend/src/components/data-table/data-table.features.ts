import {
  columnFilteringFeature,
  columnResizingFeature,
  columnSizingFeature,
  columnVisibilityFeature,
  createColumnHelper,
  createFilteredRowModel,
  createPaginatedRowModel,
  createSortedRowModel,
  globalFilteringFeature,
  metaHelper,
  rowPaginationFeature,
  rowSelectionFeature,
  rowSortingFeature,
  tableFeatures,
  type RowData,
  type SortingState,
} from '@tanstack/react-table'

import {
  compareForSort,
  isFilterValueEmpty,
  matchesFilter,
  matchesSearch,
  normalizeSearch,
} from '@/components/data-table/data-table.filters'
import type { DataTableColumnMeta, DataTableFilterValue } from '@/components/data-table/data-table.types'

/**
 * TanStack Table v9 features used by DataTable. Row models run in this
 * order in client mode: core → filtered (search + column filters) → sorted
 * → paginated. Server mode sets the matching manual* flags, which skip these
 * stages. Row selection is plain id state on top of these.
 */
const features = tableFeatures({
  columnSizingFeature,
  columnResizingFeature,
  columnVisibilityFeature,
  columnFilteringFeature,
  globalFilteringFeature,
  rowSortingFeature,
  rowPaginationFeature,
  rowSelectionFeature,
  filteredRowModel: createFilteredRowModel(),
  sortedRowModel: createSortedRowModel(),
  paginatedRowModel: createPaginatedRowModel(),
  columnMeta: metaHelper<DataTableColumnMeta>(),
})

/**
 * The feature registry typed for one row type. v9 types `meta` per registry,
 * so this makes `meta` callbacks (badge, tooltip, format, cellClassName)
 * receive `row: TData` instead of `unknown`.
 */
export type DataTableFeatures<TData = unknown> = Omit<typeof features, 'columnMeta'> & {
  columnMeta: DataTableColumnMeta<TData>
}

/** The shared registry, typed for `TData`. Same object at runtime for every table. */
export function getDataTableFeatures<TData extends RowData>(): DataTableFeatures<TData> {
  // `columnMeta` is type-only (metaHelper returns a phantom), so only the type changes.
  return features as unknown as DataTableFeatures<TData>
}

/**
 * Column helper for DataTable columns.
 *
 * @example
 * const helper = createDataTableColumnHelper<Invoice>()
 * const columns = helper.columns([helper.accessor('number', { header: 'Number' })])
 */
export function createDataTableColumnHelper<TData extends RowData>() {
  return createColumnHelper<DataTableFeatures<TData>, TData>()
}

// ---------- Row functions used as column / table defaults ----------

// Minimal row shape these functions need; TanStack rows satisfy it.
interface RowLike {
  getValue: (columnId: string) => unknown
  table: { atoms: { sorting: { get: () => SortingState } } }
}

/** Column filter for `meta.filter` controls. The filter value says which kind it is. */
export function dataTableColumnFilterFn(row: RowLike, columnId: string, filterValue: DataTableFilterValue) {
  return matchesFilter(row.getValue(columnId), filterValue)
}
dataTableColumnFilterFn.autoRemove = isFilterValueEmpty

/** Global search: case-insensitive "contains" on each searchable column's raw value. */
export function dataTableGlobalFilterFn(row: RowLike, columnId: string, query: string) {
  return matchesSearch(row.getValue(columnId), query)
}
dataTableGlobalFilterFn.autoRemove = (query: unknown) => normalizeSearch(query) === ''

/** Sorts numbers, dates and text by type, with blank values last in both directions. */
export function dataTableSortFn(rowA: RowLike, rowB: RowLike, columnId: string) {
  const entry = rowA.table.atoms.sorting.get().find((sort) => sort.id === columnId)
  return compareForSort(rowA.getValue(columnId), rowB.getValue(columnId), entry?.desc ?? false)
}
