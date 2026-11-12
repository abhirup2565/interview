import { useMemo } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  DataTableEditError,
  DataTableEmptyValue,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import {
  CRITERIA_TYPE_LABELS,
  fromValues,
  toItem,
  validateCriteriaRow,
  weightTotal,
} from '@/features/jobs/criteria'
import { useSetCriteria } from '@/features/jobs/hooks'
import { useSelectionCriteria } from '@/features/question-bank/hooks'
import { TrashIcon } from '@/features/role-access/components'
import { cn } from '@/lib/utils'
import { friendlyError, withEditErrors } from '@/lib/api-errors'
import type { Job, JobCriteria } from '@/services/api/jobs'
import type { SelectionCriteriaType } from '@/services/api/questionBank'

const helper = createDataTableColumnHelper<JobCriteria>()
const YES_NO_OPTIONS = [
  { label: 'Yes', value: 'yes' },
  { label: 'No', value: 'no' },
]
const dash = <DataTableEmptyValue />
const applies = (types: SelectionCriteriaType[]) => (row: JobCriteria) => types.includes(row.type)

function buildColumns(criteriaOptions: { label: string; value: number }[]) {
  return helper.columns([
    helper.accessor('question', {
      header: 'Criterion',
      meta: {
        wrap: true,
        editor: {
          type: 'select',
          field: 'selection_criteria_id',
          label: 'Criterion',
          required: true,
          options: criteriaOptions,
          editable: false, // chosen when adding; remove and re-add to change it
          placeholder: criteriaOptions.length ? 'Select criterion…' : 'Every criterion is already used',
        },
      },
    }),
    helper.accessor('type', {
      header: 'Type',
      meta: {
        badge: {
          enabled: true,
          variant: ({ value }) => (value === 'WEIGHTED' ? 'info' : 'default'),
          label: ({ value }) => CRITERIA_TYPE_LABELS[value as SelectionCriteriaType],
        },
      },
    }),
    helper.accessor('expected_min', {
      header: 'Expected min',
      cell: ({ row }) => (row.original.type === 'RANGE' ? Number(row.original.expected_min) : dash),
      meta: { align: 'right', editor: { type: 'number', step: 0.5, editable: applies(['RANGE']), placeholder: 'Range only' } },
    }),
    helper.accessor('expected_max', {
      header: 'Expected max',
      cell: ({ row }) => (row.original.type === 'RANGE' ? Number(row.original.expected_max) : dash),
      meta: { align: 'right', editor: { type: 'number', step: 0.5, editable: applies(['RANGE']), placeholder: 'Range only' } },
    }),
    helper.accessor('expected_yes_no', {
      header: 'Expected yes/no',
      cell: ({ row }) => (row.original.type === 'YES_NO' ? (row.original.expected_yes_no ? 'Yes' : 'No') : dash),
      meta: {
        editor: {
          type: 'select',
          options: YES_NO_OPTIONS,
          editable: applies(['YES_NO']),
          getValue: (row) => (row.expected_yes_no === null ? null : row.expected_yes_no ? 'yes' : 'no'),
          placeholder: 'Yes/No only',
        },
      },
    }),
    helper.accessor('expected_answer', {
      header: 'Expected answer',
      cell: ({ row }) => (row.original.type === 'WEIGHTED' ? (row.original.expected_answer ?? dash) : dash),
      meta: { wrap: true, editor: { type: 'text', maxLength: 255, editable: applies(['WEIGHTED']), placeholder: 'Weighted only' } },
    }),
    helper.accessor('weightage', {
      header: 'Weightage',
      cell: ({ row }) => (row.original.weightage !== null ? `${row.original.weightage}%` : dash),
      meta: { align: 'right', editor: { type: 'number', min: 1, max: 100, step: 1, placeholder: '1–100 (none for “No”)' } },
    }),
  ])
}

/** The job's selection criteria. Every change sends the whole list, so the server checks the full set. */
export function CriteriaTab({ job }: { job: Job }) {
  const catalogue = useSelectionCriteria()
  const save = useSetCriteria()
  const rows = job.selection_criteria
  const editable = job.is_editable

  const typeOf = useMemo(() => new Map((catalogue.data ?? []).map((item) => [item.id, item.type])), [catalogue.data])
  const options = useMemo(() => {
    const used = new Set(rows.map((row) => row.selection_criteria_id))
    return (catalogue.data ?? [])
      .filter((item) => !used.has(item.id))
      .map((item) => ({ label: `${item.question} (${CRITERIA_TYPE_LABELS[item.type]})`, value: item.id }))
  }, [catalogue.data, rows])
  const columns = useMemo(() => buildColumns(options), [options])
  const { total, hasWeights } = weightTotal(rows)

  const saveList = (items: ReturnType<typeof toItem>[]) =>
    withEditErrors(() => save.mutateAsync({ id: job.id, items }))

  const editing: DataTableEditingConfig<JobCriteria> | undefined = editable
    ? {
        addLabel: 'Add criterion',
        newRowPosition: 'bottom',
        validate: (values, row) => {
          const type = row?.type ?? typeOf.get(Number(values.selection_criteria_id))
          return validateCriteriaRow(type, values)
        },
        onCreate: (values) => {
          const id = Number(values.selection_criteria_id)
          const type = typeOf.get(id)
          if (!type) throw new DataTableEditError('Choose a criterion.', { selection_criteria_id: 'Choose a criterion' })
          return saveList([...rows.map(toItem), fromValues(type, id, values)])
        },
        onUpdate: (row, _changes, values) =>
          saveList(
            rows.map((item) =>
              item.selection_criteria_id === row.selection_criteria_id
                ? fromValues(row.type, row.selection_criteria_id, values)
                : toItem(item),
            ),
          ),
        createSuccessMessage: () => 'Criterion added.',
      }
    : undefined

  const rowActions: DataTableRowAction<JobCriteria>[] | undefined = editable
    ? [
        {
          id: 'remove',
          label: 'Remove',
          icon: <TrashIcon />,
          variant: 'danger',
          requiresConfirmation: {
            title: 'Remove criterion?',
            message: (row) => `“${row.question}” will be removed from this job.`,
            confirmLabel: 'Remove',
          },
          onClick: async (row) => {
            try {
              await save.mutateAsync({
                id: job.id,
                items: rows.filter((item) => item.selection_criteria_id !== row.selection_criteria_id).map(toItem),
              })
            } catch (error) {
              throw new Error(friendlyError(error, 'change jobs'), { cause: error })
            }
          },
        },
      ]
    : undefined

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-500">
          {editable
            ? 'Every criterion needs an expected answer and a weightage; the weightages must make 100 before sending for approval. A Yes / No expecting “No” means not required and takes no weightage.'
            : 'Criteria can only be changed while the job is a draft.'}
        </p>
        {hasWeights && (
          <p
            role="status"
            className={cn('rounded-full px-3 py-1 text-sm font-medium', total === 100 ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700')}
          >
            Weightages: {total} / 100
          </p>
        )}
      </div>
      <DataTable
        caption="Selection criteria"
        columns={columns}
        data={rows}
        getRowId={(row) => String(row.selection_criteria_id)}
        getRowLabel={(row) => row.question}
        loading={save.isPending}
        error={catalogue.isError ? friendlyError(catalogue.error, 'view selection criteria') : undefined}
        emptyMessage={editable ? 'No criteria yet. Use “Add criterion”.' : 'No criteria.'}
        editing={editing}
        rowActions={rowActions}
      />
    </div>
  )
}
