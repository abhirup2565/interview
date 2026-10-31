import {
  clampPageIndex,
  getPageCount,
  getPageSummary,
  withCurrentPageSize,
} from '@/components/data-table/data-table.pagination'

describe('getPageCount', () => {
  it('computes pages from the total, with at least one page', () => {
    expect(getPageCount(156, 25)).toBe(7)
    expect(getPageCount(150, 25)).toBe(6)
    expect(getPageCount(1, 25)).toBe(1)
    expect(getPageCount(0, 25)).toBe(1)
  })

  it('falls back to a given page count, or null when unknown', () => {
    expect(getPageCount(null, 25, 4)).toBe(4)
    expect(getPageCount(null, 25, -1)).toBeNull()
    expect(getPageCount(null, 25)).toBeNull()
  })
})

describe('clampPageIndex', () => {
  it('keeps the index inside the available pages', () => {
    expect(clampPageIndex(9, 7)).toBe(6)
    expect(clampPageIndex(-2, 7)).toBe(0)
    expect(clampPageIndex(Number.NaN, 7)).toBe(0)
    expect(clampPageIndex(2.7, 7)).toBe(2)
    expect(clampPageIndex(12, null)).toBe(12) // unknown count: only the lower bound
  })
})

describe('getPageSummary', () => {
  const summary = (pageIndex: number, pageRowCount: number) =>
    getPageSummary({ pageIndex, pageSize: 25, pageRowCount, totalRows: 156 })

  it('matches the 156 rows / 25 per page example', () => {
    expect(summary(0, 25)).toMatchObject({ firstRow: 1, lastRow: 25, pageCount: 7, canPrevious: false, canNext: true })
    expect(summary(1, 25)).toMatchObject({ firstRow: 26, lastRow: 50, canPrevious: true, canNext: true })
    expect(summary(6, 6)).toMatchObject({ firstRow: 151, lastRow: 156, canPrevious: true, canNext: false })
  })

  it('shows 0–0 of 0 for no rows', () => {
    expect(getPageSummary({ pageIndex: 0, pageSize: 10, pageRowCount: 0, totalRows: 0 })).toEqual({
      firstRow: 0,
      lastRow: 0,
      totalRows: 0,
      pageCount: 1,
      canPrevious: false,
      canNext: false,
    })
  })

  it('handles a single short page', () => {
    expect(getPageSummary({ pageIndex: 0, pageSize: 25, pageRowCount: 7, totalRows: 7 })).toMatchObject({
      firstRow: 1,
      lastRow: 7,
      pageCount: 1,
      canNext: false,
    })
  })

  it('with an unknown total, offers "next" only while pages are full', () => {
    expect(getPageSummary({ pageIndex: 2, pageSize: 10, pageRowCount: 10, totalRows: null })).toMatchObject({
      firstRow: 21,
      lastRow: 30,
      pageCount: null,
      canNext: true,
    })
    expect(getPageSummary({ pageIndex: 3, pageSize: 10, pageRowCount: 4, totalRows: null }).canNext).toBe(false)
  })
})

describe('withCurrentPageSize', () => {
  it('adds an unlisted current size in order', () => {
    expect(withCurrentPageSize([10, 25, 50], 25)).toEqual([10, 25, 50])
    expect(withCurrentPageSize([10, 25, 50], 15)).toEqual([10, 15, 25, 50])
  })
})
