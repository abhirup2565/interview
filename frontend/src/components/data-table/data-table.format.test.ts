import { createElement } from 'react'

import {
  formatCellValue,
  formatCurrency,
  formatDate,
  formatDisplayValue,
  formatNumber,
  formatPercent,
  hasContent,
  toNumber,
} from '@/components/data-table/data-table.format'

const ctx = { value: null, row: {} }

describe('toNumber', () => {
  it('accepts numbers, bigints and numeric strings', () => {
    expect(toNumber(12.5)).toBe(12.5)
    expect(toNumber(10n)).toBe(10n)
    expect(toNumber(' 1234.50 ')).toBe(1234.5)
  })

  it('rejects empty, non-numeric and non-finite values', () => {
    for (const value of [null, undefined, '', '  ', 'abc', Number.NaN, Infinity, {}, []]) {
      expect(toNumber(value)).toBeNull()
    }
  })
})

describe('formatCurrency', () => {
  it('formats with the given currency and locale', () => {
    expect(formatCurrency(1845000, 'INR', { locale: 'en-IN' })).toBe('₹18,45,000.00')
    expect(formatCurrency(24000, 'USD', { locale: 'en-US' })).toBe('$24,000.00')
    expect(formatCurrency('4800', 'EUR', { locale: 'en-US' })).toBe('€4,800.00')
  })

  it('handles negative amounts and fraction-digit options', () => {
    expect(formatCurrency(-450000, 'INR', { locale: 'en-IN', maximumFractionDigits: 0 })).toBe('-₹4,50,000')
  })

  it('returns null for missing or invalid amounts', () => {
    expect(formatCurrency(null, 'INR')).toBeNull()
    expect(formatCurrency('n/a', 'INR')).toBeNull()
  })

  it('falls back to a plain number without a currency code, and survives unknown codes', () => {
    expect(formatCurrency(1500, null, { locale: 'en-US' })).toBe('1,500')
    expect(formatCurrency(1500, 'NOT-A-CODE', { locale: 'en-US' })).toBe('1,500 NOT-A-CODE')
  })
})

describe('formatNumber and formatPercent', () => {
  it('formats numbers', () => {
    expect(formatNumber(1234567.891, { locale: 'en-US', maximumFractionDigits: 1 })).toBe('1,234,567.9')
    expect(formatNumber(1500, { locale: 'en-US', compact: true })).toBe('1.5K')
    expect(formatNumber(undefined)).toBeNull()
  })

  it('formats percentages from fractions or whole numbers', () => {
    expect(formatPercent(0.255, { locale: 'en-US', maximumFractionDigits: 1 })).toBe('25.5%')
    expect(formatPercent(40, { locale: 'en-US', scale: 'whole' })).toBe('40%')
    expect(formatPercent('abc')).toBeNull()
  })
})

describe('formatDate', () => {
  it('formats date-only strings as calendar dates (no time zone shift)', () => {
    expect(formatDate('2026-01-01', { locale: 'en-US', dateStyle: 'medium' })).toBe('Jan 1, 2026')
    // Even when asked for a zone far west of UTC, a calendar date stays the same day.
    expect(formatDate('2026-01-01', { locale: 'en-US', timeZone: 'Pacific/Honolulu' })).toBe('Jan 1, 2026')
  })

  it('formats timestamps and Date objects in the given time zone', () => {
    expect(
      formatDate('2026-03-01T18:30:00Z', { locale: 'en-IN', dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }),
    ).toBe('2 Mar 2026, 12:00 am')
    expect(formatDate(new Date(Date.UTC(2026, 4, 2)), { locale: 'en-US', timeZone: 'UTC' })).toBe('May 2, 2026')
  })

  it('returns null for null, empty and invalid dates', () => {
    for (const value of [null, undefined, '', 'not-a-date', new Date('nope'), {}]) {
      expect(formatDate(value)).toBeNull()
    }
  })
})

describe('formatDisplayValue', () => {
  it('shows primitives and hides empty or non-text values', () => {
    expect(formatDisplayValue('Hello')).toBe('Hello')
    expect(formatDisplayValue(0)).toBe('0')
    expect(formatDisplayValue(false)).toBe('No')
    expect(formatDisplayValue('   ')).toBeNull()
    expect(formatDisplayValue(Number.NaN)).toBeNull()
    expect(formatDisplayValue({ a: 1 })).toBeNull()
  })
})

describe('formatCellValue', () => {
  it('dispatches by format type and resolves per-row currencies', () => {
    expect(
      formatCellValue(100, { type: 'currency', currency: ({ row }) => (row as { cur: string }).cur, locale: 'en-US' }, {
        value: 100,
        row: { cur: 'USD' },
      }),
    ).toBe('$100.00')
    expect(formatCellValue('x', { type: 'custom', format: ({ value }) => `<${String(value)}>` }, { value: 'x', row: {} })).toBe(
      '<x>',
    )
  })

  it('falls back to plain display without a format or with an unknown type', () => {
    expect(formatCellValue('abc', undefined, ctx)).toBe('abc')
    // Simulates a bad config coming from untyped code.
    expect(formatCellValue('abc', { type: 'mystery' } as never, ctx)).toBe('abc')
  })
})

describe('hasContent', () => {
  it('treats null, undefined, booleans and blank strings as empty', () => {
    expect([null, undefined, false, true, '', '  '].map(hasContent)).toEqual([false, false, false, false, false, false])
    expect([0, 'a', createElement('span')].map(hasContent)).toEqual([true, true, true])
  })
})
