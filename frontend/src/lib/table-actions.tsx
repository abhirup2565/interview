import type { DataTableRowAction } from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import { friendlyError, isForbidden } from '@/lib/api-errors'

/** A row action that deletes after a confirmation, showing the server's reason (e.g. "used in group X") if it can't. */
export function deleteAction<T>(options: {
  noun: string
  name: (row: T) => string
  run: (row: T) => Promise<unknown>
  /** Finishes "You don't have permission to …" */
  permission: string
  extra?: string
}): DataTableRowAction<T> {
  return {
    id: 'delete',
    label: 'Delete',
    icon: <TrashIcon />,
    variant: 'danger',
    requiresConfirmation: {
      title: `Delete ${options.noun}?`,
      message: (row) => `${options.name(row)} will be deleted.${options.extra ? ` ${options.extra}` : ''}`,
      confirmLabel: 'Delete',
    },
    onClick: async (row) => {
      try {
        await options.run(row)
      } catch (error) {
        throw new Error(friendlyError(error, options.permission), { cause: error })
      }
    },
  }
}

/** DataTable `error` and `onRetry` props for a query (no retry button when it's a permission problem). */
export function tableError(query: { isError: boolean; error: unknown; refetch: () => unknown }, action: string) {
  return {
    error: query.isError ? friendlyError(query.error, action) : undefined,
    onRetry: query.isError && !isForbidden(query.error) ? () => void query.refetch() : undefined,
  }
}

/** Swap two neighbours in an id list (for Move up / Move down). Returns null at either end. */
export function moved(ids: number[], id: number, offset: -1 | 1): number[] | null {
  const order = [...ids]
  const from = order.indexOf(id)
  const to = from + offset
  if (from < 0 || to < 0 || to >= order.length) return null
  ;[order[from], order[to]] = [order[to]!, order[from]!]
  return order
}
