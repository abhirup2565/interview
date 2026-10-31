import {
  createDuplicatePayload,
  createTemporaryId,
  deepCopy,
  insertRow,
} from '@/components/data-table/data-table.duplicate'

class Money {
  constructor(public amount: number) {}
}

function makeOrder() {
  return {
    id: 'po-1',
    number: 'PO-001',
    createdAt: new Date('2026-01-05T10:00:00Z'),
    audit: { createdBy: 'ana', updatedBy: 'raj', note: 'keep me' },
    lines: [
      { id: 'l1', sku: 'A', qty: 2 },
      { id: 'l2', sku: 'B', qty: 1 },
    ],
    tags: new Set(['urgent']),
    meta: new Map([['source', { system: 'erp' }]]),
    total: new Money(500),
  }
}

describe('deepCopy', () => {
  it('copies nested objects, arrays, Dates, Maps and Sets into new instances', () => {
    const original = makeOrder()
    const copy = deepCopy(original)

    expect(copy).toEqual(original)
    expect(copy.audit).not.toBe(original.audit)
    expect(copy.lines).not.toBe(original.lines)
    expect(copy.lines[0]).not.toBe(original.lines[0])
    expect(copy.createdAt).not.toBe(original.createdAt)
    expect(copy.createdAt).toBeInstanceOf(Date)
    expect(copy.createdAt.getTime()).toBe(original.createdAt.getTime())
    expect(copy.tags).not.toBe(original.tags)
    expect(copy.meta.get('source')).not.toBe(original.meta.get('source'))
  })

  it('shares class instances by reference (documented)', () => {
    const original = makeOrder()
    expect(deepCopy(original).total).toBe(original.total)
  })
})

describe('createDuplicatePayload', () => {
  it('removes top-level, nested and per-array-element fields', () => {
    const copy = createDuplicatePayload(makeOrder(), ['id', 'createdAt', 'audit.createdBy', 'audit.updatedBy', 'lines.id'])
    expect(copy).not.toHaveProperty('id')
    expect(copy).not.toHaveProperty('createdAt')
    expect(copy.audit).toEqual({ note: 'keep me' })
    expect(copy.lines).toEqual([
      { sku: 'A', qty: 2 },
      { sku: 'B', qty: 1 },
    ])
    expect(copy.number).toBe('PO-001')
  })

  it('never changes the original', () => {
    const original = makeOrder()
    const snapshot = deepCopy(original)
    const copy = createDuplicatePayload(original, ['id', 'audit.createdBy', 'lines.id'])
    copy.lines![0]!.qty = 99
    copy.audit!.note = 'changed'

    expect(original).toEqual(snapshot)
    expect(original.lines[0]).toHaveProperty('id', 'l1')
  })

  it('ignores paths that do not exist and empty paths', () => {
    const copy = createDuplicatePayload({ a: 1, b: { c: 2 } }, ['x', 'b.y.z', '', 'a.deeper'])
    expect(copy).toEqual({ a: 1, b: { c: 2 } })
  })
})

describe('createTemporaryId', () => {
  it('creates distinct ids with the prefix', () => {
    const ids = new Set(Array.from({ length: 50 }, () => createTemporaryId('rec')))
    expect(ids.size).toBe(50)
    for (const id of ids) expect(id.startsWith('rec-')).toBe(true)
  })
})

describe('insertRow', () => {
  const rows = [{ id: 'a' }, { id: 'b' }, { id: 'c' }]
  const getId = (row: { id: string }) => row.id

  it('inserts at the start, end or after a row, without mutating the input', () => {
    expect(insertRow(rows, { id: 'x' }, { at: 'start' }).map(getId)).toEqual(['x', 'a', 'b', 'c'])
    expect(insertRow(rows, { id: 'x' }, { at: 'end' }).map(getId)).toEqual(['a', 'b', 'c', 'x'])
    expect(insertRow(rows, { id: 'x' }, { at: 'after', afterId: 'a', getId }).map(getId)).toEqual(['a', 'x', 'b', 'c'])
    expect(insertRow(rows, { id: 'x' }, { at: 'after', afterId: 'zzz', getId }).map(getId)).toEqual(['a', 'b', 'c', 'x'])
    expect(rows.map(getId)).toEqual(['a', 'b', 'c'])
  })
})
