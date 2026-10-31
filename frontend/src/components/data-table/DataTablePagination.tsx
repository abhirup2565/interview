import { useId, type ReactNode } from 'react'

import type { PageSummary } from '@/components/data-table/data-table.pagination'

const numberFormat = new Intl.NumberFormat()

function Chevron({ direction, double = false }: { direction: 'left' | 'right'; double?: boolean }) {
  const path = direction === 'left' ? 'M12.5 5 7.5 10l5 5' : 'm7.5 5 5 5-5 5'
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" className="data-table__page-icon">
      {double ? (
        <>
          <path d={path} transform="translate(-3 0)" strokeLinecap="round" strokeLinejoin="round" />
          <path d={path} transform="translate(3 0)" strokeLinecap="round" strokeLinejoin="round" />
        </>
      ) : (
        <path d={path} strokeLinecap="round" strokeLinejoin="round" />
      )}
    </svg>
  )
}

function PageButton({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string
  disabled: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button type="button" className="data-table__page-button" aria-label={label} title={label} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  )
}

export interface DataTablePaginationProps {
  summary: PageSummary
  pageIndex: number
  pageSize: number
  pageSizeOptions: number[]
  onPageIndexChange: (pageIndex: number) => void
  onPageSizeChange: (pageSize: number) => void
}

/** Footer: result range on the left; page size and page navigation on the right. */
export function DataTablePagination({
  summary,
  pageIndex,
  pageSize,
  pageSizeOptions,
  onPageIndexChange,
  onPageSizeChange,
}: DataTablePaginationProps) {
  const sizeId = useId()
  const { firstRow, lastRow, totalRows, pageCount, canPrevious, canNext } = summary
  const range = `${numberFormat.format(firstRow)}–${numberFormat.format(lastRow)}`

  return (
    <nav className="data-table__pagination" aria-label="Pagination">
      <p className="data-table__pagination-summary" aria-live="polite">
        {totalRows === null
          ? `Showing ${range}`
          : `Showing ${range} of ${numberFormat.format(totalRows)} ${totalRows === 1 ? 'record' : 'records'}`}
      </p>

      <div className="data-table__pagination-controls">
        <label className="data-table__page-size" htmlFor={sizeId}>
          <span>Rows per page</span>
          <select
            id={sizeId}
            className="data-table__input data-table__page-size-select"
            value={pageSize}
            onChange={(event) => onPageSizeChange(Number(event.target.value))}
          >
            {pageSizeOptions.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>

        <div className="data-table__page-nav">
          <PageButton label="First page" disabled={!canPrevious} onClick={() => onPageIndexChange(0)}>
            <Chevron direction="left" double />
          </PageButton>
          <PageButton label="Previous page" disabled={!canPrevious} onClick={() => onPageIndexChange(pageIndex - 1)}>
            <Chevron direction="left" />
          </PageButton>
          <span className="data-table__page-indicator">
            {pageCount === null ? `Page ${pageIndex + 1}` : `Page ${pageIndex + 1} of ${pageCount}`}
          </span>
          <PageButton label="Next page" disabled={!canNext} onClick={() => onPageIndexChange(pageIndex + 1)}>
            <Chevron direction="right" />
          </PageButton>
          <PageButton
            label="Last page"
            disabled={!canNext || pageCount === null}
            onClick={() => pageCount !== null && onPageIndexChange(pageCount - 1)}
          >
            <Chevron direction="right" double />
          </PageButton>
        </div>
      </div>
    </nav>
  )
}
