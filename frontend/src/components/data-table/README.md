# DataTable

A reusable, theme-aware table for React + TypeScript, built on
[TanStack Table v9](https://tanstack.com/table). It renders any row type from
column definitions and adds, all opt-in:

formatting · badges · tooltips · custom cells · sorting · global search ·
column filters · pagination · row selection · row actions · bulk actions ·
duplication · column visibility · column resizing · CSV export · saved
preferences · density · loading / empty / error states · client **or** server
data.

A live demo of every feature runs at **`/dev/data-table`** in development
(`npm run dev`; the route is not in production builds).

---

## Contents

1. [Installation](#installation)
2. [Architecture](#architecture)
3. [Quick start: a simple local table](#quick-start-a-simple-local-table)
4. [Columns](#columns)
5. [Badges, tooltips and formatting](#badges-tooltips-and-formatting)
6. [Sorting, search and filters](#sorting-search-and-filters)
7. [Pagination](#pagination)
8. [Selection, row actions and bulk actions](#selection-row-actions-and-bulk-actions)
9. [Duplication](#duplication)
10. [Inline editing: add and edit rows in place](#inline-editing-add-and-edit-rows-in-place)
11. [Client vs server mode](#client-vs-server-mode)
12. [Server-side example: purchase orders + FastAPI](#server-side-example-purchase-orders--fastapi)
13. [Layout: visibility, resizing, density](#layout-visibility-resizing-density)
14. [Export](#export)
15. [Saved preferences](#saved-preferences)
16. [Theming](#theming)
17. [Accessibility](#accessibility)
18. [Performance and virtual scrolling](#performance-and-virtual-scrolling)
19. [Props reference](#props-reference)
20. [Known limitations](#known-limitations)

---

## Installation

Dependencies (already in this project):

| Package | Why |
| --- | --- |
| `@tanstack/react-table` (v9) | headless table state and row models |
| `react`, `react-dom` (19) | rendering, portals for menus/dialogs/tooltips |
| `tailwindcss` (v4) | only for the theme colors the CSS variables point at |

No other runtime dependency: menus, dialogs, tooltips, CSV and debouncing are
small built-in pieces. Import everything from `@/components/data-table`.

## Architecture

```
components/data-table/
├── DataTable.tsx               the component: state, row models, rendering
├── data-table.types.ts         public props and types
├── data-table.features.ts      TanStack feature registry + column helper
├── data-table.css              styles; every color is a --data-table-* variable
├── index.ts                    public exports
├── data-table.format.ts        currency / number / percent / date formatting
├── data-table.filters.ts       search, column filters, sort comparison
├── data-table.pagination.ts    page arithmetic
├── data-table.duplicate.ts     safe copy, field exclusion, temp ids, insertRow
├── data-table.export.ts        CSV building and download
├── data-table.preferences.ts   preference storage adapters and sanitizing
├── data-table.constants.ts     theme classes, badge variants
├── data-table.context.ts       context for the built-in columns
├── DataTableToolbar.tsx        search, Filters, Columns, sort chip, Export
├── DataTableFilterControl.tsx  text / select / number / date-range filters
├── DataTablePagination.tsx     footer
├── DataTableMenu.tsx           shared accessible dropdown menu
├── DataTableRowActions.tsx     per-row ⋯ menu
├── DataTableBulkBar.tsx        selection bar
├── DataTableDialog.tsx         shared modal (focus trap, Escape, focus return)
├── DataTableConfirmDialog.tsx  confirmations
├── DataTableDuplicateDialog.tsx review-before-save for duplicates
├── DataTableFields.tsx         themed fields for dialog editors
├── DataTableBadge.tsx / DataTableTooltip.tsx / DataTableCheckbox.tsx
└── *.test.ts(x)                Vitest + Testing Library
```

Processing order in client mode: **core → global search + column filters →
sort → pagination → render**. Server mode turns those stages off and only
reports state changes.

Every piece of state (sorting, search, filters, pagination, selection, column
visibility) is **controlled** when you pass the prop and **managed by the
table** when you don't — never both.

## Quick start: a simple local table

```tsx
import { createDataTableColumnHelper, DataTable } from '@/components/data-table'

type Employee = { id: number; name: string; department: string; joined: string }

const helper = createDataTableColumnHelper<Employee>()

// Module scope (or useMemo): column arrays must be stable.
const columns = helper.columns([
  helper.accessor('name', { header: 'Name' }),
  helper.accessor('department', { header: 'Department' }),
  helper.accessor('joined', { header: 'Joined', meta: { format: { type: 'date', locale: 'en-IN' } } }),
])
const getRowId = (row: Employee) => String(row.id)

export function EmployeeTable({ employees }: { employees: Employee[] }) {
  return (
    <DataTable
      columns={columns}
      data={employees}
      getRowId={getRowId}
      caption="Employees"
      enableSorting
      enableGlobalSearch
      enablePagination
    />
  )
}
```

`getRowId` must return a stable unique id (never the array index): it is the
React key and the selection key.

## Columns

Columns are TanStack column definitions made with
`createDataTableColumnHelper<TRow>()`, which types `meta` callbacks with your
row type. Useful TanStack options: `header`, `cell`, `size`/`minSize`/`maxSize`,
`enableSorting`, `enableGlobalFilter`, `enableHiding`, `enableResizing`.

DataTable reads these `meta` fields:

| `meta` field | Purpose |
| --- | --- |
| `align` | `'left' \| 'center' \| 'right'` (use right for amounts) |
| `wrap` | let long text wrap |
| `headerClassName`, `cellClassName` | classes; `cellClassName` may be `({ value, row }) => string` |
| `format` | currency / number / percent / date / custom (columns without `cell`) |
| `badge`, `tooltip` | see below |
| `filter` | a filter control (see below) |
| `exportable`, `exportHeader`, `exportValue` | CSV export |

**Custom cells** are ordinary TanStack `cell` renderers returning any React
node. Use `<DataTableEmptyValue />` for a "no value" placeholder:

```tsx
helper.accessor('owner', {
  header: 'Owner',
  cell: (context) => (context.getValue() ? <UserChip name={context.getValue()!} /> : <DataTableEmptyValue />),
})
```

Columns without `cell` show the (formatted) value, and "—" for `null`,
`undefined`, blank text, invalid numbers/dates and objects.

**Rendering order of a cell:** raw value → custom `cell` (or default cell with
`format`) → `badge` wraps it → `tooltip` wraps that. A custom `cell` always
wins over `format`; a badge never discards custom content (use `badge.label`
to replace it explicitly).

## Badges, tooltips and formatting

```tsx
const STATUS = { Approved: 'success', Pending: 'warning', Rejected: 'danger', Submitted: 'info', Draft: 'default' } as const

helper.accessor('status', {
  header: 'Status',
  meta: {
    // The column owns the mapping; unknown values fall back to 'default'.
    badge: { enabled: true, variant: ({ value }) => STATUS[value as keyof typeof STATUS] },
    tooltip: { enabled: true, content: 'Current approval status' },
  },
}),
helper.accessor('reference', {
  header: 'Reference',
  meta: {
    tooltip: { enabled: true, content: ({ row }) => <>Raised by <b>{row.owner ?? 'nobody'}</b></> },
  },
}),
helper.accessor('amount', {
  header: 'Amount',
  meta: {
    align: 'right',
    format: { type: 'currency', currency: ({ row }) => row.currency, locale: 'en-IN' },
    cellClassName: ({ value }) => (Number(value) < 0 ? dataTableCellClass.negative : undefined),
  },
}),
```

- Badge variants: `success`, `warning`, `danger`, `info`, `default`.
- Tooltips open on hover and keyboard focus, close on Escape/blur/scroll, and
  are skipped when the content is empty.
- Formats: `currency` (code fixed or per row), `number` (optionally `compact`),
  `percent` (`scale: 'fraction' | 'whole'`), `date` (`dateStyle`, `timeStyle`,
  `timeZone`; `YYYY-MM-DD` strings are calendar dates and never shift a day),
  `custom`. Numeric strings (e.g. Python `Decimal` JSON) are accepted.
  The same functions are exported: `formatCurrency`, `formatDate`, …
- `dataTableCellClass`: `positive`, `negative`, `muted`, `strong`.

## Sorting, search and filters

```tsx
<DataTable enableSorting enableGlobalSearch searchPlaceholder="Search orders…" … />
```

- Header click cycles ascending → descending → unsorted. Numbers, dates and
  text sort by type; blank values stay last in both directions.
- Search is case-insensitive "contains" on the raw value of every column with
  an accessor (opt out per column with `enableGlobalFilter: false`), debounced
  (150 ms client, 300 ms server; `searchDebounceMs`).
- Column filters come from `meta.filter`:

```tsx
meta: { filter: { enabled: true, type: 'text', match: 'contains' } }
meta: { filter: { enabled: true, type: 'select', options: [{ label: 'Draft', value: 'Draft' }] } }
meta: { filter: { enabled: true, type: 'number' } }      // equals / greater / less / between
meta: { filter: { enabled: true, type: 'dateRange' } }   // inclusive, YYYY-MM-DD
```

Filter state values are plain JSON (`DataTableFilterValue`), e.g.
`{ id: 'amount', value: { type: 'number', operator: 'between', min: 1000 } }`.

## Pagination

```tsx
<DataTable enablePagination pageSize={25} pageSizeOptions={[10, 25, 50, 100]} … />
```

Footer: "Showing 26–50 of 156 records", rows-per-page, first/previous/next/last.
Changing sort, search, filters or page size returns to page 1 (in the same
render as the change, so a server parent fetches once). If the current page
stops existing (rows deleted, smaller total) the table moves to the last page.

## Selection, row actions and bulk actions

```tsx
const rowActions: DataTableRowAction<Order>[] = [
  { id: 'view', label: 'View', onClick: (row) => navigate(`/orders/${row.id}`) },
  { id: 'edit', label: 'Edit', visible: (row) => row.status === 'Draft', onClick: openEditor },
  {
    id: 'approve',
    label: 'Approve',
    disabled: (row) => row.amount > limit,
    tooltip: (row) => (row.amount > limit ? 'Needs a second approver' : undefined),
    onClick: approve,
  },
  {
    id: 'delete',
    label: 'Delete',
    variant: 'danger',
    requiresConfirmation: { title: 'Delete order?', message: (row) => `${row.number} will be removed.` },
    onClick: async (row) => { await api.delete(row.id) }, // a rejection is shown in the dialog
  },
]

const bulkActions: DataTableBulkAction<Order>[] = [
  { id: 'export', label: 'Export', onClick: ({ ids }) => api.export(ids) },
  {
    id: 'delete',
    label: 'Delete',
    variant: 'danger',
    requiresConfirmation: true,
    onClick: async ({ ids }, { clearSelection }) => { await api.deleteMany(ids); clearSelection() },
  },
]

<DataTable
  enableRowSelection={(row) => row.status !== 'Posted'}
  onSelectionChange={(ids, rows) => setSelected(ids)}
  getRowLabel={(row) => row.number}
  rowActions={rowActions}
  bulkActions={bulkActions}
  …
/>
```

- Select-all affects selectable rows on the **current page**; selections are
  kept across pages, sorting and filtering. The bar shows e.g.
  "3 selected (2 not on this page)".
- `visible`/`disabled` are display rules only — **the backend must enforce
  permissions and business rules**.
- Server mode: `ids` include rows on pages that aren't loaded; `rows` contain
  only records the table has seen. Use `ids` for server operations.

## Duplication

```tsx
<DataTable
  duplicate={{
    excludeFields: ['id', 'created_at', 'updated_at', 'approval_status', 'lines.id'],
    transform: (copy, original) => ({ ...copy, po_number: '', status: 'Draft' }),
    editable: true,
    renderEditor: ({ draft, setField, errors, saving }) => (
      <DataTableTextField label="PO number" required value={draft.po_number}
        onChange={(v) => setField('po_number', v)} error={errors.po_number} disabled={saving} />
    ),
    validate: (draft) => (draft.po_number ? {} : { po_number: 'Enter a PO number' }),
    onDuplicate: async (draft) => {
      await api.createPurchaseOrder(draft)             // server assigns id, validates again
      await queryClient.invalidateQueries({ queryKey: ['purchase-orders'] })
    },
    disabled: (row) => row.status === 'Posted',
    tooltip: (row) => (row.status === 'Posted' ? 'Posted orders cannot be duplicated' : undefined),
  }}
  …
/>
```

Order: deep copy → `excludeFields` removed (dot paths; arrays apply to every
element) → `transform(copy, original)` (authoritative). Dates/Maps/Sets are
copied, class instances are shared, the original is never modified. Client
mode: give the copy `createTemporaryId()` and add it with `insertRow(...)`.
Without `editable`, the copy is saved directly (or after
`requiresConfirmation`). Accounting/workflow rules belong to your feature and
backend — never copy approval history or posting state blindly.

## Inline editing: add and edit rows in place

Columns opt in with `meta.editor`; the table opts in with `editing`.

```tsx
const columns = helper.columns([
  helper.accessor('employee_id', {
    header: 'Employee ID',
    // Set once, when creating.
    meta: { editor: { type: 'text', required: true, maxLength: 50, editable: false } },
  }),
  helper.accessor('name', { header: 'Name', meta: { editor: { type: 'text', required: true } } }),
  helper.display({
    id: 'password',
    header: 'Password',
    cell: () => '••••••••',
    meta: { editor: { type: 'password', required: true, minLength: 8, editable: false } },
  }),
  helper.accessor('role_name', {
    header: 'Role',
    // Show the name, edit the id: `field` is the key sent to the API,
    // `getValue` reads the starting value from the row.
    meta: { editor: { type: 'select', field: 'role_id', required: true, options: roleOptions, getValue: (row) => row.role_id } },
  }),
  helper.accessor('is_active', { header: 'Active', meta: { editor: { type: 'checkbox', creatable: false } } }),
])

<DataTable
  columns={columns}
  editing={{
    addLabel: 'Add user',
    onCreate: (values) => withEditErrors(() => api.createUser(values)),
    onUpdate: (row, changes) => withEditErrors(() => api.updateUser(row.employee_id, changes)),
    validate: (values, row) => (isTaken(values.name, row) ? { name: 'Name already used' } : {}),
  }}
  …
/>
```

- **Add**: `onCreate` adds an "Add row" button to the toolbar. It opens a blank
  row at the top (`newRowPosition: 'bottom'` for the end) with each column's
  `defaultValue`, focusing the first input.
- **Edit**: `onUpdate` adds an "Edit" row action. Editable cells become inputs
  pre-filled from the row; other cells keep rendering normally. `onUpdate`
  gets only the fields that changed (`changes`), plus all values. With no
  changes the row just closes.
- **Keys and buttons**: Enter saves, Escape cancels, or use ✓ / ✕ in the
  actions column (pinned to the right edge). One row is edited at a time.
- **Editor types**: `text`, `number`, `select`, `checkbox`, `email`, `password`
  and `date`. Rules: `required`, `min`/`max`, `minLength`/`maxLength`, the
  email format, a per-field `validate(value, values, row)`, then the row-level
  `editing.validate(values, row)`. Errors show under each input, with
  `aria-invalid`, and focus moves to the first one.
- **Parsed values**: text is trimmed (passwords are not), numbers become
  numbers, selects return the option's `value` (so ids stay numbers), checkboxes
  return booleans, and empty fields become `null`.
- **Where an editor applies**: `creatable: false` keeps a column out of the new
  row (e.g. status); `editable: false` or `editable: (row) => …` keeps it out of
  edit mode (e.g. ids, passwords, your own account).
- **Server errors**: throw or reject to keep the row open with the message
  under it. Throw `new DataTableEditError(message, { field: 'error' })` to mark
  fields. The app's `withEditErrors` (`src/lib/api-errors.ts`) does this for
  the backend's 422 responses, whose field names match the editors' `field`s.

The browser-side checks are for convenience: the backend still validates
everything and checks permissions.

## Client vs server mode

| | `mode="client"` (default) | `mode="server"` |
| --- | --- | --- |
| `data` | every row | the current page only |
| sort / search / filter / page | done by the table | reported via `on…Change`; parent fetches |
| totals | computed | pass `rowCount` (or `pageCount`) |
| selection | ids of deleted rows dropped automatically | ids kept across pages |
| export "all" | built in | `exportOptions.onExportAll` |

In server mode, control `sorting`, `globalFilter`, `columnFilters` and
`pagination` in the parent and put them in the query key: TanStack Query then
dedupes requests and ignores stale responses.

## Server-side example: purchase orders + FastAPI

**Frontend**

```tsx
function PurchaseOrderTable() {
  const [sorting, setSorting] = useState<DataTableSorting>([])
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState<DataTableColumnFilter[]>([])
  const [pagination, setPagination] = useState<DataTablePagination>({ pageIndex: 0, pageSize: 25 })

  const query = useQuery({
    queryKey: ['purchase-orders', { sorting, search, filters, pagination }],
    queryFn: ({ signal }) => fetchPurchaseOrders({ sorting, search, filters, pagination }, signal),
    placeholderData: keepPreviousData,
  })

  return (
    <DataTable
      mode="server"
      columns={purchaseOrderColumns}
      data={query.data?.items ?? EMPTY}
      rowCount={query.data?.total}
      getRowId={(po) => String(po.id)}
      loading={query.isFetching}
      error={query.isError ? 'Could not load purchase orders.' : undefined}
      onRetry={() => query.refetch()}
      enableSorting sorting={sorting} onSortingChange={setSorting}
      enableGlobalSearch globalFilter={search} onGlobalFilterChange={setSearch}
      columnFilters={filters} onColumnFiltersChange={setFilters}
      enablePagination pagination={pagination} onPaginationChange={setPagination}
      enableExport exportOptions={{ fileName: 'purchase-orders', onExportAll: (req) => api.exportPurchaseOrders(req) }}
    />
  )
}

async function fetchPurchaseOrders(state, signal) {
  const params = new URLSearchParams({
    page: String(state.pagination.pageIndex + 1),          // API pages start at 1
    page_size: String(state.pagination.pageSize),
  })
  if (state.search) params.set('q', state.search)
  const sort = state.sorting[0]
  if (sort) params.set('sort', `${sort.desc ? '-' : ''}${sort.id}`)
  for (const { id, value } of state.filters) {
    if (value.type === 'select') params.set(id, value.value)
    if (value.type === 'dateRange') { if (value.from) params.set(`${id}_from`, value.from); if (value.to) params.set(`${id}_to`, value.to) }
  }
  // The backend's standard envelope: { status_code, message, data, total_records }
  const { data } = await http.get(`/purchase-orders?${params}`, { signal })
  return { items: data.data, total: data.total_records }
}
```

**Backend** (this project's `StandardAPIRouter` returns the envelope above;
`APIResult(total_records=…)` carries the full count for a page):

```python
@router.get("", response_model=list[PurchaseOrderOut],
            dependencies=[Depends(require_permission(ActionCode.READ, ResourceCode.PURCHASE_ORDER))])
def list_purchase_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    q: str | None = None,
    sort: str | None = Query(None, pattern=r"^-?(number|amount|created_at|status)$"),  # allow-list
    status: str | None = None,
    db: Session = Depends(get_db),
):
    query = select(PurchaseOrder)
    if q:
        query = query.where(PurchaseOrder.number.ilike(f"%{q}%") | PurchaseOrder.supplier.ilike(f"%{q}%"))
    if status:
        query = query.where(PurchaseOrder.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    if sort:
        column = getattr(PurchaseOrder, sort.lstrip("-"))
        query = query.order_by(column.desc() if sort.startswith("-") else column.asc())
    items = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return APIResult(data=items, total_records=total)
```

Validate `sort`/filter field names against an allow-list, enforce permissions
on every endpoint (including export and duplication), and keep page sizes
bounded.

## Layout: visibility, resizing, density

```tsx
<DataTable
  enableColumnVisibility           // "Columns" panel; mandatory columns: enableHiding: false
  enableColumnResizing             // drag a header edge, or focus it and use ←/→ (Shift = ×5), Home = reset
  density="compact"                // 'compact' | 'comfortable' | 'spacious'
  initialState={{ columnVisibility: { internalCode: false } }}
  …
/>
```

At least one column always stays visible. Resizing uses each column's
`minSize`/`maxSize` (default 60–800 px) and switches the table to fixed widths.

## Export

```tsx
<DataTable enableExport exportOptions={{ fileName: 'orders', onExportAll }} … />
```

The Export menu offers, depending on the table:

- **Current page** — the rows on screen.
- **Selected rows** — in server mode only those loaded (labelled "k of n loaded").
- **All filtered rows** (client) — every row matching search/filters, in sort order.
- **All matching rows** (server) — calls `onExportAll({ sorting, globalFilter, columnFilters, columns })`;
  usually a backend export endpoint, which also enforces data access rules.

Visible columns with a value are exported (`meta.exportable: false` to skip,
`exportHeader`, `exportValue` to customise). Values are raw (amounts stay
numbers; Dates become ISO), nulls become empty cells, text that could run as a
spreadsheet formula is neutralised, and the file has a UTF-8 BOM for Excel.
`toCsv`, `downloadCsv` and `exportFileName` are exported for your own use.

## Saved preferences

```tsx
const preferences = { key: 'purchase-orders', storage: createLocalStoragePreferenceStorage('my-app') }
<DataTable preferences={preferences} … />
```

Remembers column visibility, widths, page size and sort — only for slices the
table manages itself (a parent-controlled slice is never overridden). Never
stores row data. Values are sanitised on load, saving is debounced, and
"Reset layout" (Columns panel) restores the defaults.

To keep preferences on the server, implement the adapter:

```ts
const userSettingsStorage: DataTablePreferenceStorage = {
  load: (key) => api.get(`/me/table-preferences/${key}`).then((r) => r.data.data),
  save: (key, prefs) => api.put(`/me/table-preferences/${key}`, prefs),
}
```

## Theming

Every color is a CSS variable with a default from the app's Tailwind theme,
plus a dark preset applied under `[data-theme="dark"]` (on `<html>` or any
wrapper). Override on any ancestor — no component changes needed:

```css
.reports-page {
  --data-table-header-bg: var(--color-brand-50);
  --data-table-row-selected: var(--color-amber-50);
}
```

Main groups (see the top of `data-table.css` for the full list):

| Area | Variables |
| --- | --- |
| Surface & text | `--data-table-bg`, `-text`, `-muted-text`, `-border`, `-header-bg`, `-header-text` |
| Interaction | `-row-hover`, `-row-selected`, `-row-highlight`, `-focus-ring`, `-accent`, `-control-hover` |
| Controls | `-input-bg`, `-input-border`, `-panel-bg`, `-menu-bg`, `-dialog-bg`, `-overlay` |
| Status | `-danger`, `-danger-soft`, `-positive-text`, `-negative-text` |
| Badges | `-badge-{success,warning,danger,info,default}-{bg,text,border}` |
| Tooltip | `-tooltip-bg`, `-tooltip-text`, `-tooltip-border` |
| Spacing | `-cell-padding-x`, `-cell-padding-y`, `-font-size`, `-radius` |

## Accessibility

- Semantic `<table>` with an optional visually hidden `caption`; the scroll
  area is a focusable, labelled region.
- Sortable headers are buttons with `aria-sort`; non-sortable headers are plain.
- Search, filters, page size and checkboxes have labels; the header checkbox
  is indeterminate when some page rows are selected.
- Menus: arrow keys, Home/End, Escape, Tab; focus returns to the trigger.
- Dialogs: modal, focus trapped, Escape closes (not while saving), focus
  returns to the trigger or, if it's gone, to the table.
- Tooltips work with keyboard focus; resize handles are focusable separators
  with `aria-valuenow`.
- Loading, results and errors are announced through live regions.

## Performance and virtual scrolling

What the table does:

- TanStack row models are memoised; filtering/sorting reruns only when data or
  the relevant state changes. The demo's **5,000 rows** option checks this.
- Only the current page is rendered when pagination is on.
- Search and text filters are debounced; Intl formatters are cached.
- Built-in columns and the default column are memoised, so column definitions
  aren't rebuilt each render.

What you should do:

- Keep `columns`, `data` and `getRowId` stable (module scope or `useMemo`).
- Use server mode for large datasets.

**Virtual scrolling** is not built in (no virtualization library in the
project). Pagination already bounds the DOM. To add it later for very long
unpaginated lists: use `@tanstack/react-virtual` on the `.data-table__scroll`
element, render only `table.getRowModel().rows[virtualRow.index]` inside
`<tbody>` with top/bottom spacer rows, and keep `enablePagination` off for
that table (mixing both makes navigation confusing).

## Props reference

| Prop | Type | Default |
| --- | --- | --- |
| `columns` | `DataTableColumnDef<T>[]` | required |
| `data` | `T[]` | required |
| `getRowId` | `(row, index) => string` | required |
| `mode` | `'client' \| 'server'` | `'client'` |
| `loading`, `loadingRowCount`, `loadingLabel` | | `false`, `5` |
| `emptyMessage`, `noResultsMessage` | `ReactNode` | |
| `error`, `onRetry` | `ReactNode`, `() => void` | |
| `caption`, `className`, `maxHeight`, `density` | | `'comfortable'` |
| `getRowClassName`, `onRowClick` | | |
| `enableSorting`, `sorting`, `onSortingChange` | | `false` |
| `enableGlobalSearch`, `globalFilter`, `onGlobalFilterChange`, `searchPlaceholder`, `searchDebounceMs` | | `false` |
| `columnFilters`, `onColumnFiltersChange` | | |
| `enablePagination`, `pageSize`, `pageSizeOptions`, `pagination`, `onPaginationChange`, `rowCount`, `pageCount` | | `false`, `[10, 25, 50, 100]` |
| `enableRowSelection`, `selectedRowIds`, `onSelectionChange`, `getRowLabel` | | `false` |
| `rowActions`, `bulkActions`, `duplicate` | | |
| `editing` | `{ onCreate, onUpdate, canEdit, validate, addLabel, … }` | |
| `enableColumnVisibility`, `columnVisibility`, `onColumnVisibilityChange` | | `false` |
| `enableColumnResizing` | `boolean` | `false` |
| `enableExport`, `exportOptions` | | `false` |
| `preferences` | `{ key, storage }` | |
| `initialState` | sorting, search, filters, pagination, selection, visibility, sizing | |

## Known limitations

- Single-column sorting; one filter per column; search matches raw values
  ("96500", not "96,500").
- Select-all covers the current page (no "select all matching rows" yet).
- Export is CSV only (opens in Excel); no `.xlsx` writer.
- No column reordering or pinning; grouped headers aren't sticky per level.
- No built-in virtual scrolling (see above).
- Tooltip and menu positions are estimated on open, not measured.
- `meta` callbacks get `value: unknown` (TanStack v9 types meta per table); use `row` for typed access.
