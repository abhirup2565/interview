import type { DataTableBadgeVariant } from '@/components/data-table/data-table.types'

/** Built-in, theme-aware classes for `meta.cellClassName`. */
export const dataTableCellClass = {
  positive: 'data-table__cell--positive',
  negative: 'data-table__cell--negative',
  muted: 'data-table__cell--muted',
  strong: 'data-table__cell--strong',
} as const

/** Built-in, theme-aware classes for `getRowClassName`. */
export const dataTableRowClass = {
  /** Draws attention to a row, e.g. one that was just created. */
  highlight: 'data-table__row--highlight',
} as const

export const DATA_TABLE_BADGE_VARIANTS: readonly DataTableBadgeVariant[] = [
  'success',
  'warning',
  'danger',
  'info',
  'default',
]

/** Returns `variant` if it is supported, otherwise 'default'. */
export function toBadgeVariant(variant: unknown): DataTableBadgeVariant {
  return DATA_TABLE_BADGE_VARIANTS.includes(variant as DataTableBadgeVariant)
    ? (variant as DataTableBadgeVariant)
    : 'default'
}
