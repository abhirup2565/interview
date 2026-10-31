import {
  changedValues,
  hiddenFieldErrors,
  initialRawDraft,
  isEditorActive,
  parseDraft,
  toRawValue,
  type EditorSpec,
} from '@/components/data-table/data-table.editing'
import type { DataTableEditorConfig } from '@/components/data-table/data-table.types'

type Row = { name: string; age: number | null; role: number; active: boolean; email: string; code: string }

function spec(field: keyof Row & string, editor: DataTableEditorConfig<Row>, visible = true): EditorSpec<Row> {
  return { columnId: field, field, label: field[0]!.toUpperCase() + field.slice(1), editor, visible, getColumnValue: (row) => row[field] }
}

const ROLE_OPTIONS = [
  { label: 'Admin', value: 1 },
  { label: 'Viewer', value: 2 },
]

const specs = [
  spec('name', { type: 'text', required: true, maxLength: 5 }),
  spec('age', { type: 'number', min: 18, max: 99 }),
  spec('role', { type: 'select', required: true, options: ROLE_OPTIONS }),
  spec('active', { type: 'checkbox', defaultValue: true }),
  spec('email', { type: 'email' }),
  spec('code', { type: 'text', editable: false }),
]

const row: Row = { name: 'Ada', age: 30, role: 2, active: false, email: 'ada@example.com', code: 'A1' }

describe('toRawValue', () => {
  it('turns stored values into input text', () => {
    expect(toRawValue(null, { type: 'text' })).toBe('')
    expect(toRawValue(12, { type: 'number' })).toBe('12')
    expect(toRawValue(1, { type: 'checkbox' })).toBe(true)
    expect(toRawValue('2026-03-01T10:00:00Z', { type: 'date' })).toBe('2026-03-01')
  })
})

describe('initialRawDraft', () => {
  it('uses defaults for a new row and row values when editing', () => {
    expect(initialRawDraft(specs, null)).toEqual({ name: '', age: '', role: '', active: true, email: '', code: '' })
    // `code` is not editable on existing rows.
    expect(initialRawDraft(specs, row)).toEqual({ name: 'Ada', age: '30', role: '2', active: false, email: 'ada@example.com' })
  })

  it('prefers editor.getValue', () => {
    const custom = [spec('role', { type: 'select', options: ROLE_OPTIONS, getValue: () => 1 })]
    expect(initialRawDraft(custom, row)).toEqual({ role: '1' })
  })
})

describe('isEditorActive', () => {
  it('follows creatable and editable', () => {
    expect(isEditorActive(spec('code', { type: 'text', creatable: false }), null)).toBe(false)
    expect(isEditorActive(spec('code', { type: 'text', editable: (r) => r.active }), row)).toBe(false)
    expect(isEditorActive(spec('code', { type: 'text' }), row)).toBe(true)
  })
})

describe('parseDraft', () => {
  it('parses each type', () => {
    const { values, errors } = parseDraft(
      specs,
      { name: ' Bo ', age: '42', role: '1', active: false, email: '', code: ' X ' },
      null,
    )
    expect(errors).toEqual({})
    expect(values).toEqual({ name: 'Bo', age: 42, role: 1, active: false, email: null, code: 'X' })
  })

  it('reports required, type and limit errors', () => {
    const { errors } = parseDraft(specs, { name: 'Too long', age: 'abc', role: '', email: 'nope' }, null)
    expect(errors).toEqual({
      name: 'Name must be at most 5 characters',
      age: 'Age must be a number',
      role: 'Role is required',
      email: 'Enter a valid email address',
    })
    expect(parseDraft(specs, { name: '', age: '10', role: '9' }, null).errors).toMatchObject({
      name: 'Name is required',
      age: 'Age must be at least 18',
      role: 'Choose a valid role',
    })
  })

  it('does not trim passwords', () => {
    const password = [spec('code', { type: 'password', minLength: 3 })]
    expect(parseDraft(password, { code: ' ab ' }, null).values).toEqual({ code: ' ab ' })
  })

  it('runs editor validate, then the row validate, keeping the first error', () => {
    const withRules = [
      spec('name', { type: 'text', validate: (value) => (value === 'root' ? 'Name is reserved' : undefined) }),
      spec('age', { type: 'number' }),
    ]
    const result = parseDraft(withRules, { name: 'root', age: '' }, null, (values) => ({
      name: 'Row-level name error',
      age: values.age === null ? 'Age is needed for this row' : undefined,
    }))
    expect(result.errors).toEqual({ name: 'Name is reserved', age: 'Age is needed for this row' })
  })
})

describe('changedValues', () => {
  it('keeps only changed fields and treats undefined as null', () => {
    expect(changedValues({ a: 1, b: 'x', c: null }, { a: 1, b: 'y', c: undefined })).toEqual({ b: 'y' })
  })
})

describe('hiddenFieldErrors', () => {
  it('lists errors of hidden columns only', () => {
    const list = [spec('name', { type: 'text' }), spec('email', { type: 'email' }, false)]
    expect(hiddenFieldErrors(list, { name: 'A', email: 'B' })).toEqual(['B'])
  })
})
