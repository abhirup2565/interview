import { approverOptions, decodeTarget, encodeTarget } from '@/features/authorisation/approver-options'
import type { Authoriser, AuthoriserGroup } from '@/services/api/authorisation'

const audit = { created_by: 'X', created_at: '2026-11-01T00:00:00', modified_by: null, modified_at: null }

describe('approver options', () => {
  it('lists groups with their active count, then people', () => {
    const groups = [{ id: 3, code: 'HR_MANAGERS', description: null, members: [], active_member_count: 2, ...audit }] as AuthoriserGroup[]
    const people = [
      { id: 5, employee_id: 'E5', name: 'Asha', department: 'PMO', is_active: true, ...audit },
      { id: 6, employee_id: 'E6', name: 'Ravi', department: 'PMO', is_active: false, ...audit },
    ] as Authoriser[]
    expect(approverOptions(groups, people)).toEqual([
      { label: 'Group · HR_MANAGERS (2 active)', value: 'g:3' },
      { label: 'Person · Asha (E5)', value: 'a:5' },
      { label: 'Person · Ravi (E6) – inactive', value: 'a:6' },
    ])
  })

  it('encodes a step and decodes a value back into the API body', () => {
    expect(encodeTarget({ is_group: true, authoriser_group_id: 3, authoriser_id: null })).toBe('g:3')
    expect(encodeTarget({ is_group: false, authoriser_group_id: null, authoriser_id: 5 })).toBe('a:5')
    expect(decodeTarget('g:3')).toEqual({ is_group: true, authoriser_group_id: 3 })
    expect(decodeTarget('a:5')).toEqual({ is_group: false, authoriser_id: 5 })
  })

  it('rejects anything else', () => {
    for (const value of [null, '', 'g:', 'x:1', 'g:0', 'a:-1', 'g:1.5', 3]) expect(decodeTarget(value)).toBeNull()
  })
})
