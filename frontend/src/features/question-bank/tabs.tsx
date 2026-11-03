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
  useAddGroupQuestion,
  useCreateCategory,
  useCreateCriterion,
  useCreateQuestion,
  useCreateQuestionGroup,
  useDeleteCategory,
  useDeleteCriterion,
  useDeleteQuestion,
  useDeleteQuestionGroup,
  useQuestionCategories,
  useQuestionGroups,
  useQuestions,
  useRemoveGroupQuestion,
  useReorderGroupQuestions,
  useSelectionCriteria,
  useUpdateCategory,
  useUpdateCriterion,
  useUpdateQuestion,
  useUpdateQuestionGroup,
} from '@/features/question-bank/hooks'
import { DownIcon, TrashIcon, UpIcon } from '@/features/role-access/components'
import { friendlyError, withEditErrors } from '@/lib/api-errors'
import { deleteAction, moved, tableError } from '@/lib/table-actions'
import type {
  GroupQuestion,
  Question,
  QuestionCategory,
  QuestionGroup,
  SelectionCriteriaType,
  SelectionCriterion,
} from '@/services/api/questionBank'

// ---------- Categories ----------

const categoryHelper = createDataTableColumnHelper<QuestionCategory>()
const categoryColumns = categoryHelper.columns([
  categoryHelper.accessor('category', {
    header: 'Category',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: { editor: { type: 'text', required: true, maxLength: 100, placeholder: 'e.g. Experience' } },
  }),
  categoryHelper.accessor('created_at', { header: 'Added', meta: { format: { type: 'date', dateStyle: 'medium' } } }),
])

export function CategoriesTab() {
  const categories = useQuestionCategories()
  const create = useCreateCategory()
  const update = useUpdateCategory()
  const remove = useDeleteCategory()

  const editing: DataTableEditingConfig<QuestionCategory> = {
    addLabel: 'Add category',
    onCreate: (values) => withEditErrors(() => create.mutateAsync(String(values.category))),
    onUpdate: (row, _changes, values) =>
      withEditErrors(() => update.mutateAsync({ id: row.id, category: String(values.category) })),
  }
  return (
    <DataTable
      caption="Question categories"
      columns={categoryColumns}
      data={categories.data ?? []}
      getRowId={(row) => String(row.id)}
      getRowLabel={(row) => row.category}
      loading={categories.isFetching}
      {...tableError(categories, 'view question categories')}
      enableSorting
      emptyMessage="No categories yet. Use “Add category”."
      editing={editing}
      rowActions={[
        deleteAction<QuestionCategory>({
          noun: 'category',
          name: (row) => row.category,
          run: (row) => remove.mutateAsync(row.id),
          permission: 'delete categories',
          extra: "Categories that still have questions can't be deleted.",
        }),
      ]}
    />
  )
}

// ---------- Questions ----------

const questionHelper = createDataTableColumnHelper<Question>()

function buildQuestionColumns(categoryOptions: { label: string; value: number }[]) {
  return questionHelper.columns([
    questionHelper.accessor('question', {
      header: 'Question',
      meta: { wrap: true, editor: { type: 'text', required: true, maxLength: 500, placeholder: 'e.g. Is relocation offered?' } },
    }),
    questionHelper.accessor('category', {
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
          field: 'question_category_id',
          label: 'Category',
          required: true,
          options: categoryOptions,
          getValue: (row) => row.question_category_id,
          placeholder: categoryOptions.length ? 'Select category…' : 'Add a category first',
        },
      },
    }),
  ])
}

export function QuestionsTab() {
  const questions = useQuestions()
  const categories = useQuestionCategories()
  const create = useCreateQuestion()
  const update = useUpdateQuestion()
  const remove = useDeleteQuestion()

  const categoryOptions = useMemo(
    () => (categories.data ?? []).map((category) => ({ label: category.category, value: category.id })),
    [categories.data],
  )
  const columns = useMemo(() => buildQuestionColumns(categoryOptions), [categoryOptions])

  const editing: DataTableEditingConfig<Question> = {
    addLabel: 'Add question',
    onCreate: (values) =>
      withEditErrors(() =>
        create.mutateAsync({ question: String(values.question), question_category_id: Number(values.question_category_id) }),
      ),
    onUpdate: (row, changes) =>
      withEditErrors(() =>
        update.mutateAsync({
          id: row.id,
          changes: {
            question: changes.question === undefined ? undefined : String(changes.question),
            question_category_id:
              changes.question_category_id === undefined ? undefined : Number(changes.question_category_id),
          },
        }),
      ),
  }
  return (
    <DataTable
      caption="Questions"
      columns={columns}
      data={questions.data ?? []}
      getRowId={(row) => String(row.id)}
      getRowLabel={(row) => row.question}
      loading={questions.isFetching}
      {...tableError(questions, 'view questions')}
      enableSorting
      enableGlobalSearch
      searchPlaceholder="Search questions"
      enablePagination
      emptyMessage="No questions yet. Use “Add question”."
      editing={editing}
      rowActions={[
        deleteAction<Question>({
          noun: 'question',
          name: (row) => `“${row.question}”`,
          run: (row) => remove.mutateAsync(row.id),
          permission: 'delete questions',
          extra: "Questions in a group or answered by a job can't be deleted.",
        }),
      ]}
    />
  )
}

// ---------- Groups ----------

const CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/
const groupHelper = createDataTableColumnHelper<QuestionGroup>()
const groupColumns = groupHelper.columns([
  groupHelper.accessor('code', {
    header: 'Group',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: {
      editor: {
        type: 'text',
        required: true,
        maxLength: 50,
        placeholder: 'e.g. BACKEND_SCREENING',
        validate: (value) =>
          typeof value === 'string' && !CODE_PATTERN.test(value) ? 'Use letters, digits and _ (e.g. BACKEND_SCREENING)' : undefined,
      },
    },
  }),
  groupHelper.accessor('description', {
    header: 'Description',
    meta: { wrap: true, editor: { type: 'text', maxLength: 255, placeholder: 'Optional' } },
  }),
  groupHelper.accessor((row) => row.questions.length, { id: 'count', header: 'Questions', meta: { align: 'right' } }),
])

const linkHelper = createDataTableColumnHelper<GroupQuestion>()

function buildLinkColumns(options: { label: string; value: number }[]) {
  return linkHelper.columns([
    linkHelper.display({
      id: 'position',
      header: '#',
      size: 56,
      cell: ({ row }) => row.index + 1,
      meta: { align: 'center' },
    }),
    linkHelper.accessor('question', {
      header: 'Question',
      meta: {
        wrap: true,
        editor: {
          type: 'select',
          field: 'question_id',
          label: 'Question',
          required: true,
          options,
          placeholder: options.length ? 'Select question…' : 'Every question is already in this group',
        },
      },
    }),
    linkHelper.accessor('category', { header: 'Category' }),
  ])
}

function GroupQuestions({ group }: { group: QuestionGroup }) {
  const questions = useQuestions()
  const add = useAddGroupQuestion()
  const remove = useRemoveGroupQuestion()
  const reorder = useReorderGroupQuestions()

  const options = useMemo(() => {
    const inGroup = new Set(group.questions.map((item) => item.question_id))
    return (questions.data ?? [])
      .filter((question) => !inGroup.has(question.id))
      .map((question) => ({ label: `${question.question} (${question.category})`, value: question.id }))
  }, [questions.data, group.questions])
  const columns = useMemo(() => buildLinkColumns(options), [options])
  const ids = group.questions.map((item) => item.question_id)

  const move = async (row: GroupQuestion, offset: -1 | 1) => {
    const order = moved(ids, row.question_id, offset)
    if (!order) return
    try {
      await reorder.mutateAsync({ groupId: group.id, questionIds: order })
    } catch (error) {
      throw new Error(friendlyError(error, 'change question groups'), { cause: error })
    }
  }

  const editing: DataTableEditingConfig<GroupQuestion> = {
    addLabel: 'Add question',
    newRowPosition: 'bottom',
    onCreate: (values) =>
      withEditErrors(() => add.mutateAsync({ groupId: group.id, questionId: Number(values.question_id) })),
    createSuccessMessage: () => 'Question added at the end.',
  }
  const rowActions: DataTableRowAction<GroupQuestion>[] = [
    { id: 'up', label: 'Move up', icon: <UpIcon />, disabled: (row) => ids[0] === row.question_id, onClick: (row) => move(row, -1) },
    {
      id: 'down',
      label: 'Move down',
      icon: <DownIcon />,
      disabled: (row) => ids[ids.length - 1] === row.question_id,
      onClick: (row) => move(row, 1),
    },
    {
      id: 'remove',
      label: 'Remove from group',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Remove from group?',
        message: (row) => `“${row.question}” stays in the question bank; jobs using ${group.code} won't ask it any more.`,
        confirmLabel: 'Remove',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync({ groupId: group.id, questionId: row.question_id })
        } catch (error) {
          throw new Error(friendlyError(error, 'change question groups'), { cause: error })
        }
      },
    },
  ]

  return (
    <section aria-labelledby="group-questions-title" className="space-y-3">
      <div>
        <h3 id="group-questions-title" className="text-base font-semibold text-slate-900">
          Questions in {group.code}
        </h3>
        <p className="text-sm text-slate-500">Jobs using this group answer these questions, in this order.</p>
      </div>
      <DataTable
        caption={`Questions in ${group.code}`}
        columns={columns}
        data={group.questions}
        getRowId={(row) => String(row.question_id)}
        getRowLabel={(row) => row.question}
        loading={reorder.isPending}
        emptyMessage="No questions yet. Use “Add question”."
        editing={editing}
        rowActions={rowActions}
      />
    </section>
  )
}

export function GroupsTab() {
  const groups = useQuestionGroups()
  const create = useCreateQuestionGroup()
  const update = useUpdateQuestionGroup()
  const remove = useDeleteQuestionGroup()
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const data = useMemo(() => groups.data ?? [], [groups.data])
  const selected = data.find((group) => group.id === selectedId) ?? data[0]

  const editing: DataTableEditingConfig<QuestionGroup> = {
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
    createSuccessMessage: (values) => `Group ${String(values.code).toUpperCase()} created. Add its questions below.`,
  }

  return (
    <div className="space-y-8">
      <DataTable
        caption="Question groups"
        columns={groupColumns}
        data={data}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.code}
        getRowClassName={(row) => (row.id === selected?.id ? dataTableRowClass.highlight : undefined)}
        onRowClick={(row) => setSelectedId(row.id)}
        loading={groups.isFetching}
        {...tableError(groups, 'view question groups')}
        enableSorting
        emptyMessage="No groups yet. Use “Add group”."
        editing={editing}
        rowActions={[
          deleteAction<QuestionGroup>({
            noun: 'group',
            name: (row) => row.code,
            run: async (row) => {
              await remove.mutateAsync(row.id)
              if (row.id === selectedId) setSelectedId(null)
            },
            permission: 'delete question groups',
            extra: "Groups used by a job can't be deleted.",
          }),
        ]}
      />
      {selected && <GroupQuestions key={selected.id} group={selected} />}
    </div>
  )
}

// ---------- Selection criteria ----------

const TYPE_OPTIONS = (Object.keys(CRITERIA_TYPE_LABELS) as SelectionCriteriaType[]).map((type) => ({
  label: CRITERIA_TYPE_LABELS[type],
  value: type,
}))
const criteriaHelper = createDataTableColumnHelper<SelectionCriterion>()
const criteriaColumns = criteriaHelper.columns([
  criteriaHelper.accessor('question', {
    header: 'Criterion',
    meta: { wrap: true, editor: { type: 'text', required: true, maxLength: 500, placeholder: 'e.g. Years of Python' } },
  }),
  criteriaHelper.accessor('type', {
    header: 'Type',
    meta: {
      badge: {
        enabled: true,
        variant: ({ value }) => (value === 'WEIGHTED' ? 'info' : 'default'),
        label: ({ value }) => CRITERIA_TYPE_LABELS[value as SelectionCriteriaType],
      },
      filter: { enabled: true, type: 'select', options: TYPE_OPTIONS, allLabel: 'All types' },
      editor: { type: 'select', required: true, options: TYPE_OPTIONS, placeholder: 'Select type…' },
    },
  }),
])

export function CriteriaTab() {
  const criteria = useSelectionCriteria()
  const create = useCreateCriterion()
  const update = useUpdateCriterion()
  const remove = useDeleteCriterion()

  const editing: DataTableEditingConfig<SelectionCriterion> = {
    addLabel: 'Add criterion',
    onCreate: (values) =>
      withEditErrors(() =>
        create.mutateAsync({ question: String(values.question), type: values.type as SelectionCriteriaType }),
      ),
    onUpdate: (row, changes) =>
      withEditErrors(() =>
        update.mutateAsync({ id: row.id, changes: changes as { question?: string; type?: SelectionCriteriaType } }),
      ),
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-500">
        Weighted criteria are scored and their weightages add up to 100 on each job. Range and Yes / No criteria are
        checked against the job's expected answer. A criterion's type can't change once a job uses it.
      </p>
      <DataTable
        caption="Selection criteria"
        columns={criteriaColumns}
        data={criteria.data ?? []}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.question}
        loading={criteria.isFetching}
        {...tableError(criteria, 'view selection criteria')}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search criteria"
        emptyMessage="No criteria yet. Use “Add criterion”."
        editing={editing}
        rowActions={[
          deleteAction<SelectionCriterion>({
            noun: 'criterion',
            name: (row) => `“${row.question}”`,
            run: (row) => remove.mutateAsync(row.id),
            permission: 'delete selection criteria',
            extra: "Criteria used by a job can't be deleted.",
          }),
        ]}
      />
    </div>
  )
}
