import type { DataTableEditorOption } from '@/components/data-table'
import type { Authoriser, AuthoriserGroup, StepTarget } from '@/services/api/authorisation'

/**
 * A step is approved by a group or by one person. The steps table edits both
 * with a single select whose values are "g:<group id>" or "a:<authoriser id>".
 */
export function approverOptions(groups: AuthoriserGroup[], authorisers: Authoriser[]): DataTableEditorOption[] {
  return [
    ...groups.map((group) => ({
      label: `Group · ${group.code} (${group.active_member_count} active)`,
      value: `g:${group.id}`,
    })),
    ...authorisers.map((authoriser) => ({
      label: `Person · ${authoriser.name} (${authoriser.employee_id})${authoriser.is_active ? '' : ' – inactive'}`,
      value: `a:${authoriser.id}`,
    })),
  ]
}

/** The select value for a step's current approver. */
export function encodeTarget(step: {
  is_group: boolean
  authoriser_group_id: number | null
  authoriser_id: number | null
}): string | null {
  if (step.is_group) return step.authoriser_group_id ? `g:${step.authoriser_group_id}` : null
  return step.authoriser_id ? `a:${step.authoriser_id}` : null
}

/** The API body for a select value, or null if it isn't one of ours. */
export function decodeTarget(value: unknown): StepTarget | null {
  const match = typeof value === 'string' ? /^([ga]):(\d+)$/.exec(value) : null
  if (!match) return null
  const id = Number(match[2])
  if (!Number.isSafeInteger(id) || id <= 0) return null
  return match[1] === 'g' ? { is_group: true, authoriser_group_id: id } : { is_group: false, authoriser_id: id }
}
