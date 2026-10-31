import { Fragment, useMemo, useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  dataTableRowClass,
  type DataTableEditingConfig,
  type DataTableEditorOption,
  type DataTableRowAction,
} from '@/components/data-table'
import { approverOptions, decodeTarget, encodeTarget } from '@/features/authorisation/approver-options'
import {
  useAddStep,
  useAuthorisationTemplates,
  useAuthorisers,
  useAuthoriserGroups,
  useCreateTemplate,
  useDeleteTemplate,
  useRemoveStep,
  useReorderSteps,
  useUpdateStep,
  useUpdateTemplate,
} from '@/features/authorisation/hooks'
import { TrashIcon } from '@/features/role-access/components'
import { DataTableEditError } from '@/components/data-table'
import { friendlyError, isForbidden, withEditErrors } from '@/lib/api-errors'
import type { AuthorisationTemplate, TemplateStep } from '@/services/api/authorisation'

const CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/

// ---------- Templates ----------

const templateHelper = createDataTableColumnHelper<AuthorisationTemplate>()
const templateColumns = templateHelper.columns([
  templateHelper.accessor('code', {
    header: 'Template',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: {
      editor: {
        type: 'text',
        required: true,
        maxLength: 50,
        placeholder: 'e.g. JOB_PUBLISH',
        validate: (value) =>
          typeof value === 'string' && !CODE_PATTERN.test(value) ? 'Use letters, digits and _ (e.g. JOB_PUBLISH)' : undefined,
      },
    },
  }),
  templateHelper.accessor('description', {
    header: 'Description',
    meta: { wrap: true, editor: { type: 'text', maxLength: 255, placeholder: 'Optional' } },
  }),
  templateHelper.accessor((row) => row.steps.map((step) => step.approver_label).join(' → '), {
    id: 'chain',
    header: 'Approval chain',
    enableSorting: false,
    meta: { wrap: true },
  }),
])

// ---------- Steps ----------

const stepHelper = createDataTableColumnHelper<TemplateStep>()

function buildStepColumns(options: DataTableEditorOption[]) {
  return stepHelper.columns([
    stepHelper.accessor('step_no', { header: 'Step', size: 64, meta: { align: 'center' } }),
    stepHelper.accessor('approver_label', {
      header: 'Approved by',
      cell: (context) => <span className="font-medium">{context.getValue()}</span>,
      meta: {
        // One select for both kinds: "g:<group id>" or "a:<authoriser id>".
        editor: {
          type: 'select',
          field: 'target',
          label: 'Approver',
          required: true,
          options,
          getValue: (row) => encodeTarget(row),
          placeholder: 'Select a group or person…',
        },
      },
    }),
    stepHelper.accessor((row) => (row.is_group ? 'Group – any one member' : 'One person'), {
      id: 'kind',
      header: 'Who decides',
    }),
  ])
}

function targetFrom(value: unknown) {
  const target = decodeTarget(value)
  if (!target) throw new DataTableEditError('Choose a group or person.', { target: 'Choose a group or person' })
  return target
}

function UpIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" width="16" height="16" aria-hidden="true">
      <path d="m5 12 5-5 5 5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function DownIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" width="16" height="16" aria-hidden="true">
      <path d="m5 8 5 5 5-5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function TemplateSteps({ template }: { template: AuthorisationTemplate }) {
  const groups = useAuthoriserGroups()
  const authorisers = useAuthorisers()
  const addStep = useAddStep()
  const updateStep = useUpdateStep()
  const removeStep = useRemoveStep()
  const reorder = useReorderSteps()

  const options = useMemo(
    () => approverOptions(groups.data ?? [], authorisers.data ?? []),
    [groups.data, authorisers.data],
  )
  const columns = useMemo(() => buildStepColumns(options), [options])
  const steps = template.steps

  const move = async (step: TemplateStep, offset: -1 | 1) => {
    const ids = steps.map((item) => item.id)
    const from = ids.indexOf(step.id)
    const to = from + offset
    if (to < 0 || to >= ids.length) return
    ;[ids[from], ids[to]] = [ids[to]!, ids[from]!]
    try {
      await reorder.mutateAsync({ templateId: template.id, stepIds: ids })
    } catch (error) {
      throw new Error(friendlyError(error, 'change templates'), { cause: error })
    }
  }

  const editing: DataTableEditingConfig<TemplateStep> = {
    addLabel: 'Add step',
    newRowPosition: 'bottom',
    onCreate: (values) =>
      withEditErrors(() => addStep.mutateAsync({ templateId: template.id, target: targetFrom(values.target) })),
    onUpdate: (row, _changes, values) =>
      withEditErrors(() =>
        updateStep.mutateAsync({ templateId: template.id, stepId: row.id, target: targetFrom(values.target) }),
      ),
    createSuccessMessage: () => 'Step added at the end.',
    updateSuccessMessage: (row) => `Step ${row.step_no} updated.`,
  }

  const rowActions: DataTableRowAction<TemplateStep>[] = [
    {
      id: 'up',
      label: 'Move up',
      icon: <UpIcon />,
      disabled: (row) => row.step_no === 1,
      onClick: (row) => move(row, -1),
    },
    {
      id: 'down',
      label: 'Move down',
      icon: <DownIcon />,
      disabled: (row) => row.step_no === steps.length,
      onClick: (row) => move(row, 1),
    },
    {
      id: 'remove',
      label: 'Remove step',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Remove step?',
        message: (row) => `Step ${row.step_no} (${row.approver_label}) will be removed; later steps move up.`,
        confirmLabel: 'Remove',
      },
      onClick: async (row) => {
        try {
          await removeStep.mutateAsync({ templateId: template.id, stepId: row.id })
        } catch (error) {
          throw new Error(friendlyError(error, 'change templates'), { cause: error })
        }
      },
    },
  ]

  return (
    <section aria-labelledby="template-steps-title" className="space-y-3">
      <div>
        <h3 id="template-steps-title" className="text-base font-semibold text-slate-900">
          Steps of {template.code}
        </h3>
        <p className="text-sm text-slate-500">
          Steps run in order. Changes apply to new requests only; requests in progress keep their steps.
        </p>
      </div>
      {steps.length > 0 ? (
        <ol aria-label="Approval chain" className="flex flex-wrap items-center gap-2 text-sm">
          {steps.map((step, index) => (
            <Fragment key={step.id}>
              {index > 0 && (
                <li aria-hidden="true" className="text-slate-400">
                  →
                </li>
              )}
              <li className="rounded-full bg-brand-50 px-3 py-1 font-medium text-brand-700">
                {step.step_no}. {step.approver_label}
              </li>
            </Fragment>
          ))}
        </ol>
      ) : (
        <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          This template has no steps, so requests can't use it yet.
        </p>
      )}
      <DataTable
        caption={`Steps of ${template.code}`}
        columns={columns}
        data={steps}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => `step ${row.step_no}`}
        loading={reorder.isPending}
        emptyMessage="No steps yet. Use “Add step”."
        editing={editing}
        rowActions={rowActions}
      />
    </section>
  )
}

export function TemplatesTab() {
  const templates = useAuthorisationTemplates()
  const create = useCreateTemplate()
  const update = useUpdateTemplate()
  const remove = useDeleteTemplate()
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const data = useMemo(() => templates.data ?? [], [templates.data])
  const selected = data.find((template) => template.id === selectedId) ?? data[0]

  const editing: DataTableEditingConfig<AuthorisationTemplate> = {
    addLabel: 'Add template',
    // Select the new one, so its steps show right away.
    onCreate: async (values) => {
      const created = await withEditErrors(() =>
        create.mutateAsync({ code: String(values.code), description: (values.description as string | null) ?? null }),
      )
      setSelectedId(created.id)
    },
    onUpdate: (row, changes) =>
      withEditErrors(() =>
        update.mutateAsync({ id: row.id, changes: changes as { code?: string; description?: string | null } }),
      ),
    createSuccessMessage: (values) => `Template ${String(values.code).toUpperCase()} created. Add its steps below.`,
  }
  const rowActions: DataTableRowAction<AuthorisationTemplate>[] = [
    {
      id: 'delete',
      label: 'Delete',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Delete template?',
        message: (row) => `${row.code} and its steps will be deleted. Templates with approval history can't be deleted.`,
        confirmLabel: 'Delete template',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync(row.id)
          if (row.id === selectedId) setSelectedId(null)
        } catch (error) {
          throw new Error(friendlyError(error, 'delete templates'), { cause: error })
        }
      },
    },
  ]

  const failed = templates.isError ? templates.error : null
  return (
    <div className="space-y-8">
      <DataTable
        caption="Approval templates"
        columns={templateColumns}
        data={data}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.code}
        getRowClassName={(row) => (row.id === selected?.id ? dataTableRowClass.highlight : undefined)}
        onRowClick={(row) => setSelectedId(row.id)}
        loading={templates.isFetching}
        error={failed ? friendlyError(failed, 'view approval templates') : undefined}
        onRetry={failed && !isForbidden(failed) ? () => void templates.refetch() : undefined}
        enableSorting
        emptyMessage="No templates yet. Use “Add template”."
        editing={editing}
        rowActions={rowActions}
      />
      {selected && <TemplateSteps key={selected.id} template={selected} />}
    </div>
  )
}
