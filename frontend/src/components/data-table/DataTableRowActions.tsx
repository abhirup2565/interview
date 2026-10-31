import { useDataTableContext } from '@/components/data-table/data-table.context'
import { DataTableMenu } from '@/components/data-table/DataTableMenu'

function MoreIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" className="data-table__page-icon">
      <circle cx="4" cy="10" r="1.6" />
      <circle cx="10" cy="10" r="1.6" />
      <circle cx="16" cy="10" r="1.6" />
    </svg>
  )
}

/** The "⋯" menu for one row. Renders nothing when no action is visible for the row. */
export function DataTableRowActions({ row, rowId }: { row: unknown; rowId: string }) {
  const { rowActions, runRowAction, getRowLabel, portalContainer } = useDataTableContext()
  const items = rowActions
    .filter((action) => action.visible?.(row) ?? true)
    .map((action) => ({
      id: action.id,
      label: action.label,
      icon: action.icon,
      title: typeof action.tooltip === 'function' ? action.tooltip(row) : action.tooltip,
      disabled: action.disabled?.(row) ?? false,
      danger: action.variant === 'danger',
      onSelect: (trigger: HTMLElement | null) => runRowAction(action, row, trigger),
    }))

  return (
    <DataTableMenu
      items={items}
      portalContainer={portalContainer}
      triggerLabel={`Actions for ${getRowLabel(row, rowId)}`}
      triggerClassName="data-table__icon-button data-table__actions-trigger"
      triggerContent={<MoreIcon />}
    />
  )
}
