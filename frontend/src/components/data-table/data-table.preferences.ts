/**
 * Saved table preferences: layout only (column visibility, widths, page size,
 * sort). Never row data. Storage is pluggable so an app can keep preferences
 * in localStorage, a user-settings API, or anywhere else.
 */

export interface DataTablePreferences {
  version: 1
  columnVisibility?: Record<string, boolean>
  columnSizing?: Record<string, number>
  pageSize?: number
  sorting?: { id: string; desc: boolean }[]
}

/** Implement this to store preferences anywhere. Every method may be sync or async. */
export interface DataTablePreferenceStorage {
  load: (key: string) => DataTablePreferences | null | undefined | Promise<DataTablePreferences | null | undefined>
  save: (key: string, preferences: DataTablePreferences) => void | Promise<void>
  remove?: (key: string) => void | Promise<void>
}

export interface DataTablePreferencesConfig {
  /** Stable id for this table, e.g. "purchase-orders". Scopes the stored preferences. */
  key: string
  storage: DataTablePreferenceStorage
}

const MIN_WIDTH = 40
const MAX_WIDTH = 2000

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/**
 * Keep only valid, known values from stored preferences (they may be stale
 * after a release, or edited by hand). Returns null when nothing usable is left.
 */
export function sanitizePreferences(
  raw: unknown,
  { columnIds, pageSizeOptions }: { columnIds: ReadonlySet<string>; pageSizeOptions: readonly number[] },
): DataTablePreferences | null {
  if (!isRecord(raw) || raw.version !== 1) return null
  const result: DataTablePreferences = { version: 1 }

  if (isRecord(raw.columnVisibility)) {
    const visibility: Record<string, boolean> = {}
    for (const [id, visible] of Object.entries(raw.columnVisibility)) {
      if (columnIds.has(id) && typeof visible === 'boolean') visibility[id] = visible
    }
    result.columnVisibility = visibility
  }
  if (isRecord(raw.columnSizing)) {
    const sizing: Record<string, number> = {}
    for (const [id, width] of Object.entries(raw.columnSizing)) {
      if (columnIds.has(id) && typeof width === 'number' && Number.isFinite(width)) {
        sizing[id] = Math.min(Math.max(Math.round(width), MIN_WIDTH), MAX_WIDTH)
      }
    }
    result.columnSizing = sizing
  }
  if (typeof raw.pageSize === 'number' && pageSizeOptions.includes(raw.pageSize)) result.pageSize = raw.pageSize
  if (Array.isArray(raw.sorting)) {
    result.sorting = raw.sorting
      .filter((entry): entry is { id: string; desc: boolean } => isRecord(entry) && typeof entry.id === 'string' && typeof entry.desc === 'boolean')
      .filter((entry) => columnIds.has(entry.id))
      .slice(0, 1)
      .map(({ id, desc }) => ({ id, desc }))
  }
  return result
}

/** Ids of the leaf columns in column definitions (as TanStack derives them). */
export function collectColumnIds(columns: readonly unknown[]): Set<string> {
  const ids = new Set<string>()
  const visit = (defs: readonly unknown[]) => {
    for (const def of defs) {
      if (!isRecord(def)) continue
      if (Array.isArray(def.columns)) {
        visit(def.columns)
        continue
      }
      const id =
        typeof def.id === 'string'
          ? def.id
          : typeof def.accessorKey === 'string'
            ? def.accessorKey.replaceAll('.', '_')
            : typeof def.header === 'string'
              ? def.header
              : null
      if (id) ids.add(id)
    }
  }
  visit(columns)
  return ids
}

/** Preferences in localStorage under "<namespace>:<key>". Errors (private mode, quota) are ignored. */
export function createLocalStoragePreferenceStorage(namespace = 'data-table'): DataTablePreferenceStorage {
  const fullKey = (key: string) => `${namespace}:${key}`
  return {
    load: (key) => {
      try {
        const text = window.localStorage.getItem(fullKey(key))
        return text ? (JSON.parse(text) as DataTablePreferences) : null
      } catch {
        return null
      }
    },
    save: (key, preferences) => {
      try {
        window.localStorage.setItem(fullKey(key), JSON.stringify(preferences))
      } catch {
        // storage full or unavailable: preferences just aren't kept
      }
    },
    remove: (key) => {
      try {
        window.localStorage.removeItem(fullKey(key))
      } catch {
        // ignore
      }
    },
  }
}

/** In-memory storage, e.g. for tests or as a fallback. */
export function createMemoryPreferenceStorage(
  initial: Record<string, DataTablePreferences> = {},
): DataTablePreferenceStorage & { snapshot: () => Record<string, DataTablePreferences> } {
  const store = new Map(Object.entries(initial))
  return {
    load: (key) => store.get(key) ?? null,
    save: (key, preferences) => {
      store.set(key, preferences)
    },
    remove: (key) => {
      store.delete(key)
    },
    snapshot: () => Object.fromEntries(store),
  }
}
