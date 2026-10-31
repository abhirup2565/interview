/**
 * CSV export. CSV opens directly in Excel, LibreOffice and Google Sheets; a
 * native .xlsx writer would need a new dependency, which isn't justified yet.
 */

export type ExportCell = string | number | bigint | boolean | null | undefined

/** Raw value → exportable cell. Dates become ISO strings; objects are left empty. */
export function defaultExportValue(value: unknown): ExportCell {
  if (value === null || value === undefined) return null
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'bigint' || typeof value === 'boolean') {
    return typeof value === 'number' && !Number.isFinite(value) ? null : value
  }
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value.toISOString()
  return null
}

// Text starting with these can run as a formula when opened in a spreadsheet.
const FORMULA_START = /^[=+\-@\t\r]/

/** One CSV field: quoted when needed, formula injection neutralised, null → empty. */
export function toCsvField(value: ExportCell): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number' || typeof value === 'bigint') return String(value)
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  let text = value
  // Prefix risky text with an apostrophe (OWASP advice), but leave numbers like "-12.5" alone.
  if (FORMULA_START.test(text) && !Number.isFinite(Number(text))) text = `'${text}`
  return /[",\r\n]/.test(text) || text !== text.trim() ? `"${text.replace(/"/g, '""')}"` : text
}

/** CSV text (RFC 4180 style, CRLF line endings). */
export function toCsv(headers: string[], rows: ExportCell[][]): string {
  return [headers, ...rows].map((row) => row.map(toCsvField).join(',')).join('\r\n')
}

/** e.g. "records-selected-2026-10-31.csv". Unsafe filename characters are replaced. */
export function exportFileName(base: string, scope: string, date = new Date()): string {
  const day = date.toISOString().slice(0, 10)
  const safe = `${base}-${scope}-${day}`.replace(/[^\w.-]+/g, '-')
  return `${safe}.csv`
}

/** Save CSV text as a file. A BOM is added so Excel reads UTF-8 (₹, €) correctly. */
export function downloadCsv(csv: string, fileName: string): void {
  const blob = new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Give the browser a moment to start the download before releasing the URL.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
