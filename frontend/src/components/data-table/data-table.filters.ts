/**
 * Matching and sorting used by DataTable in client mode. Pure functions, so
 * a mock server or tests can reuse them.
 */
import { toDate, toNumber } from '@/components/data-table/data-table.format'
import type { DataTableFilterValue } from '@/components/data-table/data-table.types'

// ---------- Search ----------

/** Trim, collapse inner whitespace and lowercase, so "  Office   Chairs" matches "office chairs". */
export function normalizeSearch(text: unknown): string {
  return String(text ?? '')
    .trim()
    .replace(/\s+/g, ' ')
    .toLowerCase()
}

function searchableText(value: unknown): string | null {
  if (value === null || value === undefined) return null
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'bigint') return String(value)
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value.toISOString()
  return null
}

/** Case-insensitive "contains" on the raw value. An empty query matches everything. */
export function matchesSearch(value: unknown, query: string): boolean {
  const needle = normalizeSearch(query)
  if (!needle) return true
  const text = searchableText(value)
  return text !== null && normalizeSearch(text).includes(needle)
}

// ---------- Column filters ----------

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/

function isValidDateOnly(text: string | undefined): text is string {
  return text !== undefined && DATE_ONLY.test(text) && toDate(text) !== null
}

/** The calendar date (YYYY-MM-DD) of a row value, or null when it isn't a date. */
export function toCalendarDate(value: unknown): string | null {
  const parsed = toDate(value)
  if (!parsed) return null
  if (parsed.dateOnly) return String(value).trim()
  const date = parsed.date
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** True when a filter value would match everything, so it can be dropped from state. */
export function isFilterValueEmpty(filter: unknown): boolean {
  if (!filter || typeof filter !== 'object' || !('type' in filter)) return true
  const value = filter as DataTableFilterValue
  switch (value.type) {
    case 'text':
      return normalizeSearch(value.value) === ''
    case 'select':
      return value.value === ''
    case 'number':
      return value.operator === 'between'
        ? value.min === undefined && value.max === undefined
        : value.value === undefined
    case 'dateRange':
      return !isValidDateOnly(value.from) && !isValidDateOnly(value.to)
    default:
      return true // unknown filter types never filter
  }
}

/** Does `value` (a row's raw cell value) pass `filter`? Empty or unknown filters pass everything. */
export function matchesFilter(value: unknown, filter: DataTableFilterValue): boolean {
  if (isFilterValueEmpty(filter)) return true

  switch (filter.type) {
    case 'text': {
      const text = searchableText(value)
      if (text === null) return false
      const needle = normalizeSearch(filter.value)
      const haystack = normalizeSearch(text)
      return filter.match === 'exact' ? haystack === needle : haystack.includes(needle)
    }
    case 'select':
      return value !== null && value !== undefined && String(value) === filter.value
    case 'number': {
      const parsed = toNumber(value)
      if (parsed === null) return false
      const number = Number(parsed)
      switch (filter.operator) {
        case 'eq':
          return number === filter.value
        case 'gt':
          return number > filter.value!
        case 'lt':
          return number < filter.value!
        case 'between':
          return (filter.min === undefined || number >= filter.min) && (filter.max === undefined || number <= filter.max)
        default:
          return true
      }
    }
    case 'dateRange': {
      const date = toCalendarDate(value)
      if (date === null) return false
      // YYYY-MM-DD strings compare correctly as text.
      if (isValidDateOnly(filter.from) && date < filter.from) return false
      if (isValidDateOnly(filter.to) && date > filter.to) return false
      return true
    }
    default:
      return true
  }
}

// ---------- Sorting ----------

type SortKey = { kind: 0; number: number } | { kind: 1; text: string } | null

const ISO_DATE_PREFIX = /^\d{4}-\d{2}-\d{2}([T ].*)?$/
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })

/** Comparable form of a value: numbers, dates and booleans as numbers, the rest as text, blanks as null. */
export function toSortKey(value: unknown): SortKey {
  if (value === null || value === undefined) return null
  if (typeof value === 'number') return Number.isNaN(value) ? null : { kind: 0, number: value }
  if (typeof value === 'bigint') return { kind: 0, number: Number(value) }
  if (typeof value === 'boolean') return { kind: 0, number: value ? 1 : 0 }
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : { kind: 0, number: value.getTime() }
  const text = String(value).trim()
  if (text === '') return null
  if (ISO_DATE_PREFIX.test(text)) {
    const parsed = toDate(text)
    if (parsed) return { kind: 0, number: parsed.date.getTime() }
  }
  return { kind: 1, text }
}

/** Ascending comparison of two non-blank keys. Numbers/dates come before text. */
export function compareSortKeys(a: NonNullable<SortKey>, b: NonNullable<SortKey>): number {
  if (a.kind !== b.kind) return a.kind - b.kind
  if (a.kind === 0 && b.kind === 0) return a.number === b.number ? 0 : a.number < b.number ? -1 : 1
  return collator.compare((a as { text: string }).text, (b as { text: string }).text)
}

/**
 * Compare two cell values for sorting. Blank values (null, undefined, '')
 * always go last, in both directions: pass `descending` so the result can
 * cancel out the table's own reversal for blanks.
 */
export function compareForSort(a: unknown, b: unknown, descending: boolean): number {
  const keyA = toSortKey(a)
  const keyB = toSortKey(b)
  if (keyA === null || keyB === null) {
    if (keyA === null && keyB === null) return 0
    const blankLast = keyA === null ? 1 : -1
    return descending ? -blankLast : blankLast
  }
  return compareSortKeys(keyA, keyB)
}
