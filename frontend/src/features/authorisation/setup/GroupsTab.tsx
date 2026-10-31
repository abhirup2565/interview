import { useMemo, useState } from 'react'

import {
  createDataTableColumnHelper,
  DataTable,
  dataTableRowClass,
  type DataTableEditingConfig,
  type DataTableRowAction,
} from '@/components/data-table'
import { TrashIcon } from '@/features/role-access/components'
import {
  useAddGroupMember,
  useAuthorisers,
  useAuthoriserGroups,
  useCreateGroup,
  useDeleteGroup,
  useRemoveGroupMember,
  useUpdateGroup,
} from '@/features/authorisation/hooks'
import { friendlyError, isForbidden, withEditErrors } from '@/lib/api-errors'
import type { AuthoriserGroup, AuthoriserGroupMember } from '@/services/api/authorisation'

const CODE_PATTERN = /^[A-Za-z][A-Za-z0-9_]*$/
const codeRule = (value: unknown) =>
  typeof value === 'string' && !CODE_PATTERN.test(value) ? 'Use letters, digits and _ (e.g. HR_MANAGERS)' : undefined

// ---------- Groups ----------

const groupHelper = createDataTableColumnHelper<AuthoriserGroup>()
const groupColumns = groupHelper.columns([
  groupHelper.accessor('code', {
    header: 'Group',
    cell: (context) => <span className="font-medium">{context.getValue()}</span>,
    meta: { editor: { type: 'text', required: true, maxLength: 50, placeholder: 'e.g. HR_MANAGERS', validate: codeRule } },
  }),
  groupHelper.accessor('description', {
    header: 'Description',
    meta: { wrap: true, editor: { type: 'text', maxLength: 255, placeholder: 'Optional' } },
  }),
  groupHelper.accessor((row) => row.members.length, { id: 'members', header: 'Members', meta: { align: 'right' } }),
  groupHelper.accessor('active_member_count', {
    header: 'Can approve',
    meta: {
      align: 'right',
      badge: {
        enabled: true,
        // No active members: requests using this group can't start.
        variant: ({ value }) => (Number(value) > 0 ? 'success' : 'danger'),
        label: ({ value }) => (Number(value) > 0 ? `${String(value)} active` : 'Nobody'),
      },
    },
  }),
])

// ---------- Members ----------

const memberHelper = createDataTableColumnHelper<AuthoriserGroupMember>()

function buildMemberColumns(options: { label: string; value: number }[]) {
  return memberHelper.columns([
    memberHelper.accessor('name', {
      header: 'Member',
      cell: ({ row }) => (
        <span className="flex flex-col">
          <span className="font-medium">{row.original.name}</span>
          <span className="font-mono text-xs text-slate-500">{row.original.employee_id}</span>
        </span>
      ),
      meta: {
        editor: {
          type: 'select',
          field: 'authoriser_id',
          label: 'Authoriser',
          required: true,
          options,
          placeholder: options.length ? 'Select authoriser…' : 'Everyone is already a member',
        },
      },
    }),
    memberHelper.accessor('department', { header: 'Department' }),
    memberHelper.accessor('is_active', {
      header: 'Can approve',
      meta: {
        badge: {
          enabled: true,
          variant: ({ value }) => (value ? 'success' : 'default'),
          label: ({ value }) => (value ? 'Active' : 'Inactive'),
        },
      },
    }),
  ])
}

function GroupMembers({ group }: { group: AuthoriserGroup }) {
  const authorisers = useAuthorisers()
  const add = useAddGroupMember()
  const remove = useRemoveGroupMember()

  const options = useMemo(() => {
    const inGroup = new Set(group.members.map((member) => member.authoriser_id))
    return (authorisers.data ?? [])
      .filter((authoriser) => !inGroup.has(authoriser.id))
      .map((authoriser) => ({
        label: `${authoriser.name} (${authoriser.employee_id})${authoriser.is_active ? '' : ' – inactive'}`,
        value: authoriser.id,
      }))
  }, [authorisers.data, group.members])
  const columns = useMemo(() => buildMemberColumns(options), [options])

  const editing: DataTableEditingConfig<AuthoriserGroupMember> = {
    addLabel: 'Add member',
    onCreate: (values) =>
      withEditErrors(() => add.mutateAsync({ groupId: group.id, authoriserId: Number(values.authoriser_id) })),
    createSuccessMessage: () => 'Member added.',
  }
  const rowActions: DataTableRowAction<AuthoriserGroupMember>[] = [
    {
      id: 'remove',
      label: 'Remove from group',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Remove from group?',
        message: (row) => `${row.name} will no longer approve ${group.code} steps.`,
        confirmLabel: 'Remove',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync({ groupId: group.id, authoriserId: row.authoriser_id })
        } catch (error) {
          throw new Error(friendlyError(error, 'change group members'), { cause: error })
        }
      },
    },
  ]

  return (
    <section aria-labelledby="group-members-title" className="space-y-3">
      <div>
        <h3 id="group-members-title" className="text-base font-semibold text-slate-900">
          Members of {group.code}
        </h3>
        <p className="text-sm text-slate-500">Any one active member can approve a step that uses this group.</p>
      </div>
      {group.active_member_count === 0 && (
        <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Nobody in this group can approve right now, so requests whose template uses it can't start.
        </p>
      )}
      <DataTable
        caption={`Members of ${group.code}`}
        columns={columns}
        data={group.members}
        getRowId={(row) => String(row.authoriser_id)}
        getRowLabel={(row) => row.name}
        emptyMessage="No members yet. Use “Add member”."
        editing={editing}
        rowActions={rowActions}
      />
    </section>
  )
}

export function GroupsTab() {
  const groups = useAuthoriserGroups()
  const create = useCreateGroup()
  const update = useUpdateGroup()
  const remove = useDeleteGroup()
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const data = useMemo(() => groups.data ?? [], [groups.data])
  const selected = data.find((group) => group.id === selectedId) ?? data[0]

  const editing: DataTableEditingConfig<AuthoriserGroup> = {
    addLabel: 'Add group',
    // Select the new one, so its members show right away.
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
    createSuccessMessage: (values) => `Group ${String(values.code).toUpperCase()} created. Add its members below.`,
  }
  const rowActions: DataTableRowAction<AuthoriserGroup>[] = [
    {
      id: 'delete',
      label: 'Delete',
      icon: <TrashIcon />,
      variant: 'danger',
      requiresConfirmation: {
        title: 'Delete group?',
        message: (row) => `${row.code} and its memberships will be deleted. Groups used by a template can't be deleted.`,
        confirmLabel: 'Delete group',
      },
      onClick: async (row) => {
        try {
          await remove.mutateAsync(row.id)
        } catch (error) {
          throw new Error(friendlyError(error, 'delete groups'), { cause: error })
        }
      },
    },
  ]

  const failed = groups.isError ? groups.error : null
  return (
    <div className="space-y-8">
      <DataTable
        caption="Authoriser groups"
        columns={groupColumns}
        data={data}
        getRowId={(row) => String(row.id)}
        getRowLabel={(row) => row.code}
        getRowClassName={(row) => (row.id === selected?.id ? dataTableRowClass.highlight : undefined)}
        onRowClick={(row) => setSelectedId(row.id)}
        loading={groups.isFetching}
        error={failed ? friendlyError(failed, 'view authoriser groups') : undefined}
        onRetry={failed && !isForbidden(failed) ? () => void groups.refetch() : undefined}
        enableSorting
        enableGlobalSearch
        searchPlaceholder="Search groups"
        emptyMessage="No groups yet. Use “Add group”."
        editing={editing}
        rowActions={rowActions}
      />
      {selected && <GroupMembers key={selected.id} group={selected} />}
    </div>
  )
}
