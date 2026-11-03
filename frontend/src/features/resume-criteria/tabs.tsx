import { useMemo, useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  dataTableRowClass,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { CRITERIA_TYPE_LABELS } from '@/features/jobs/criteria'
import {
  useAddResumeGroupCriterion,
  useCreateResumeCategory,
  useCreateResumeCriterion,
  useCreateResumeGroup,
  useDeleteResumeCategory,
  useDeleteResumeCriterion,
  useDeleteResumeGroup,
  useRemoveResumeGroupCriterion,
  useReorderResumeGroup,
  useResumeCategories,
  useResumeCriteria,
  useResumeGroups,
  useUpdateResumeCategory,
  useUpdateResumeCriterion,
  useUpdateResumeGroup,
} from '@/features/resume-criteria/hooks'
import { DownIcon, TrashIcon, UpIcon } from '@/features/role-access/components'
import { friendlyError, withEditErrors } from '@/lib/api-errors'
import { deleteAction, moved, tableError } from '@/lib/table-actions'
import type { SelectionCriteriaType } from '@/services/api/questionBank'
import type {
  ResumeCategory,
  ResumeCriterion,
  ResumeCriterionChanges,
  ResumeGroup,
  ResumeGroupItem,
} from '@/services/api/resumeCriteria'

const TYPE_OPTIONS = (Object.keys(CRITERIA_TYPE_LABELS) as SelectionCriteriaType[]).map((type) => ({
  label: CRITERIA_TYPE_LABELS[type],
  value: type,
}))
const typeBadge = {
  enabled: true,
  variant: ({ value }: { value: unknown }) => (value === 'WEIGHTED' ? ('info' as const) : ('default' as const)),
  label: ({ value }: { value: unknown }) => CRITERIA_TYPE_LABELS[value as SelectionCriteriaType],
}

// ---------- Categories ----------

const categoryHelper = createDataTableColumnHelper<ResumeCategory>()
const categoryColumns = categoryHelper.columns([
  categoryHelper.accessor('category', {
    header: 'Category',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: { editor: { type: 'text', required: true, maxLength: 100, placeholder: 'e.g. Education' } },
  }),
  categoryHelper.accessor('created_at', { header: 'Added', meta: { format: { type: 'date', dateStyle: 'medium' } } }),
])

export function CategoriesTab() {
  const categories = useResumeCategories()
  const create = useCreateResumeCategory()
  const update = useUpdateResumeCategory()
  const remove = useDeleteResumeCategory()

  const editing: DataTableEditingConfig<ResumeCategory> = {
    addLabel: 'Add category',
    onCreate: (values) => withEditErrors(() => create.mutateAsync(String(values.category))),
    onUpdate: (row, _changes, values) =>
      withEditErrors(() => update.mutateAsync({ id: row.id, category: String(values.category) })),
  }
  return (
    <DataTable
      caption="Resume criteria categories"
      columns={categoryColumns}
      data={categories.data ?? []}
      getRowId={(row) => String(row.id)}
      getRowLabel={(row) => row.category}
      loading={categories.isFetching}
      {...tableError(categories, 'view resume criteria categories')}
      enableSorting
      emptyMessage="No categories yet. Use “Add category”."
      editing={editing}
      rowActions={[
        deleteAction<ResumeCategory>({
          noun: 'category',
          name: (row) => row.category,
          run: (row) => remove.mutateAsync(row.id),
          permission: 'delete resume criteria categories',
          extra: "Categories that still have criteria can't be deleted.",
        }),
      ]}
    />
  )
}

// ---------- Criteria ----------

const criterionHelper = createDataTableColumnHelper<ResumeCriterion>()

function buildCriterionColumns(categoryOptions: { label: string; value: number }[]) {
  return criterionHelper.columns([
    criterionHelper.accessor('question', {
      header: 'Criterion',
      meta: { wrap: true, editor: { type: 'text', required: true, maxLength: 500, placeholder: 'e.g. Has a CS degree' } },
    }),
    criterionHelper.accessor('category', {
      header: 'Category',
      meta: {
        filter: {
          enabled: categoryOptions.length > 1,
          type: 'select',
          options: categoryOptions.map((option) => ({ label: option.label, value: option.label })),
          allLabel: 'All categories',
        },
        editor: {
          type: 'select',
          field: 'resume_criteria_category_id',
          label: 'Category',
          required: true,
          options: categoryOptions,
          getValue: (row) => row.resume_criteria_category_id,
          placeholder: categoryOptions.length ? 'Select category…' : 'Add a category first',
        },
      },
    }),
    criterionHelper.accessor('type', {
      header: 'Type',
      meta: {
        badge: typeBadge,
        filter: { enabled: true, type: 'select', options: TYPE_OPTIONS, allLabel: 'All types' },
        editor: { type: 'select', required: true, options: TYPE_OPTIONS, placeholder: 'Select type…' },
      },
    }),
  ])
}

export function CriteriaTab() {
  const criteria = useResumeCriteria()
  const categories = useResumeCategories()
  const create = useCreateResumeCriterion()
  const update = useUpdateResumeCriterion()
  const remove = useDeleteResumeCriterion()

  const categoryOptions = useMemo(
    () => (categories.data ?? []).map((category) => ({ label: category.category, value: category.id })),
    [categories.data],
  )
  const columns = useMemo(() => buildCriterionColumns(categoryOptions), [categoryOptions])

  const editing: DataTableEditingConfig<ResumeCriterion> = {
    addLabel: 'Add criterion',
    onCreate: (values) =>
      withEditErrors(() =>
        create.mutateAsync({
          question: String(values.question),
          type: values.type as SelectionCriteriaType,
          resume_criteria_category_id: Number(values.resume_criteria_category_id),
        }),
      ),
    onUpdate: (row, changes) => {
      const body: ResumeCriterionChanges = {}
      if (changes.question !== undefined) body.question = String(changes.question)
      if (changes.type !== undefined) body.type = changes.type as SelectionCriteriaType
      if (changes.resume_criteria_category_id !== undefined) {
        body.resume_criteria_category_id = Number(changes.resume_criteria_category_id)
      }
      return withEditErrors(() => update.mutateAsync({ id: row.id, changes: body }))
    },
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-500">
        What a candidate's resume is checked against. Each job sets its own expected answer: a min–max for Range, yes or
        no for Yes / No, and a weightage for Weighted (a job's weightages add up to 100). A criterion's type can't change
        once a job uses it.
      </p>
      <DataTable
        caption="Resume criteria"
        columns={columns}
        data={criteria.data ?? []}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.question}
        loading={criteria.isFetching}
        {...tableError(criteria, 'view resume criteria')}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search criteria"
        enablePagination
        emptyMessage="No criteria yet. Use “Add criterion”."
        editing={editing}
        rowActions={[
          deleteAction<ResumeCriterion>({
            noun: 'criterion',
            name: (row) => `“${row.question}”`,
            run: (row) => remove.mutateAsync(row.id),
            permission: 'delete resume criteria',
            extra: "Criteria in a group or used by a job can't be deleted.",
          }),
        ]}
      />
    </div>
  )
}

// ---------- Groups ----------

const CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/
const groupHelper = createDataTableColumnHelper<ResumeGroup>()
const groupColumns = groupHelper.columns([
  groupHelper.accessor('code', {
    header: 'Group',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: {
      editor: {
        type: 'text',
        required: true,
        maxLength: 50,
        placeholder: 'e.g. BACKEND_RESUME',
        validate: (value) =>
          typeof value === 'string' && !CODE_PATTERN.test(value) ? 'Use letters, digits and _ (e.g. BACKEND_RESUME)' : undefined,
      },
    },
  }),
  groupHelper.accessor('description', {
    header: 'Description',
    meta: { wrap: true, editor: { type: 'text', maxLength: 255, placeholder: 'Optional' } },
  }),
  groupHelper.accessor((row) => row.criteria.length, { id: 'count', header: 'Criteria', meta: { align: 'right' } }),
])

const itemHelper = createDataTableColumnHelper<ResumeGroupItem>()

function buildItemColumns(options: { label: string; value: number }[]) {
  return itemHelper.columns([
    itemHelper.display({ id: 'position', header: '#', size: 56, cell: ({ row }) => row.index + 1, meta: { align: 'center' } }),
    itemHelper.accessor('question', {
      header: 'Criterion',
      meta: {
        wrap: true,
        editor: {
          type: 'select',
          field: 'resume_criteria_id',
          label: 'Criterion',
          required: true,
          options,
          placeholder: options.length ? 'Select criterion…' : 'Every criterion is already in this group',
        },
      },
    }),
    itemHelper.accessor('category', { header: 'Category' }),
    itemHelper.accessor('type', { header: 'Type', meta: { badge: typeBadge } }),
  ])
}

function GroupCriteria({ group }: { group: ResumeGroup }) {
  const criteria = useResumeCriteria()
  const add = useAddResumeGroupCriterion()
  const remove = useRemoveResumeGroupCriterion()
  const reorder = useReorderResumeGroup()

  const options = useMemo(() => {
    const inGroup = new Set(group.criteria.map((item) => item.resume_criteria_id))
    return (criteria.data ?? [])
      .filter((item) => !inGroup.has(item.id))
      .map((item) => ({ label: `${item.question} (${item.category} · ${CRITERIA_TYPE_LABELS[item.type]})`, value: item.id }))
  }, [criteria.data, group.criteria])
  const columns = useMemo(() => buildItemColumns(options), [options])
  const ids = group.criteria.map((item) => item.resume_criteria_id)

  const move = async (row: ResumeGroupItem, offset: -1 | 1) => {
    const order = moved(ids, row.resume_criteria_id, offset)
    if (!order) return
    try {
      await reorder.mutateAsync({ groupId: group.id, criterionIds: order })
    } catch (error) {
      throw new Error(friendlyError(error, 'change resume criteria groups'), { cause: error })
    }
  }

  const editing: DataTableEditingConfig<ResumeGroupItem> = {
    addLabel: 'Add criterion',
    newRowPosition: 'bottom',
    onCreate: (values) =>
      withEditErrors(() => add.mutateAsync({ groupId: group.id, criterionId: Number(values.resume_criteria_id) })),
    createSuccessMessage: () => 'Criterion added at the end.',
  }
  const rowActions: DataTableRowAction<ResumeGroupItem>[] = [
    { id: 'up', label: 'Move up', icon: <UpIcon />, disabled: (row) => ids[0] === row.resume_criteria_id, onClick: (row) => move(row, -1) },
    {
      id: 'down',
      label: 'Move down',
      icon: <DownIcon />,
      disabled: (row) => ids[ids.length - 1] === row.resume_criteria_id,
      onClick: (row) => move(row, 1),
    },
    {
      id: 'remove',
      label: 'Remove from group',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Remove from group?',
        message: (row) => `“${row.question}” stays in the list of criteria; new jobs using ${group.code} won't include it.`,
        confirmLabel: 'Remove',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync({ groupId: group.id, criterionId: row.resume_criteria_id })
        } catch (error) {
          throw new Error(friendlyError(error, 'change resume criteria groups'), { cause: error })
        }
      },
    },
  ]

  return (
    <section aria-labelledby="resume-group-criteria-title" className="space-y-3">
      <div>
        <h3 id="resume-group-criteria-title" className="text-base font-semibold text-slate-900">
          Criteria in {group.code}
        </h3>
        <p className="text-sm text-slate-500">Jobs using this group set an expected answer for each of these, in this order.</p>
      </div>
      <DataTable
        caption={`Criteria in ${group.code}`}
        columns={columns}
        data={group.criteria}
        getRowId={(row) => String(row.resume_criteria_id)}
        getRowLabel={(row) => row.question}
        loading={reorder.isPending}
        emptyMessage="No criteria yet. Use “Add criterion”."
        editing={editing}
        rowActions={rowActions}
      />
    </section>
  )
}

export function GroupsTab() {
  const groups = useResumeGroups()
  const create = useCreateResumeGroup()
  const update = useUpdateResumeGroup()
  const remove = useDeleteResumeGroup()
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const data = useMemo(() => groups.data ?? [], [groups.data])
  const selected = data.find((group) => group.id === selectedId) ?? data[0]

  const editing: DataTableEditingConfig<ResumeGroup> = {
    addLabel: 'Add group',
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
    createSuccessMessage: (values) => `Group ${String(values.code).toUpperCase()} created. Add its criteria below.`,
  }

  return (
    <div className="space-y-8">
      <DataTable
        caption="Resume criteria groups"
        columns={groupColumns}
        data={data}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.code}
        getRowClassName={(row) => (row.id === selected?.id ? dataTableRowClass.highlight : undefined)}
        onRowClick={(row) => setSelectedId(row.id)}
        loading={groups.isFetching}
        {...tableError(groups, 'view resume criteria groups')}
        enableSorting
        emptyMessage="No groups yet. Use “Add group”."
        editing={editing}
        rowActions={[
          deleteAction<ResumeGroup>({
            noun: 'group',
            name: (row) => row.code,
            run: async (row) => {
              await remove.mutateAsync(row.id)
              if (row.id === selectedId) setSelectedId(null)
            },
            permission: 'delete resume criteria groups',
            extra: "Groups used by a job can't be deleted.",
          }),
        ]}
      />
      {selected && <GroupCriteria key={selected.id} group={selected} />}
    </div>
  )
}
