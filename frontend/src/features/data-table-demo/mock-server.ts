/**
 * A fake API for the server-mode demo. It stands in for a real backend
 * (e.g. a FastAPI endpoint): it receives the table's state as a query,
 * filters and sorts the full dataset "on the server", and returns the result.
 * No network calls are made.
 */
import {
  compareForSort,
  matchesFilter,
  matchesSearch,
  type DataTableColumnFilter,
  type DataTablePagination,
  type DataTableSorting,
} from '@/components/data-table'
import { demoRecords, type DemoRecord } from '@/features/data-table-demo/demo-data'

export interface DemoQuery {
  sorting: DataTableSorting
  search: string
  filters: DataTableColumnFilter[]
  pagination: DataTablePagination
}

export interface DemoResponse {
  /** Only the requested page. */
  items: DemoRecord[]
  /** All records matching the search and filters. */
  total: number
}

// The fake database. Starts with the demo records; createDemoRecord adds to it.
const serverRecords: DemoRecord[] = [...demoRecords]
let nextServerId = 1

const SEARCH_FIELDS: (keyof DemoRecord)[] = ['reference', 'name', 'category', 'amount', 'createdAt', 'owner', 'status']

/**
 * How a parent might turn table state into API query parameters.
 * The parameter names are this demo's choice; DataTable doesn't impose any.
 */
export function toQueryParams(query: DemoQuery): URLSearchParams {
  const params = new URLSearchParams()
  // APIs usually count pages from 1; the table counts from 0.
  params.set('page', String(query.pagination.pageIndex + 1))
  params.set('page_size', String(query.pagination.pageSize))
  if (query.search) params.set('q', query.search)
  const sort = query.sorting[0]
  if (sort) params.set('sort', `${sort.desc ? '-' : ''}${sort.id}`)
  for (const { id, value } of query.filters) {
    switch (value.type) {
      case 'text':
        params.set(`${id}__${value.match === 'exact' ? 'eq' : 'contains'}`, value.value)
        break
      case 'select':
        params.set(id, value.value)
        break
      case 'number':
        if (value.operator === 'between') {
          if (value.min !== undefined) params.set(`${id}__gte`, String(value.min))
          if (value.max !== undefined) params.set(`${id}__lte`, String(value.max))
        } else if (value.value !== undefined) {
          params.set(`${id}__${value.operator}`, String(value.value))
        }
        break
      case 'dateRange':
        if (value.from) params.set(`${id}__from`, value.from)
        if (value.to) params.set(`${id}__to`, value.to)
        break
    }
  }
  return params
}

function wait(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(timer)
      reject(signal.reason)
    })
  })
}

export async function fetchDemoRecords(query: DemoQuery, signal?: AbortSignal): Promise<DemoResponse> {
  await wait(400, signal) // simulated network latency

  let items = serverRecords.filter(
    (record) =>
      SEARCH_FIELDS.some((field) => matchesSearch(record[field], query.search)) &&
      query.filters.every((filter) => matchesFilter(record[filter.id as keyof DemoRecord], filter.value)),
  )

  const sort = query.sorting[0]
  if (sort) {
    const key = sort.id as keyof DemoRecord
    const direction = sort.desc ? -1 : 1
    items = [...items].sort((a, b) => direction * compareForSort(a[key], b[key], sort.desc))
  }

  const { pageIndex, pageSize } = query.pagination
  return { items: items.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize), total: items.length }
}

/**
 * Fake "POST /records". Like a real backend it validates on its own (here:
 * unique reference) and assigns the id; the client never chooses it.
 */
export async function createDemoRecord(draft: Omit<DemoRecord, 'id'>, afterId?: string): Promise<DemoRecord> {
  await wait(400)
  const reference = draft.reference.trim()
  if (serverRecords.some((record) => record.reference.toLowerCase() === reference.toLowerCase())) {
    throw new Error(`Reference ${reference} already exists.`)
  }
  const created: DemoRecord = { ...draft, reference, id: `srv-${String(nextServerId++).padStart(3, '0')}` }
  const index = afterId ? serverRecords.findIndex((record) => record.id === afterId) : -1
  if (index === -1) serverRecords.push(created)
  else serverRecords.splice(index + 1, 0, created)
  return created
}
