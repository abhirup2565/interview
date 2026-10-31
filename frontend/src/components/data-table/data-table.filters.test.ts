import {
  compareForSort,
  isFilterValueEmpty,
  matchesFilter,
  matchesSearch,
  normalizeSearch,
  toCalendarDate,
} from '@/components/data-table/data-table.filters'

describe('search', () => {
  it('normalizes case and whitespace', () => {
    expect(normalizeSearch('  Office   CHAIRS ')).toBe('office chairs')
  })

  it('matches case-insensitively and treats an empty query as match-all', () => {
    expect(matchesSearch('Office chairs', 'CHAIR')).toBe(true)
    expect(matchesSearch(96500, '965')).toBe(true)
    expect(matchesSearch('Office chairs', 'desk')).toBe(false)
    expect(matchesSearch(null, 'x')).toBe(false)
    expect(matchesSearch(null, '   ')).toBe(true)
  })
})

describe('text filter', () => {
  it('matches contains or exact, ignoring case', () => {
    expect(matchesFilter('REQ-1001', { type: 'text', value: 'req-10', match: 'contains' })).toBe(true)
    expect(matchesFilter('REQ-1001', { type: 'text', value: 'req-10', match: 'exact' })).toBe(false)
    expect(matchesFilter('REQ-1001', { type: 'text', value: 'req-1001', match: 'exact' })).toBe(true)
    expect(matchesFilter(null, { type: 'text', value: 'a', match: 'contains' })).toBe(false)
  })
})

describe('select filter', () => {
  it('matches the exact option value', () => {
    expect(matchesFilter('Approved', { type: 'select', value: 'Approved' })).toBe(true)
    expect(matchesFilter('Approved', { type: 'select', value: 'approved' })).toBe(false)
    expect(matchesFilter(null, { type: 'select', value: 'Approved' })).toBe(false)
  })
})

describe('number filter', () => {
  it('supports equals, greater than, less than and between', () => {
    expect(matchesFilter(10, { type: 'number', operator: 'eq', value: 10 })).toBe(true)
    expect(matchesFilter(10, { type: 'number', operator: 'gt', value: 10 })).toBe(false)
    expect(matchesFilter(11, { type: 'number', operator: 'gt', value: 10 })).toBe(true)
    expect(matchesFilter(9, { type: 'number', operator: 'lt', value: 10 })).toBe(true)
    expect(matchesFilter(5, { type: 'number', operator: 'between', min: 5, max: 10 })).toBe(true)
    expect(matchesFilter(11, { type: 'number', operator: 'between', min: 5, max: 10 })).toBe(false)
    expect(matchesFilter(100, { type: 'number', operator: 'between', min: 50 })).toBe(true) // open-ended
  })

  it('accepts numeric strings and excludes null or invalid values', () => {
    expect(matchesFilter('1500.50', { type: 'number', operator: 'gt', value: 1000 })).toBe(true)
    expect(matchesFilter(null, { type: 'number', operator: 'lt', value: 10 })).toBe(false)
    expect(matchesFilter('abc', { type: 'number', operator: 'lt', value: 10 })).toBe(false)
  })

  it('treats a missing number as "no filter", never as zero', () => {
    const filter = { type: 'number' as const, operator: 'eq' as const }
    expect(isFilterValueEmpty(filter)).toBe(true)
    expect(matchesFilter(42, filter)).toBe(true)
  })
})

describe('date range filter', () => {
  it('includes both ends and supports open ranges', () => {
    const range = { type: 'dateRange' as const, from: '2026-02-01', to: '2026-02-28' }
    expect(matchesFilter('2026-02-01', range)).toBe(true)
    expect(matchesFilter('2026-02-28', range)).toBe(true)
    expect(matchesFilter('2026-03-01', range)).toBe(false)
    expect(matchesFilter('2026-01-01', { type: 'dateRange', to: '2026-01-31' })).toBe(true)
    expect(matchesFilter('2026-01-01', { type: 'dateRange', from: '2026-02-01' })).toBe(false)
  })

  it('excludes null and invalid row dates, and ignores invalid bounds', () => {
    expect(matchesFilter(null, { type: 'dateRange', from: '2026-01-01' })).toBe(false)
    expect(matchesFilter('not-a-date', { type: 'dateRange', from: '2026-01-01' })).toBe(false)
    expect(isFilterValueEmpty({ type: 'dateRange', from: 'garbage' })).toBe(true)
  })

  it('compares timestamps by their local calendar date', () => {
    const local = new Date(2026, 1, 10, 23, 30) // 10 Feb, 23:30 local time
    expect(toCalendarDate(local)).toBe('2026-02-10')
    expect(toCalendarDate('2026-02-10')).toBe('2026-02-10')
  })
})

describe('isFilterValueEmpty', () => {
  it('detects empty values of each type and unknown shapes', () => {
    expect(isFilterValueEmpty({ type: 'text', value: '  ', match: 'contains' })).toBe(true)
    expect(isFilterValueEmpty({ type: 'select', value: '' })).toBe(true)
    expect(isFilterValueEmpty({ type: 'number', operator: 'between' })).toBe(true)
    expect(isFilterValueEmpty({ type: 'dateRange' })).toBe(true)
    expect(isFilterValueEmpty({ type: 'mystery' })).toBe(true)
    expect(isFilterValueEmpty(undefined)).toBe(true)
    expect(isFilterValueEmpty({ type: 'select', value: 'x' })).toBe(false)
  })
})

describe('compareForSort', () => {
  const sortValues = (values: unknown[], desc: boolean) =>
    // Mimic the table: compare ascending, then reverse for descending.
    [...values].sort((a, b) => (desc ? -1 : 1) * compareForSort(a, b, desc))

  it('sorts numbers numerically and text naturally', () => {
    expect(sortValues([10, 2, 33, -1], false)).toEqual([-1, 2, 10, 33])
    expect(sortValues(['item 10', 'item 2', 'Item 1'], false)).toEqual(['Item 1', 'item 2', 'item 10'])
  })

  it('sorts ISO dates chronologically', () => {
    expect(sortValues(['2026-03-01', '2025-12-31', '2026-01-15'], false)).toEqual(['2025-12-31', '2026-01-15', '2026-03-01'])
  })

  it('keeps blanks last in both directions', () => {
    const values = [3, null, 1, undefined, '', 2]
    expect(sortValues(values, false).slice(0, 3)).toEqual([1, 2, 3])
    expect(sortValues(values, true).slice(0, 3)).toEqual([3, 2, 1])
    expect(sortValues(values, true).slice(3).every((v) => v === null || v === undefined || v === '')).toBe(true)
  })
})
