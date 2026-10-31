/**
 * Building a duplicate of a row, without touching the original.
 *
 * Copying (`deepCopy`):
 * - plain objects and arrays are copied recursively,
 * - Date, Map and Set get new instances (their contents copied too),
 * - primitives are copied by value,
 * - anything else (class instances, File, functions) is shared by reference,
 *   so give such fields a value in `transform` if the copy must not share them.
 * JSON stringify/parse is avoided on purpose: it turns Dates into strings and
 * drops undefined, Map and Set.
 *
 * Excluding (`excludeFields`): dot paths like 'id', 'audit.createdBy' or
 * 'lines.id'. When a path goes through an array, it applies to every element
 * ('lines.id' removes `id` from each line). Paths that don't exist are ignored.
 */

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== 'object') return false
  const proto = Object.getPrototypeOf(value)
  return proto === Object.prototype || proto === null
}

export function deepCopy<T>(value: T): T {
  if (value instanceof Date) return new Date(value.getTime()) as T
  if (Array.isArray(value)) return value.map((item) => deepCopy(item)) as T
  if (value instanceof Map) return new Map([...value].map(([key, item]) => [key, deepCopy(item)])) as T
  if (value instanceof Set) return new Set([...value].map((item) => deepCopy(item))) as T
  if (isPlainObject(value)) {
    const copy: Record<string, unknown> = {}
    for (const [key, item] of Object.entries(value)) copy[key] = deepCopy(item)
    return copy as T
  }
  return value
}

/** Delete one dot path from `target` (which must be a copy). Arrays apply the rest of the path to each element. */
function removePath(target: unknown, segments: string[]): void {
  if (Array.isArray(target)) {
    for (const item of target) removePath(item, segments)
    return
  }
  if (!isPlainObject(target) || segments.length === 0) return
  const [head, ...rest] = segments
  if (rest.length === 0) delete target[head!]
  else removePath(target[head!], rest)
}

/** A deep copy of `original` with `excludeFields` removed. The original is never modified. */
export function createDuplicatePayload<T>(original: T, excludeFields: readonly string[] = []): Partial<T> {
  const copy = deepCopy(original)
  for (const path of excludeFields) {
    const segments = path.split('.').filter(Boolean)
    if (segments.length > 0) removePath(copy, segments)
  }
  return copy as Partial<T>
}

/**
 * A temporary id for a record created in the browser (client mode). Never
 * reuse the original's id; a server-mode parent should use the id the server
 * returns instead.
 */
export function createTemporaryId(prefix = 'tmp'): string {
  const random =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
  return `${prefix}-${random}`
}

/**
 * A new array with `item` inserted, for parents that own client-side data.
 * 'after' places it right after the row with `afterId` (end if not found).
 */
export function insertRow<T>(
  rows: readonly T[],
  item: T,
  position: { at: 'start' } | { at: 'end' } | { at: 'after'; afterId: string; getId: (row: T) => string },
): T[] {
  if (position.at === 'start') return [item, ...rows]
  if (position.at === 'end') return [...rows, item]
  const index = rows.findIndex((row) => position.getId(row) === position.afterId)
  if (index === -1) return [...rows, item]
  return [...rows.slice(0, index + 1), item, ...rows.slice(index + 1)]
}
