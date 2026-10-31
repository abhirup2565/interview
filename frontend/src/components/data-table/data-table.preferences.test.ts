import {
  collectColumnIds,
  createLocalStoragePreferenceStorage,
  createMemoryPreferenceStorage,
  sanitizePreferences,
} from '@/components/data-table/data-table.preferences'

const context = { columnIds: new Set(['name', 'amount']), pageSizeOptions: [10, 25] }

describe('sanitizePreferences', () => {
  it('keeps valid values for known columns only', () => {
    expect(
      sanitizePreferences(
        {
          version: 1,
          columnVisibility: { name: false, gone: false, amount: 'yes' },
          columnSizing: { name: 5, amount: 99999, gone: 100 },
          pageSize: 25,
          sorting: [{ id: 'amount', desc: true }, { id: 'name', desc: false }],
        },
        context,
      ),
    ).toEqual({
      version: 1,
      columnVisibility: { name: false },
      columnSizing: { name: 40, amount: 2000 }, // clamped
      pageSize: 25,
      sorting: [{ id: 'amount', desc: true }], // single sort
    })
  })

  it('drops invalid page sizes and sorting entries', () => {
    expect(
      sanitizePreferences({ version: 1, pageSize: 7, sorting: [{ id: 'gone', desc: true }, 'junk'] }, context),
    ).toEqual({ version: 1, sorting: [] })
  })

  it('rejects unknown versions and non-objects', () => {
    expect(sanitizePreferences({ version: 2 }, context)).toBeNull()
    expect(sanitizePreferences('nope', context)).toBeNull()
    expect(sanitizePreferences(null, context)).toBeNull()
  })
})

describe('collectColumnIds', () => {
  it('uses id, accessorKey (dots become underscores) or a string header, and walks groups', () => {
    const ids = collectColumnIds([
      { id: 'custom' },
      { accessorKey: 'name' },
      { accessorKey: 'audit.createdBy' },
      { header: 'Group', columns: [{ accessorKey: 'inner' }] },
      { header: 'Plain' },
    ])
    expect([...ids]).toEqual(['custom', 'name', 'audit_createdBy', 'inner', 'Plain'])
  })
})

describe('storage adapters', () => {
  afterEach(() => window.localStorage.clear())

  it('round-trips through localStorage under a namespaced key', () => {
    const storage = createLocalStoragePreferenceStorage('app')
    storage.save('orders', { version: 1, pageSize: 25 })
    expect(window.localStorage.getItem('app:orders')).toBe('{"version":1,"pageSize":25}')
    expect(storage.load('orders')).toEqual({ version: 1, pageSize: 25 })
    storage.remove?.('orders')
    expect(storage.load('orders')).toBeNull()
  })

  it('treats corrupt localStorage data as missing', () => {
    window.localStorage.setItem('app:orders', '{not json')
    expect(createLocalStoragePreferenceStorage('app').load('orders')).toBeNull()
  })

  it('keeps preferences in memory', () => {
    const storage = createMemoryPreferenceStorage({ a: { version: 1 } })
    storage.save('b', { version: 1, pageSize: 10 })
    expect(storage.snapshot()).toEqual({ a: { version: 1 }, b: { version: 1, pageSize: 10 } })
  })
})
