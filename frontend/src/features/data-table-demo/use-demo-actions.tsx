import { useMemo, type Dispatch, type SetStateAction } from 'react'

import type { DataTableBulkAction, DataTableRowAction } from '@/components/data-table'
import type { DemoRecord } from '@/features/data-table-demo/demo-data'
import { CheckIcon, DownloadIcon, EyeIcon, PencilIcon, TrashIcon } from '@/features/data-table-demo/demo-icons'

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

const AWAITING_APPROVAL: DemoRecord['status'][] = ['Pending', 'Submitted']

/**
 * The demo page's actions. Each screen decides its own actions and rules;
 * DataTable only shows them. These rules are display hints: a real backend
 * must check permissions and business rules again.
 */
export function useDemoActions(setRecords: Dispatch<SetStateAction<DemoRecord[]>>, log: (message: string) => void) {
  return useMemo(() => {
    const removeIds = (ids: Set<string>) => setRecords((records) => records.filter((record) => !ids.has(record.id)))
    const approveIds = (ids: Set<string>) =>
      setRecords((records) =>
        records.map((record) => (ids.has(record.id) ? { ...record, status: 'Approved' as const } : record)),
      )

    const rowActions: DataTableRowAction<DemoRecord>[] = [
      {
        id: 'view',
        label: 'View',
        icon: <EyeIcon />,
        onClick: (row) => log(`View ${row.reference}`),
      },
      {
        id: 'edit',
        label: 'Edit',
        icon: <PencilIcon />,
        visible: (row) => row.status === 'Draft',
        onClick: (row) => log(`Edit ${row.reference}`),
      },
      {
        id: 'approve',
        label: 'Approve',
        icon: <CheckIcon />,
        visible: (row) => AWAITING_APPROVAL.includes(row.status),
        // Large amounts need a second approver in this fictional workflow.
        disabled: (row) => row.amount >= 5_000_000,
        tooltip: (row) => (row.amount >= 5_000_000 ? 'Amounts of ₹50 lakh and above need a second approver' : undefined),
        onClick: (row) => {
          approveIds(new Set([row.id]))
          log(`Approved ${row.reference}`)
        },
      },
      {
        id: 'delete',
        label: 'Delete',
        icon: <TrashIcon />,
        variant: 'danger',
        visible: (row) => row.status !== 'Approved',
        requiresConfirmation: {
          title: 'Delete record?',
          message: (row) => (
            <>
              <strong>{row.reference}</strong> ({row.name}) will be removed. This cannot be undone.
            </>
          ),
          confirmLabel: 'Delete',
        },
        onClick: async (row) => {
          await wait(600) // pretend to call an API
          if (row.reference === 'EVT-3') {
            throw new Error('The server refused: EVT-3 is linked to an open budget.')
          }
          removeIds(new Set([row.id]))
          log(`Deleted ${row.reference}`)
        },
      },
    ]

    const bulkActions: DataTableBulkAction<DemoRecord>[] = [
      {
        id: 'export',
        label: 'Export',
        icon: <DownloadIcon />,
        onClick: ({ ids }) => log(`Would export ${ids.length} records: ${ids.join(', ')}`),
      },
      {
        id: 'approve',
        label: 'Approve',
        icon: <CheckIcon />,
        disabled: ({ rows }) => rows.length === 0 || rows.some((row) => !AWAITING_APPROVAL.includes(row.status)),
        onClick: ({ ids }, { clearSelection }) => {
          approveIds(new Set(ids))
          clearSelection()
          log(`Approved ${ids.length} records`)
        },
      },
      {
        id: 'delete',
        label: 'Delete',
        icon: <TrashIcon />,
        variant: 'danger',
        requiresConfirmation: {
          title: 'Delete selected records?',
          message: ({ ids }) => `${ids.length} ${ids.length === 1 ? 'record' : 'records'} will be removed. This cannot be undone.`,
          confirmLabel: 'Delete',
        },
        onClick: async ({ ids }, { clearSelection }) => {
          await wait(600)
          removeIds(new Set(ids))
          clearSelection()
          log(`Deleted ${ids.length} records`)
        },
      },
    ]

    return { rowActions, bulkActions }
  }, [setRecords, log])
}
