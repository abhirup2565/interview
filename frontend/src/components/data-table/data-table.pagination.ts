/** Page arithmetic for the pagination footer. Pure functions; pageIndex is zero-based. */

export const DEFAULT_PAGE_SIZE_OPTIONS = [10, 25, 50, 100]

/**
 * Number of pages, or null when unknown.
 * `totalRows` wins; otherwise a known `pageCount` (>= 0) is used.
 * Zero rows still count as one (empty) page.
 */
export function getPageCount(totalRows: number | null, pageSize: number, pageCount?: number | null): number | null {
  if (totalRows !== null && totalRows >= 0) return Math.max(1, Math.ceil(totalRows / Math.max(pageSize, 1)))
  if (pageCount !== undefined && pageCount !== null && pageCount >= 0) return Math.max(1, pageCount)
  return null
}

/** Keep a page index inside 0…pageCount-1 (only the lower bound when the count is unknown). */
export function clampPageIndex(pageIndex: number, pageCount: number | null): number {
  const index = Number.isFinite(pageIndex) ? Math.max(0, Math.floor(pageIndex)) : 0
  return pageCount === null ? index : Math.min(index, pageCount - 1)
}

export interface PageSummary {
  /** 1-based first/last row numbers on this page; both 0 when the page is empty. */
  firstRow: number
  lastRow: number
  totalRows: number | null
  pageCount: number | null
  canPrevious: boolean
  canNext: boolean
}

/**
 * Footer numbers for the current page. `pageRowCount` is how many rows the
 * page actually shows (the last page can be short).
 * With an unknown total, "next" is offered only while pages come back full.
 */
export function getPageSummary(options: {
  pageIndex: number
  pageSize: number
  pageRowCount: number
  totalRows: number | null
  pageCount?: number | null
}): PageSummary {
  const { pageIndex, pageSize, pageRowCount, totalRows } = options
  const pageCount = getPageCount(totalRows, pageSize, options.pageCount)
  const firstRow = pageRowCount === 0 ? 0 : pageIndex * pageSize + 1
  const lastRow = pageRowCount === 0 ? 0 : firstRow + pageRowCount - 1
  return {
    firstRow,
    lastRow: totalRows === null ? lastRow : Math.min(lastRow, totalRows),
    totalRows,
    pageCount,
    canPrevious: pageIndex > 0,
    canNext: pageCount === null ? pageRowCount >= pageSize && pageRowCount > 0 : pageIndex < pageCount - 1,
  }
}

/** Page-size choices, always including the current size (sorted). */
export function withCurrentPageSize(options: number[], pageSize: number): number[] {
  return options.includes(pageSize) ? options : [...options, pageSize].sort((a, b) => a - b)
}
