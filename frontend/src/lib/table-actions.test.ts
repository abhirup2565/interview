import { moved } from '@/lib/table-actions'

describe('table actions', () => {
  it('moves an id up or down, and refuses at either end', () => {
    expect(moved([1, 2, 3], 2, -1)).toEqual([2, 1, 3])
    expect(moved([1, 2, 3], 2, 1)).toEqual([1, 3, 2])
    expect(moved([1, 2, 3], 1, -1)).toBeNull()
    expect(moved([1, 2, 3], 3, 1)).toBeNull()
    expect(moved([1, 2, 3], 9, 1)).toBeNull()
  })
})
