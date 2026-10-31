import type { DataTableBulkAction, DataTableSelection } from '@/components/data-table/data-table.types'
import { cn } from '@/lib/utils'

export interface DataTableBulkBarProps<TData> {
  /** All selected rows (every page). */
  selectedCount: number
  /** Selected rows that are on the current page. */
  visibleSelectedCount: number
  actions: DataTableBulkAction<TData>[]
  getSelection: () => DataTableSelection<TData>
  onAction: (action: DataTableBulkAction<TData>, trigger: HTMLElement) => void
  onClear: () => void
}

/** Shown while rows are selected: the count, bulk actions and "Clear selection". */
export function DataTableBulkBar<TData>({
  selectedCount,
  visibleSelectedCount,
  actions,
  getSelection,
  onAction,
  onClear,
}: DataTableBulkBarProps<TData>) {
  const hiddenCount = selectedCount - visibleSelectedCount
  const selection = getSelection()

  return (
    <div className="data-table__bulk-bar" role="region" aria-label="Selected rows">
      <span className="data-table__bulk-count" aria-live="polite">
        {selectedCount} selected
        {hiddenCount > 0 && <span className="data-table__bulk-hidden"> ({hiddenCount} not on this page)</span>}
      </span>
      <div className="data-table__bulk-actions">
        {actions.map((action) => (
          <button
            key={action.id}
            type="button"
            className={cn('data-table__button', action.variant === 'danger' && 'data-table__button--danger-outline')}
            disabled={action.disabled?.(selection) ?? false}
            onClick={(event) => onAction(action, event.currentTarget)}
          >
            {action.icon && (
              <span className="data-table__menu-icon" aria-hidden="true">
                {action.icon}
              </span>
            )}
            {action.label}
          </button>
        ))}
        <button type="button" className="data-table__link-button" onClick={onClear}>
          Clear selection
        </button>
      </div>
    </div>
  )
}
