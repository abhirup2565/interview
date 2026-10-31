import type { DataTableColumnMeta } from '@/components/data-table'

/** Shared column settings for the role-access tables. */
export const auditDateMeta: DataTableColumnMeta = { format: { type: 'date', dateStyle: 'medium' } }

/** Same text, ignoring case and surrounding spaces. */
export const sameText = (a: unknown, b: unknown) =>
  String(a ?? '').trim().toLowerCase() === String(b ?? '').trim().toLowerCase()
