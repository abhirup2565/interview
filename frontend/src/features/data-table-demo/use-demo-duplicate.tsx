import { useMemo, type Dispatch, type SetStateAction } from 'react'

import {
  createTemporaryId,
  DataTableSelectField,
  DataTableTextField,
  insertRow,
  type DataTableDuplicateConfig,
} from '@/components/data-table'
import { demoRecords, type DemoRecord } from '@/features/data-table-demo/demo-data'

/** What the duplicate dialog edits: a record without an id, amount as typed text. */
export type DemoDraft = Omit<DemoRecord, 'id' | 'amount'> & { amount: string }

const CATEGORY_OPTIONS = [...new Set(demoRecords.map((record) => record.category))]
  .sort()
  .map((category) => ({ label: category, value: category }))

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
const today = () => new Date().toISOString().slice(0, 10)
const getId = (record: DemoRecord) => record.id

/**
 * Client-side, editable duplication for the demo. The rules here (what's
 * excluded, what's reset) belong to this screen, not to DataTable.
 */
export function useDemoDuplicate(
  records: DemoRecord[],
  setRecords: Dispatch<SetStateAction<DemoRecord[]>>,
  onCreated: (created: DemoRecord, original: DemoRecord) => void,
): DataTableDuplicateConfig<DemoRecord, DemoDraft> {
  return useMemo(() => {
    const references = new Set(records.map((record) => record.reference.toLowerCase()))

    return {
      tooltip: (row) => (row.status === 'Rejected' ? 'Rejected records cannot be duplicated' : undefined),
      disabled: (row) => row.status === 'Rejected',

      // System fields: never copied.
      excludeFields: ['id', 'createdAt'],
      // A copy starts as a new draft with a new reference.
      transform: (copy, original) => ({
        reference: `${original.reference}-COPY`,
        name: copy.name ?? '',
        category: copy.category ?? '',
        amount: String(copy.amount ?? ''),
        currency: copy.currency ?? 'INR',
        owner: copy.owner ?? null,
        status: 'Draft',
        createdAt: today(),
      }),

      editable: true,
      title: 'Duplicate record',
      renderEditor: ({ draft, setField, errors, saving }) => (
        <>
          <DataTableTextField
            label="Reference"
            required
            value={draft.reference}
            onChange={(value) => setField('reference', value)}
            error={errors.reference}
            disabled={saving}
          />
          <DataTableSelectField
            label="Category"
            value={draft.category}
            options={CATEGORY_OPTIONS}
            onChange={(value) => setField('category', value)}
            disabled={saving}
          />
          <DataTableTextField
            label="Name"
            required
            value={draft.name}
            onChange={(value) => setField('name', value)}
            error={errors.name}
            disabled={saving}
          />
          <DataTableTextField
            label={`Amount (${draft.currency})`}
            required
            type="number"
            inputMode="decimal"
            value={draft.amount}
            onChange={(value) => setField('amount', value)}
            error={errors.amount}
            disabled={saving}
          />
        </>
      ),
      validate: (draft) => {
        const errors: Partial<Record<keyof DemoDraft, string>> = {}
        const reference = draft.reference.trim()
        if (!reference) errors.reference = 'Enter a reference'
        else if (references.has(reference.toLowerCase())) errors.reference = 'This reference is already used'
        if (!draft.name.trim()) errors.name = 'Enter a name'
        const amount = Number(draft.amount)
        if (draft.amount.trim() === '' || !Number.isFinite(amount)) errors.amount = 'Enter an amount'
        else if (amount < 0) errors.amount = 'Amount cannot be negative'
        return errors
      },

      onDuplicate: async (draft, original) => {
        await wait(500) // pretend to save
        if (draft.name.includes('[fail]')) throw new Error('Simulated save error: the server rejected this record.')
        const created: DemoRecord = {
          ...draft,
          reference: draft.reference.trim(),
          name: draft.name.trim(),
          amount: Number(draft.amount),
          id: createTemporaryId('rec'), // never the original's id
        }
        setRecords((rows) => insertRow(rows, created, { at: 'after', afterId: original.id, getId }))
        onCreated(created, original)
      },
      successMessage: (draft, original) => `Created ${draft.reference.trim()} from ${original.reference}.`,
    }
  }, [records, setRecords, onCreated])
}
