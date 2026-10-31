import { defaultExportValue, exportFileName, toCsv, toCsvField } from '@/components/data-table/data-table.export'

describe('toCsvField', () => {
  it('quotes commas, quotes, line breaks and edge spaces', () => {
    expect(toCsvField('plain')).toBe('plain')
    expect(toCsvField('a,b')).toBe('"a,b"')
    expect(toCsvField('say "hi"')).toBe('"say ""hi"""')
    expect(toCsvField('line1\nline2')).toBe('"line1\nline2"')
    expect(toCsvField(' padded ')).toBe('" padded "')
  })

  it('neutralises formula-like text but keeps numbers', () => {
    expect(toCsvField('=SUM(A1:A9)')).toBe("'=SUM(A1:A9)")
    expect(toCsvField('+cmd')).toBe("'+cmd")
    expect(toCsvField('@user')).toBe("'@user")
    expect(toCsvField('-not a number')).toBe("'-not a number")
    expect(toCsvField('-12.5')).toBe('-12.5')
    expect(toCsvField(-450000)).toBe('-450000')
  })

  it('writes empty for null/undefined and plain text for numbers and booleans', () => {
    expect(toCsvField(null)).toBe('')
    expect(toCsvField(undefined)).toBe('')
    expect(toCsvField(0)).toBe('0')
    expect(toCsvField(10n)).toBe('10')
    expect(toCsvField(true)).toBe('true')
  })
})

describe('toCsv', () => {
  it('joins headers and rows with CRLF', () => {
    expect(
      toCsv(
        ['Name', 'Amount'],
        [
          ['Chairs, office', 96500],
          [null, -1],
        ],
      ),
    ).toBe('Name,Amount\r\n"Chairs, office",96500\r\n,-1')
  })
})

describe('defaultExportValue', () => {
  it('keeps primitives, turns Dates into ISO and drops objects and invalid values', () => {
    expect(defaultExportValue('x')).toBe('x')
    expect(defaultExportValue(5)).toBe(5)
    expect(defaultExportValue(Number.NaN)).toBeNull()
    expect(defaultExportValue(new Date('2026-01-05T00:00:00Z'))).toBe('2026-01-05T00:00:00.000Z')
    expect(defaultExportValue(new Date('nope'))).toBeNull()
    expect(defaultExportValue({ a: 1 })).toBeNull()
    expect(defaultExportValue(undefined)).toBeNull()
  })
})

describe('exportFileName', () => {
  it('adds scope and date, and removes unsafe characters', () => {
    expect(exportFileName('records', 'page', new Date('2026-10-31T12:00:00Z'))).toBe('records-page-2026-10-31.csv')
    expect(exportFileName('PO / 2026: list', 'all', new Date('2026-10-31T12:00:00Z'))).toBe('PO-2026-list-all-2026-10-31.csv')
  })
})
