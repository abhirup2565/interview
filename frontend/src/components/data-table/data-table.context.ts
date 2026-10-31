import { createContext, useContext } from 'react'

import type { DataTableRowAction } from '@/components/data-table/data-table.types'

/**
 * Shared with the built-in selection and actions columns, so their column
 * definitions can stay stable while labels/actions change. Row types are
 * erased here (`unknown`); DataTable is the typed boundary.
 */
export interface DataTableContextValue {
  getRowLabel: (row: unknown, rowId: string) => string
  rowActions: DataTableRowAction<unknown>[]
  runRowAction: (action: DataTableRowAction<unknown>, row: unknown, trigger: HTMLElement | null) => void
  /** Where menus and dialogs are portaled (the table root), so they inherit the theme variables. */
  portalContainer: HTMLElement | null
}

export const DataTableContext = createContext<DataTableContextValue | null>(null)

export function useDataTableContext(): DataTableContextValue {
  const value = useContext(DataTableContext)
  if (!value) throw new Error('DataTable parts must be rendered inside <DataTable>')
  return value
}
