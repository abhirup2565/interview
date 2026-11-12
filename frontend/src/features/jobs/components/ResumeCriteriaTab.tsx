import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/common/Button'
import {
  createDataTableColumnHelper,
  DataTable,
  DataTableEmptyValue,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { CRITERIA_TYPE_LABELS, resumeItems, validateCriteriaRow, weightTotal } from '@/features/jobs/criteria'
import { SavedNote, TextField } from '@/features/jobs/components/fields'
import { useSetResumeCriteria, useUpdateJob } from '@/features/jobs/hooks'
import { TrashIcon } from '@/features/role-access/components'
import { friendlyError, withEditErrors } from '@/lib/api-errors'
import { cn } from '@/lib/utils'
import type { Job, JobResumeCriteria } from '@/services/api/jobs'
import type { SelectionCriteriaType } from '@/services/api/questionBank'

const helper = createDataTableColumnHelper<JobResumeCriteria>()
const YES_NO_OPTIONS = [
  { label: 'Yes', value: 'yes' },
  { label: 'No', value: 'no' },
]
const dash = <DataTableEmptyValue />
const shows = (row: JobResumeCriteria, type: SelectionCriteriaType) => row.is_set && row.type === type
const applies = (type: SelectionCriteriaType) => (row: JobResumeCriteria) => row.type === type

const columns = helper.columns([
  helper.accessor('question', { header: 'Criterion', meta: { wrap: true } }),
  helper.accessor('category', { header: 'Category' }),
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
  helper.accessor('is_set', {
    header: 'Expected answer',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => (value ? 'success' : 'warning'),
        label: ({ value }) => (value ? 'Set' : 'Not set'),
      },
    },
  }),
  helper.accessor('expected_min', {
    header: 'Min',
    cell: ({ row }) => (shows(row.original, 'RANGE') ? Number(row.original.expected_min) : dash),
    meta: { align: 'right', editor: { type: 'number', step: 0.5, editable: applies('RANGE'), placeholder: 'Range only' } },
  }),
  helper.accessor('expected_max', {
    header: 'Max',
    cell: ({ row }) => (shows(row.original, 'RANGE') ? Number(row.original.expected_max) : dash),
    meta: { align: 'right', editor: { type: 'number', step: 0.5, editable: applies('RANGE'), placeholder: 'Range only' } },
  }),
  helper.accessor('expected_yes_no', {
    header: 'Yes/No',
    cell: ({ row }) => (shows(row.original, 'YES_NO') ? (row.original.expected_yes_no ? 'Yes' : 'No') : dash),
    meta: {
      editor: {
        type: 'select',
        options: YES_NO_OPTIONS,
        editable: applies('YES_NO'),
        getValue: (row) => (row.expected_yes_no === null ? null : row.expected_yes_no ? 'yes' : 'no'),
        placeholder: 'Yes/No only',
      },
    },
  }),
  helper.accessor('expected_answer', {
    header: 'Looking for',
    cell: ({ row }) => (shows(row.original, 'WEIGHTED') ? (row.original.expected_answer ?? dash) : dash),
    meta: { wrap: true, editor: { type: 'text', maxLength: 255, editable: applies('WEIGHTED'), placeholder: 'Weighted only' } },
  }),
  helper.accessor('weightage', {
    header: 'Weightage',
    cell: ({ row }) => (row.original.is_set && row.original.weightage !== null ? `${row.original.weightage}%` : dash),
    meta: { align: 'right', editor: { type: 'number', min: 1, max: 100, step: 1, placeholder: '1–100 (none for “No”)' } },
  }),
])

/** The resume score a CV needs to be suggested as Pass. Editable while the job is a draft. */
function PassMark({ job }: { job: Job }) {
  const update = useUpdateJob()
  const saved = job.resume_pass_mark === null ? '' : String(job.resume_pass_mark)
  const [value, setValue] = useState(saved)
  const [error, setError] = useState<string>()
  const [done, setDone] = useState(false)

  if (!job.is_editable) {
    return (
      <p className="text-sm text-slate-700">
        Pass mark: <span className="font-medium">{job.resume_pass_mark === null ? 'not set' : `${job.resume_pass_mark} / 100`}</span>
      </p>
    )
  }

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const mark = Number(value)
    if (value.trim() === '' || !Number.isInteger(mark) || mark < 1 || mark > 100) {
      setError('Enter 1 to 100')
      return
    }
    setError(undefined)
    try {
      await update.mutateAsync({ id: job.id, changes: { resume_pass_mark: mark } })
      setDone(true)
    } catch (err) {
      setError(friendlyError(err, 'change jobs'))
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-wrap items-start gap-2">
      <div className="w-56">
        <TextField
          label="Pass mark (out of 100)"
          type="number"
          inputMode="numeric"
          min={1}
          max={100}
          step={1}
          value={value}
          onChange={(event) => {
            setValue(event.target.value)
            setDone(false)
          }}
          error={error}
          hint="A CV scoring this or more is suggested as Pass. Needed before sending for approval."
        />
      </div>
      <Button type="submit" variant="secondary" className="mt-7" isLoading={update.isPending} disabled={value === saved}>
        Save
      </Button>
      {done && (
        <div className="mt-9">
          <SavedNote>Saved.</SavedNote>
        </div>
      )}
    </form>
  )
}

/** What the job expects for each criterion of its resume criteria group. Every change saves the full list. */
export function ResumeCriteriaTab({ job }: { job: Job }) {
  const save = useSetResumeCriteria()
  const rows = job.resume_criteria
  const editable = job.is_editable

  if (!job.resume_criteria_group) {
    return (
      <p className="rounded-lg border border-slate-200 bg-white p-5 text-sm text-slate-600">
        This job has no resume criteria group.{' '}
        {editable && (
          <Link to="?tab=details" className="font-medium text-brand-700 hover:underline">
            Choose one on the Details tab.
          </Link>
        )}
      </p>
    )
  }

  const missing = rows.filter((row) => !row.is_set).length
  const { total, hasWeights } = weightTotal(rows.filter((row) => row.is_set))

  const editing: DataTableEditingConfig<JobResumeCriteria> | undefined = editable
    ? {
        editLabel: 'Set expected answer',
        validate: (values, row) => validateCriteriaRow(row?.type, values),
        onUpdate: (row, _changes, values) =>
          withEditErrors(() => save.mutateAsync({ id: job.id, items: resumeItems(rows, row.resume_criteria_id, values) })),
        updateSuccessMessage: (row) => `Saved “${row.question}”.`,
      }
    : undefined

  const rowActions: DataTableRowAction<JobResumeCriteria>[] | undefined = editable
    ? [
        {
          id: 'clear',
          label: 'Clear',
          icon: <TrashIcon />,
          variant: 'danger',
          visible: (row) => row.is_set,
          onClick: async (row) => {
            try {
              await save.mutateAsync({ id: job.id, items: resumeItems(rows, row.resume_criteria_id, null) })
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
          Used to shortlist candidates from their resumes. Criteria come from{' '}
          <span className="font-medium text-slate-700">{job.resume_criteria_group.code}</span>.{' '}
          {editable
            ? missing > 0
              ? `${missing} of ${rows.length} still need an expected answer before sending for approval.`
              : 'All set.'
            : 'They can only be changed while the job is a draft.'}
        </p>
        {hasWeights && (
          <p
            role="status"
            className={cn('rounded-full px-3 py-1 text-sm font-medium', total === 100 ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700')}
          >
            Resume weightages: {total} / 100
          </p>
        )}
      </div>
      <PassMark key={job.id} job={job} />
      <DataTable
        caption="Resume criteria"
        columns={columns}
        data={rows}
        getRowId={(row) => String(row.resume_criteria_id)}
        getRowLabel={(row) => row.question}
        loading={save.isPending}
        emptyMessage="This group has no criteria yet."
        editing={editing}
        rowActions={rowActions}
      />
    </div>
  )
}
