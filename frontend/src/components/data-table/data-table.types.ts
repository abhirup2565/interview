import type {
  ColumnDef,
  ColumnSizingState,
  ColumnVisibilityState,
  PaginationState,
  RowData,
  SortingState,
} from '@tanstack/react-table'
import type { ReactNode } from 'react'

import type { ExportCell } from '@/components/data-table/data-table.export'
import type { DataTableFeatures } from '@/components/data-table/data-table.features'
import type { DataTablePreferencesConfig } from '@/components/data-table/data-table.preferences'

// ---------- Cell rendering ----------

/** What badge, tooltip, format and class-name callbacks receive. */
export interface DataTableCellContext<TData> {
  /** The cell's raw value (from the column accessor). */
  value: unknown
  /** The whole row record. */
  row: TData
}

export type DataTableBadgeVariant = 'success' | 'warning' | 'danger' | 'info' | 'default'

export interface DataTableBadgeConfig<TData> {
  enabled: boolean
  /**
   * Variant, or a callback that picks one from the value/row. Unknown or
   * missing results fall back to 'default'. The column owns the mapping.
   */
  variant?: DataTableBadgeVariant | ((context: DataTableCellContext<TData>) => DataTableBadgeVariant | null | undefined)
  /**
   * Text inside the badge. Without it the badge shows the cell's normal
   * content (formatted value or custom renderer output).
   */
  label?: (context: DataTableCellContext<TData>) => ReactNode
}

export interface DataTableTooltipConfig<TData> {
  enabled: boolean
  /**
   * Static content or a callback. Without it the tooltip shows the value as
   * text. Nothing is shown when the result is null, undefined, false or blank.
   */
  content?: ReactNode | ((context: DataTableCellContext<TData>) => ReactNode)
}

interface NumberFormatOptions {
  /** BCP 47 locale, e.g. 'en-IN'. Defaults to the browser's locale. */
  locale?: string
  minimumFractionDigits?: number
  maximumFractionDigits?: number
}

export type DataTableFormat<TData> =
  | (NumberFormatOptions & {
      type: 'currency'
      /** ISO 4217 code, or a callback for per-row currencies. Without a code the number is shown plainly. */
      currency: string | ((context: DataTableCellContext<TData>) => string | null | undefined)
      currencyDisplay?: 'symbol' | 'narrowSymbol' | 'code' | 'name'
    })
  | (NumberFormatOptions & {
      type: 'number'
      /** Short form, e.g. 1.2K / 12L depending on locale. */
      compact?: boolean
    })
  | (NumberFormatOptions & {
      type: 'percent'
      /** 'fraction' (default): 0.25 → 25%. 'whole': 25 → 25%. */
      scale?: 'fraction' | 'whole'
    })
  | {
      type: 'date'
      locale?: string
      dateStyle?: 'full' | 'long' | 'medium' | 'short'
      timeStyle?: 'full' | 'long' | 'medium' | 'short'
      /**
       * IANA time zone. Date-only strings ("2026-03-01") are calendar dates and
       * are always shown in UTC so they never shift a day; full timestamps use
       * this zone or the browser's.
       */
      timeZone?: string
    }
  | {
      type: 'custom'
      format: (context: DataTableCellContext<TData>) => ReactNode
    }

// ---------- Filtering ----------

/** How a column's filter control looks and matches. Set it in `meta.filter`. */
export type DataTableFilterConfig =
  | {
      enabled: boolean
      type: 'text'
      /** Label for the control. Defaults to the column header. */
      label?: string
      placeholder?: string
      /** 'contains' (default) or 'exact'. Both ignore case. */
      match?: 'contains' | 'exact'
    }
  | {
      enabled: boolean
      type: 'select'
      label?: string
      /** Options to choose from. The parent prepares them; nothing is hardcoded in the table. */
      options: ReadonlyArray<{ label: string; value: string }>
      /** Label of the "no filter" option. Default "All". */
      allLabel?: string
    }
  | {
      enabled: boolean
      type: 'number'
      label?: string
      min?: number
      max?: number
      step?: number
    }
  | {
      enabled: boolean
      type: 'dateRange'
      label?: string
      /** Earliest / latest selectable date, YYYY-MM-DD. */
      min?: string
      max?: string
    }

export type DataTableNumberOperator = 'eq' | 'gt' | 'lt' | 'between'

/**
 * A column filter's value in table state. Plain, serializable objects, so a
 * server-mode parent can turn them into API query parameters.
 *
 * Dates are calendar dates (YYYY-MM-DD), both ends inclusive. Row values that
 * are date-only strings are compared as written; timestamps are compared by
 * their date in the browser's time zone.
 */
export type DataTableFilterValue =
  | { type: 'text'; value: string; match: 'contains' | 'exact' }
  | { type: 'select'; value: string }
  | { type: 'number'; operator: DataTableNumberOperator; value?: number; min?: number; max?: number }
  | { type: 'dateRange'; from?: string; to?: string }

export interface DataTableColumnFilter {
  /** Column id. */
  id: string
  value: DataTableFilterValue
}

export type DataTableSorting = SortingState

/** Zero-based `pageIndex` and the number of rows per page. */
export type DataTablePagination = PaginationState

// ---------- Selection and actions ----------

/**
 * The current selection. `ids` covers every selected row, including rows on
 * other pages; `rows` holds only the records the table has loaded (in server
 * mode, rows selected on pages that aren't loaded right now are only in `ids`).
 * Use `ids` for server-side operations.
 */
export interface DataTableSelection<TData> {
  ids: string[]
  rows: TData[]
}

/** Text for the confirmation dialog. Every field has a sensible default. */
export interface DataTableConfirmConfig<TArg> {
  title?: string
  message?: ReactNode | ((target: TArg) => ReactNode)
  confirmLabel?: string
  cancelLabel?: string
}

/**
 * An action in a row's menu. The page supplies the behavior; DataTable only
 * shows it. `visible`/`disabled` are display rules, not authorization: the
 * backend must still check permissions and business rules.
 */
export interface DataTableRowAction<TData> {
  id: string
  label: string
  icon?: ReactNode
  /** Short hint shown on hover, fixed or per row (return undefined for none). */
  tooltip?: string | ((row: TData) => string | undefined)
  /** 'danger' styles the item (and its confirm button) as destructive. */
  variant?: 'default' | 'danger'
  /** Hide the action for some rows. Default: always visible. */
  visible?: (row: TData) => boolean
  /** Show but disable the action for some rows. */
  disabled?: (row: TData) => boolean
  /** Ask before running. `true` uses default wording; an object customizes it. */
  requiresConfirmation?: boolean | DataTableConfirmConfig<TData>
  /**
   * Runs the action. May return a promise: when confirmation is on, the dialog
   * stays open with a spinner until it settles and shows the error if it fails.
   */
  onClick: (row: TData) => void | Promise<void>
}

export interface DataTableBulkActionHelpers {
  /** Clear the table's selection (e.g. after deleting the selected rows). */
  clearSelection: () => void
}

/** An action on all selected rows, shown in the bar that appears while rows are selected. */
export interface DataTableBulkAction<TData> {
  id: string
  label: string
  icon?: ReactNode
  variant?: 'default' | 'danger'
  disabled?: (selection: DataTableSelection<TData>) => boolean
  requiresConfirmation?: boolean | DataTableConfirmConfig<DataTableSelection<TData>>
  onClick: (selection: DataTableSelection<TData>, helpers: DataTableBulkActionHelpers) => void | Promise<void>
}

// ---------- Duplication ----------

/** Top-level field names are checked; nested 'a.b' paths are accepted as strings. */
export type DataTableFieldPath<TData> = (keyof TData & string) | `${string}.${string}`

/** What the page's editor receives in the duplicate dialog. */
export interface DataTableDuplicateEditorProps<TData, TDraft> {
  draft: TDraft
  /** Replace the draft (keep updates immutable: return new objects/arrays). */
  setDraft: (next: TDraft | ((current: TDraft) => TDraft)) => void
  /** Set one top-level field (also clears that field's error). */
  setField: <K extends keyof TDraft>(field: K, value: TDraft[K]) => void
  /** Field errors from `validate`, keyed by field name. */
  errors: Partial<Record<string, string>>
  /** True while saving; inputs should be read-only. */
  saving: boolean
  original: TData
}

/**
 * Duplicating a row. The table runs the workflow (copy, exclude, transform,
 * optional review dialog, validation, saving state, errors, success message);
 * the page decides what is copied and saves the result in `onDuplicate`.
 *
 * Order: deep copy → `excludeFields` removed → `transform(copy, original)`.
 * `transform` runs after exclusions and its result is authoritative: it is
 * exactly what the dialog edits and what `onDuplicate` receives.
 *
 * Nothing here is a security boundary: the backend must re-check permissions,
 * required fields, unique values and workflow rules.
 */
export interface DataTableDuplicateConfig<TData, TDraft = Partial<TData>> {
  /** Default true. */
  enabled?: boolean
  /** Menu label. Default "Duplicate". */
  label?: string
  icon?: ReactNode
  /** Hint on the menu item, fixed or per row (e.g. why it's disabled). */
  tooltip?: string | ((row: TData) => string | undefined)
  /** Hide the menu item for some rows. */
  visible?: (row: TData) => boolean
  /** Show but disable the menu item for some rows (e.g. posted invoices). */
  disabled?: (row: TData) => boolean

  /** Fields never copied: ids, timestamps, audit fields, workflow state… (see data-table.duplicate.ts). */
  excludeFields?: readonly DataTableFieldPath<TData>[]
  /** Turn the copy into the create payload: reset fields, set defaults, rename… */
  transform?: (copy: Partial<TData>, original: TData) => TDraft

  /** Show the copy in a dialog for review/editing before saving. Requires `renderEditor`. */
  editable?: boolean
  /** The editing form, rendered by the page (DataTableTextField / DataTableSelectField help). */
  renderEditor?: (props: DataTableDuplicateEditorProps<TData, TDraft>) => ReactNode
  /** Return field errors (keyed by field name); an empty object means valid. */
  validate?: (draft: TDraft, original: TData) => Partial<Record<string, string>>
  /** Without editing: ask for confirmation first. */
  requiresConfirmation?: boolean | DataTableConfirmConfig<TData>

  /**
   * Save the duplicate. Client mode: add it to your data with a new id
   * (see `createTemporaryId`, `insertRow`). Server mode: call your API, then
   * refresh the data and use the id the server returns. Throw (or reject) to
   * show an error; the dialog stays open so the user can retry.
   */
  onDuplicate: (draft: TDraft, original: TData) => void | Promise<void>

  /** Dialog title. Default "Duplicate record". */
  title?: string
  /** Save button label. Default "Create copy". */
  confirmLabel?: string
  /** Announced after success. Default "Created a copy of {row label}." */
  successMessage?: (draft: TDraft, original: TData) => string
}

// ---------- Inline editing ----------

/** Values of an editing row, keyed by each editor's `field`. */
export type DataTableDraft = Record<string, unknown>

export interface DataTableEditorOption {
  label: string
  value: string | number | boolean
}

export type DataTableEditorType = 'text' | 'number' | 'select' | 'checkbox' | 'email' | 'password' | 'date'

/**
 * Makes a column editable in the inline editing row. The table renders the
 * control, checks the rules below and hands parsed values to `editing.onCreate`
 * / `editing.onUpdate`. These checks help the user; the backend must still
 * validate everything.
 *
 * Parsed values: text-like types → trimmed string (password is not trimmed),
 * number → number, select → the option's `value`, checkbox → boolean, and an
 * empty text/number/select → null.
 */
export interface DataTableEditorConfig<TData> {
  type: DataTableEditorType
  /** Key in the draft and in the values passed to onCreate/onUpdate. Default: the column id. */
  field?: string
  /** Label used in messages and for screen readers. Default: the column label. */
  label?: string
  /** Value to start from when editing an existing row. Default: the column's value. */
  getValue?: (row: TData) => unknown
  /** Starting value in a new row. Default: empty (unchecked for checkboxes). */
  defaultValue?: unknown
  required?: boolean
  placeholder?: string
  /** Choices for 'select', fixed or computed (e.g. from loaded reference data). */
  options?: ReadonlyArray<DataTableEditorOption> | ((row: TData | null) => ReadonlyArray<DataTableEditorOption>)
  /** Number limits. */
  min?: number
  max?: number
  step?: number
  /** Text length limits. */
  minLength?: number
  maxLength?: number
  /** Shown in the new row. Default true. */
  creatable?: boolean
  /** Editable on existing rows. Default true. False shows the normal cell while editing. */
  editable?: boolean | ((row: TData) => boolean)
  /** Extra check on the parsed value; return a message to block saving. */
  validate?: (value: unknown, values: DataTableDraft, row: TData | null) => string | null | undefined
}

/**
 * Inline editing. With `onCreate`, the toolbar gets an "Add" button that opens
 * a blank row at the top of the table; with `onUpdate`, each row gets an
 * "Edit" action that turns its editable cells into inputs. Enter saves,
 * Escape cancels. One row is edited at a time.
 *
 * Throw (or reject) from onCreate/onUpdate to keep the row open and show the
 * error; throw a `DataTableEditError` with `fieldErrors` to mark fields.
 */
export interface DataTableEditingConfig<TData> {
  /** Save a new row. Receives the parsed values of every creatable editor. */
  onCreate?: (values: DataTableDraft) => void | Promise<unknown>
  /**
   * Save an edited row. `changes` holds only fields that changed; when nothing
   * changed the row just closes without calling this.
   */
  onUpdate?: (row: TData, changes: DataTableDraft, values: DataTableDraft) => void | Promise<unknown>
  /** Allow editing only some rows (others get a disabled Edit action). */
  canEdit?: (row: TData) => boolean
  /** Hint on a disabled Edit action. */
  editTooltip?: (row: TData) => string | undefined
  /** Whole-row checks after the per-field ones. Return errors keyed by field. */
  validate?: (values: DataTableDraft, row: TData | null) => Partial<Record<string, string>>
  /** Toolbar button text. Default "Add row". */
  addLabel?: string
  /** Row action text. Default "Edit". */
  editLabel?: string
  /** Where the new row appears. Default 'top'. */
  newRowPosition?: 'top' | 'bottom'
  /** Announced after saving. Defaults: "Row added." / "Changes saved." */
  createSuccessMessage?: (values: DataTableDraft) => string
  updateSuccessMessage?: (row: TData, values: DataTableDraft) => string
}

// ---------- Column meta ----------

/** Optional per-column settings, read through `columnDef.meta`. */
export interface DataTableColumnMeta<TData = unknown> {
  /** Horizontal alignment of header and cells. Use 'right' for amounts. Default 'left'. */
  align?: 'left' | 'center' | 'right'
  /** Let long text wrap onto several lines instead of staying on one line. */
  wrap?: boolean
  /** Extra class names for this column's header cell. */
  headerClassName?: string
  /**
   * Extra class names for this column's body cells, static or per cell.
   * Only class names are accepted (no inline styles), so cell values can't
   * inject CSS. See `dataTableCellClass` for theme-aware built-ins.
   */
  cellClassName?: string | ((context: DataTableCellContext<TData>) => string | null | undefined | false)
  /** Formatting for columns without a custom `cell` renderer. */
  format?: DataTableFormat<TData>
  /** Show the cell inside a badge. */
  badge?: DataTableBadgeConfig<TData>
  /** Show a tooltip on hover and keyboard focus. */
  tooltip?: DataTableTooltipConfig<TData>
  /** A filter control for this column (shown in the toolbar's filter panel). */
  filter?: DataTableFilterConfig
  /** Include this column in exports. Default true for columns with a value. */
  exportable?: boolean
  /** Header in exported files. Defaults to the column label. */
  exportHeader?: string
  /** Value written to exported files. Default: the raw value (Dates as ISO text). */
  exportValue?: (context: DataTableCellContext<TData>) => ExportCell
  /** Make the column editable inline (see `editing` on DataTable). */
  editor?: DataTableEditorConfig<TData>
}

// ---------- Export ----------

/** What a server-mode parent receives to export every matching row itself. */
export interface DataTableExportRequest {
  sorting: DataTableSorting
  globalFilter: string
  columnFilters: DataTableColumnFilter[]
  /** Visible, exportable columns in display order. */
  columns: { id: string; header: string }[]
}

export interface DataTableExportOptions {
  /** Base file name, e.g. "purchase-orders". Default "export". */
  fileName?: string
  /**
   * Export every row matching the current search/filters. Required for that
   * option in server mode (the table only has the current page); typically
   * calls a backend export endpoint, which also enforces access rules.
   */
  onExportAll?: (request: DataTableExportRequest) => void | Promise<void>
}

export type DataTableDensity = 'compact' | 'comfortable' | 'spacious'

// ---------- Columns and props ----------

/**
 * Column definition accepted by DataTable. Build columns with
 * `createDataTableColumnHelper<TRow>()` so value types are inferred per column.
 */
// Columns in one array have different value types, so the value slot is `any`
// (the same type TanStack's own `columnHelper.columns()` returns).
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type DataTableColumnDef<TData extends RowData> = ColumnDef<DataTableFeatures<TData>, TData, any>

export interface DataTableProps<TData extends RowData, TDraft extends object = Partial<TData>> {
  /** Column definitions. Keep the array stable (module scope or useMemo). */
  columns: DataTableColumnDef<TData>[]
  /** Rows to show. Keep the array stable between renders that don't change it. */
  data: TData[]
  /**
   * Stable, unique id for each row. Used as the React key and for selection,
   * so never use the array index. Define it outside the component (or memoize it).
   */
  getRowId: (row: TData, index: number) => string

  /** Show the loading state. With no rows: skeleton rows. With rows: a progress bar over the current rows. */
  loading?: boolean
  /** Number of skeleton rows shown while loading with no data. Default 5. */
  loadingRowCount?: number
  /** Text announced to screen readers while loading. Default "Loading records". */
  loadingLabel?: string
  /** Shown when there are no rows and the table is not loading. Default "No records found". */
  emptyMessage?: ReactNode

  /** Accessible name for the table (rendered as a visually hidden caption). */
  caption?: string
  /** Class names for the outer wrapper. */
  className?: string
  /** Extra class names per row, e.g. to highlight a row. */
  getRowClassName?: (row: TData) => string | undefined
  /** Max height of the scroll area (number = px). Needed for the sticky header to stick. */
  maxHeight?: number | string

  /**
   * Called when a row is clicked, or activated with Enter/Space while focused.
   * Clicks on links, buttons, inputs and elements marked `data-row-click-ignore`
   * inside the row are ignored.
   */
  onRowClick?: (row: TData) => void

  // ----- Data mode -----

  /**
   * 'client' (default): the table sorts and filters `data` itself.
   * 'server': `data` is already sorted/filtered by the server; the table only
   * reports state changes (use the callbacks below to fetch).
   */
  mode?: 'client' | 'server'

  // ----- Sorting -----

  /** Let users sort by clicking headers. Columns opt out with `enableSorting: false`. Default false. */
  enableSorting?: boolean
  /** Controlled sorting state. Leave undefined to let the table manage it. */
  sorting?: DataTableSorting
  /** Called with the new sorting state. */
  onSortingChange?: (sorting: DataTableSorting) => void

  // ----- Global search -----

  /** Show the search box. Columns opt out with `enableGlobalFilter: false`. Default false. */
  enableGlobalSearch?: boolean
  searchPlaceholder?: string
  /** Delay before a typed search is applied. Default 300 ms in server mode, 150 ms in client mode. */
  searchDebounceMs?: number
  /** Controlled search text (already trimmed). */
  globalFilter?: string
  /** Called with the settled (debounced, trimmed) search text. */
  onGlobalFilterChange?: (value: string) => void

  // ----- Column filters -----

  /** Controlled column filters. Filters come from columns with `meta.filter`. */
  columnFilters?: DataTableColumnFilter[]
  /** Called with the new column filters. Empty filters are removed, not reported as empty values. */
  onColumnFiltersChange?: (filters: DataTableColumnFilter[]) => void

  // ----- Pagination -----

  /** Split rows into pages with a footer for navigation. Default false. */
  enablePagination?: boolean
  /** Starting page size when pagination is not controlled. Default: first of `pageSizeOptions`. */
  pageSize?: number
  /** Choices in the "Rows per page" menu. Default [10, 25, 50, 100]. */
  pageSizeOptions?: number[]
  /** Controlled pagination state (zero-based pageIndex). */
  pagination?: DataTablePagination
  /**
   * Called with the new pagination. Also fires when the table moves back to
   * the first page because sorting, search, filters or page size changed, or
   * to the last page when the current one no longer exists.
   */
  onPaginationChange?: (pagination: DataTablePagination) => void
  /** Server mode: total number of rows matching the current search/filters. */
  rowCount?: number
  /** Server mode: number of pages, when the total row count is unknown. -1 = unknown. */
  pageCount?: number

  // ----- Row selection -----

  /**
   * Show a checkbox column. `true` makes every row selectable; a function
   * decides per row (unselectable rows get a disabled checkbox). Default false.
   */
  enableRowSelection?: boolean | ((row: TData) => boolean)
  /** Controlled selection, as row ids (from getRowId). */
  selectedRowIds?: string[]
  /**
   * Called with the selected ids and the loaded records among them. The ids
   * include rows on other pages and rows hidden by filters. In client mode,
   * ids of rows that are no longer in `data` are removed automatically.
   */
  onSelectionChange?: (selectedIds: string[], selectedRows: TData[]) => void
  /** Accessible name for a row, used in "Select …" and "Actions for …" labels. Default: the row id. */
  getRowLabel?: (row: TData) => string

  // ----- Actions -----

  /** Actions in a menu at the end of each row. */
  rowActions?: DataTableRowAction<TData>[]
  /** Actions on the selected rows, shown while at least one row is selected. */
  bulkActions?: DataTableBulkAction<TData>[]
  /** Adds a "Duplicate" item to each row's menu (before any danger actions). */
  duplicate?: DataTableDuplicateConfig<TData, TDraft>
  /** Inline editing: add new rows and edit existing ones in place (columns opt in with `meta.editor`). */
  editing?: DataTableEditingConfig<TData>

  // ----- Layout -----

  /** Let users show/hide columns. Columns opt out with `enableHiding: false`. Default false. */
  enableColumnVisibility?: boolean
  /** Controlled visibility: { columnId: false } hides a column. */
  columnVisibility?: ColumnVisibilityState
  onColumnVisibilityChange?: (visibility: ColumnVisibilityState) => void
  /**
   * Let users resize columns (drag the header edge, or focus it and use the
   * arrow keys). Columns opt out with `enableResizing: false`; limits come from
   * `minSize`/`maxSize` (default 60–800). Default false.
   */
  enableColumnResizing?: boolean
  /** Row spacing. Default 'comfortable'. */
  density?: DataTableDensity

  // ----- Errors -----

  /** Show an error (e.g. a failed fetch). With rows: a banner above them. Without: in the table body. */
  error?: ReactNode
  /** Adds a "Try again" button to the error. */
  onRetry?: () => void

  // ----- Export -----

  /** Show an Export menu (CSV). Default false. */
  enableExport?: boolean
  exportOptions?: DataTableExportOptions

  // ----- Saved preferences -----

  /**
   * Remember column visibility, widths, page size and sort (for slices the
   * table manages itself) using the given storage. Never stores row data.
   */
  preferences?: DataTablePreferencesConfig

  /** Starting state for slices that are not controlled. */
  initialState?: {
    sorting?: DataTableSorting
    globalFilter?: string
    columnFilters?: DataTableColumnFilter[]
    pagination?: DataTablePagination
    selectedRowIds?: string[]
    columnVisibility?: ColumnVisibilityState
    columnSizing?: ColumnSizingState
  }

  /** Shown when rows exist but none match the search/filters. */
  noResultsMessage?: ReactNode
}
