/**
 * Value formatting for DataTable cells. Every function returns `null` for
 * values it can't format (null, undefined, '', NaN, invalid dates, ...), and
 * the table shows its "no value" placeholder for null.
 */
import type { ReactNode } from 'react'

import type { DataTableCellContext, DataTableFormat } from '@/components/data-table/data-table.types'

// Intl formatters are expensive to create, so reuse them per locale + options.
const numberFormats = new Map<string, Intl.NumberFormat>()
const dateFormats = new Map<string, Intl.DateTimeFormat>()

function numberFormat(locale: string | undefined, options: Intl.NumberFormatOptions) {
  const key = JSON.stringify([locale ?? '', options])
  let formatter = numberFormats.get(key)
  if (!formatter) {
    formatter = new Intl.NumberFormat(locale, options)
    numberFormats.set(key, formatter)
  }
  return formatter
}

function dateFormat(locale: string | undefined, options: Intl.DateTimeFormatOptions) {
  const key = JSON.stringify([locale ?? '', options])
  let formatter = dateFormats.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat(locale, options)
    dateFormats.set(key, formatter)
  }
  return formatter
}

/** Number from a number, bigint or numeric string (APIs often send decimals as strings). */
export function toNumber(value: unknown): number | bigint | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  if (typeof value === 'bigint') return value
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value.trim())
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
}

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/

/** Date from a Date, epoch milliseconds or ISO string. `dateOnly` marks "YYYY-MM-DD" values. */
export function toDate(value: unknown): { date: Date; dateOnly: boolean } | null {
  let date: Date | null = null
  let dateOnly = false
  if (value instanceof Date) date = value
  else if (typeof value === 'number' && Number.isFinite(value)) date = new Date(value)
  else if (typeof value === 'string' && value.trim() !== '') {
    const text = value.trim()
    dateOnly = DATE_ONLY.test(text)
    // Date-only strings are calendar dates: read them as UTC midnight.
    date = new Date(dateOnly ? `${text}T00:00:00Z` : text)
  }
  if (!date || Number.isNaN(date.getTime())) return null
  return { date, dateOnly }
}

interface NumberOptions {
  locale?: string
  minimumFractionDigits?: number
  maximumFractionDigits?: number
}

function digits(options: NumberOptions): Intl.NumberFormatOptions {
  const result: Intl.NumberFormatOptions = {}
  if (options.minimumFractionDigits !== undefined) result.minimumFractionDigits = options.minimumFractionDigits
  if (options.maximumFractionDigits !== undefined) result.maximumFractionDigits = options.maximumFractionDigits
  return result
}

export function formatNumber(value: unknown, options: NumberOptions & { compact?: boolean } = {}): string | null {
  const number = toNumber(value)
  if (number === null) return null
  return numberFormat(options.locale, {
    ...digits(options),
    ...(options.compact ? { notation: 'compact' } : {}),
  }).format(number)
}

export function formatCurrency(
  value: unknown,
  currency: string | null | undefined,
  options: NumberOptions & { currencyDisplay?: Intl.NumberFormatOptions['currencyDisplay'] } = {},
): string | null {
  const number = toNumber(value)
  if (number === null) return null
  if (!currency) return formatNumber(number, options)
  try {
    return numberFormat(options.locale, {
      style: 'currency',
      currency,
      ...(options.currencyDisplay ? { currencyDisplay: options.currencyDisplay } : {}),
      ...digits(options),
    }).format(number)
  } catch {
    // Unknown currency code: show the number with the code instead of failing.
    return `${formatNumber(number, options)} ${currency}`
  }
}

export function formatPercent(
  value: unknown,
  options: NumberOptions & { scale?: 'fraction' | 'whole' } = {},
): string | null {
  const number = toNumber(value)
  if (number === null) return null
  const fraction = options.scale === 'whole' ? Number(number) / 100 : number
  return numberFormat(options.locale, { style: 'percent', ...digits(options) }).format(fraction)
}

export function formatDate(
  value: unknown,
  options: {
    locale?: string
    dateStyle?: Intl.DateTimeFormatOptions['dateStyle']
    timeStyle?: Intl.DateTimeFormatOptions['timeStyle']
    timeZone?: string
  } = {},
): string | null {
  const parsed = toDate(value)
  if (!parsed) return null
  const formatOptions: Intl.DateTimeFormatOptions = { dateStyle: options.dateStyle ?? 'medium' }
  // A calendar date has no time, so never show one or shift it to another zone.
  if (parsed.dateOnly) formatOptions.timeZone = 'UTC'
  else {
    if (options.timeStyle) formatOptions.timeStyle = options.timeStyle
    if (options.timeZone) formatOptions.timeZone = options.timeZone
  }
  try {
    return dateFormat(options.locale, formatOptions).format(parsed.date)
  } catch {
    return null // e.g. an invalid time zone name
  }
}

/** Plain display text used when a column has no format and no custom renderer. */
export function formatDisplayValue(value: unknown): string | null {
  if (value === null || value === undefined) return null
  if (typeof value === 'string') return value.trim() === '' ? null : value
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : null
  if (typeof value === 'bigint') return String(value)
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value.toLocaleString()
  return null // objects and arrays need a custom cell renderer
}

/** Apply a column's `meta.format`. Unknown format types fall back to plain display. */
export function formatCellValue<TData>(
  value: unknown,
  format: DataTableFormat<TData> | undefined,
  context: DataTableCellContext<TData>,
): ReactNode {
  if (!format) return formatDisplayValue(value)
  switch (format.type) {
    case 'currency': {
      const currency = typeof format.currency === 'function' ? format.currency(context) : format.currency
      return formatCurrency(value, currency, format)
    }
    case 'number':
      return formatNumber(value, format)
    case 'percent':
      return formatPercent(value, format)
    case 'date':
      return formatDate(value, format)
    case 'custom':
      return format.format(context)
    default:
      return formatDisplayValue(value)
  }
}

/** True for content worth rendering: not null/undefined/false and not blank text. */
export function hasContent(node: ReactNode): boolean {
  if (node === null || node === undefined || node === false || node === true) return false
  if (typeof node === 'string') return node.trim() !== ''
  return true
}
