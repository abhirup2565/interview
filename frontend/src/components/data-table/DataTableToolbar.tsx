import { useId, useState, type ReactNode } from 'react'

import { normalizeSearch } from '@/components/data-table/data-table.filters'
import type { DataTableFilterConfig, DataTableFilterValue } from '@/components/data-table/data-table.types'
import { DataTableFilterControl } from '@/components/data-table/DataTableFilterControl'
import { useSyncedDraft } from '@/components/data-table/use-synced-draft'
import { useDebouncedCallback } from '@/hooks/useDebouncedCallback'

export interface ToolbarFilter {
  id: string
  label: string
  config: DataTableFilterConfig
  value: DataTableFilterValue | undefined
  onChange: (value: DataTableFilterValue | undefined) => void
}

export interface ToolbarColumn {
  id: string
  label: string
  visible: boolean
  canHide: boolean
}

export interface ToolbarColumnsPanel {
  columns: ToolbarColumn[]
  onToggle: (id: string, visible: boolean) => void
  onShowAll: () => void
  /** Restore default columns, widths, page size and sort (and saved preferences). */
  onReset: () => void
}

export interface DataTableToolbarProps {
  search?: {
    value: string
    placeholder: string
    onChange: (value: string) => void
  }
  debounceMs: number
  filters: ToolbarFilter[]
  activeFilterCount: number
  sort: { label: string; desc: boolean; onClear: () => void } | null
  /** Client mode only: rows shown after search/filters, and total rows. */
  resultCount: { shown: number; total: number } | null
  onClearFilters: () => void
  onClearAll: () => void
  columnsPanel?: ToolbarColumnsPanel
  /** The Export menu button, when exporting is enabled. */
  exportMenu?: ReactNode
  /** The "Add row" button, when inline creating is enabled. */
  addButton?: ReactNode
}

/** Checkbox list for showing/hiding columns. At least one column always stays visible. */
function ColumnsPanel({ id, panel }: { id: string; panel: ToolbarColumnsPanel }) {
  const visibleCount = panel.columns.filter((column) => column.visible).length
  return (
    <div id={id} className="data-table__filter-panel" role="group" aria-label="Columns">
      <ul className="data-table__columns-list">
        {panel.columns.map((column) => {
          const isLastVisible = column.visible && visibleCount === 1
          return (
            <li key={column.id}>
              <label className="data-table__columns-item">
                <input
                  type="checkbox"
                  className="data-table__checkbox"
                  checked={column.visible}
                  disabled={!column.canHide || isLastVisible}
                  onChange={(event) => panel.onToggle(column.id, event.target.checked)}
                />
                <span>{column.label}</span>
                {!column.canHide && <span className="data-table__columns-note">(always shown)</span>}
              </label>
            </li>
          )
        })}
      </ul>
      <div className="data-table__filter-actions">
        <button type="button" className="data-table__link-button" onClick={panel.onShowAll}>
          Show all
        </button>
        <button type="button" className="data-table__link-button" onClick={panel.onReset}>
          Reset layout
        </button>
      </div>
    </div>
  )
}

function SearchIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" className="data-table__search-icon">
      <circle cx="9" cy="9" r="5.5" />
      <path d="m13.5 13.5 3.5 3.5" strokeLinecap="round" />
    </svg>
  )
}

function SearchBox({ value, placeholder, onChange, debounceMs }: DataTableToolbarProps['search'] & { debounceMs: number }) {
  const id = useId()
  const [draft, setDraft] = useSyncedDraft(value, (a, b) => normalizeSearch(a) === normalizeSearch(b))
  const commit = useDebouncedCallback((text: string) => {
    const next = text.trim().replace(/\s+/g, ' ')
    // Skip no-op commits (e.g. only whitespace changed) to avoid duplicate requests.
    if (normalizeSearch(next) !== normalizeSearch(value)) onChange(next)
  }, debounceMs)

  return (
    <div className="data-table__search">
      <label htmlFor={id} className="data-table__sr-only">
        Search
      </label>
      <SearchIcon />
      <input
        id={id}
        type="text"
        role="searchbox"
        className="data-table__input data-table__search-input"
        placeholder={placeholder}
        value={draft}
        onChange={(event) => {
          setDraft(event.target.value)
          commit.run(event.target.value)
        }}
        onKeyDown={(event) => {
          if (event.key === 'Enter') commit.flush()
          if (event.key === 'Escape' && draft) {
            commit.cancel()
            setDraft('')
            if (value) onChange('')
          }
        }}
      />
      {draft && (
        <button
          type="button"
          className="data-table__icon-button data-table__search-clear"
          aria-label="Clear search"
          onClick={() => {
            commit.cancel()
            setDraft('')
            if (value) onChange('')
          }}
        >
          ×
        </button>
      )}
    </div>
  )
}

export function DataTableToolbar({
  search,
  debounceMs,
  filters,
  activeFilterCount,
  sort,
  resultCount,
  onClearFilters,
  onClearAll,
  columnsPanel,
  exportMenu,
  addButton,
}: DataTableToolbarProps) {
  const panelId = useId()
  const columnsPanelId = useId()
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [columnsOpen, setColumnsOpen] = useState(false)
  const hiddenCount = columnsPanel?.columns.filter((column) => !column.visible).length ?? 0
  const hasActiveFiltering = activeFilterCount > 0 || Boolean(search?.value)

  return (
    <div className="data-table__toolbar-wrap">
      <div className="data-table__toolbar">
        {search && <SearchBox {...search} debounceMs={debounceMs} />}

        {filters.length > 0 && (
          <button
            type="button"
            className="data-table__button"
            aria-expanded={filtersOpen}
            aria-controls={panelId}
            onClick={() => setFiltersOpen((open) => !open)}
          >
            Filters
            {activeFilterCount > 0 && (
              <span className="data-table__count" aria-label={`${activeFilterCount} active`}>
                {activeFilterCount}
              </span>
            )}
          </button>
        )}

        {columnsPanel && (
          <button
            type="button"
            className="data-table__button"
            aria-expanded={columnsOpen}
            aria-controls={columnsPanelId}
            onClick={() => setColumnsOpen((open) => !open)}
          >
            Columns
            {hiddenCount > 0 && (
              <span className="data-table__count" aria-label={`${hiddenCount} hidden`}>
                {hiddenCount}
              </span>
            )}
          </button>
        )}

        {sort && (
          <span className="data-table__chip">
            Sorted by {sort.label} {sort.desc ? '↓' : '↑'}
            <button type="button" className="data-table__icon-button" aria-label="Clear sorting" onClick={sort.onClear}>
              ×
            </button>
          </span>
        )}

        <div className="data-table__toolbar-end">
          {exportMenu}
          {addButton}
          {resultCount && (
            <span className="data-table__result-count" aria-live="polite">
              {hasActiveFiltering
                ? `${resultCount.shown} of ${resultCount.total} records`
                : `${resultCount.total} records`}
            </span>
          )}
          {hasActiveFiltering && (
            <button type="button" className="data-table__link-button" onClick={onClearAll}>
              Clear all
            </button>
          )}
        </div>
      </div>

      {columnsPanel && columnsOpen && <ColumnsPanel id={columnsPanelId} panel={columnsPanel} />}

      {filters.length > 0 && (
        <div id={panelId} className="data-table__filter-panel" hidden={!filtersOpen} role="group" aria-label="Column filters">
          <div className="data-table__filter-grid">
            {filters.map((filter) => (
              <DataTableFilterControl
                key={filter.id}
                label={filter.label}
                config={filter.config}
                value={filter.value}
                onChange={filter.onChange}
                debounceMs={debounceMs}
              />
            ))}
          </div>
          {activeFilterCount > 0 && (
            <div className="data-table__filter-actions">
              <button type="button" className="data-table__link-button" onClick={onClearFilters}>
                Clear filters
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
