import { DataTableEditError } from '@/components/data-table'
import { ApiError } from '@/services/api/client'
import type { FieldError } from '@/services/api/types'

function isFieldErrorList(data: unknown): data is FieldError[] {
  return Array.isArray(data) && data.every((item) => typeof item === 'object' && item !== null && 'field' in item)
}

/**
 * Turn an API failure into an error the DataTable editing row understands:
 * 422 validation errors mark the matching fields (editor `field`s use the API
 * field names), anything else shows the server's message under the row.
 */
export function toEditError(error: unknown): Error {
  if (error instanceof ApiError) {
    if (error.status === 422 && isFieldErrorList(error.data)) {
      const fieldErrors: Record<string, string> = {}
      for (const item of error.data) {
        const field = item.field.split('.').pop() ?? item.field
        // Pydantic messages start with "Value error, " for custom checks.
        fieldErrors[field] ??= item.message.replace(/^Value error, /, '')
      }
      return new DataTableEditError('Some values were not accepted. Check the highlighted fields.', fieldErrors)
    }
    return new DataTableEditError(error.message)
  }
  return error instanceof Error ? error : new Error('Something went wrong.')
}

/** Run an API call and rethrow failures as editing-row errors. */
export async function withEditErrors<T>(run: () => Promise<T>): Promise<T> {
  try {
    return await run()
  } catch (error) {
    throw toEditError(error)
  }
}

/** A readable message for any error (for banners and table error states). */
export function errorMessage(error: unknown) {
  return error instanceof Error && error.message ? error.message : 'Something went wrong.'
}

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

/**
 * A message for the user. A 403 becomes "You don't have permission to {action}."
 * (the UI shows every action; the backend decides), anything else keeps the
 * server's message.
 */
export function friendlyError(error: unknown, action: string): string {
  if (isForbidden(error)) return `You don't have permission to ${action}.`
  return errorMessage(error)
}
