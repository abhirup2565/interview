import type {
  DataTableDraft,
  DataTableEditorConfig,
  DataTableEditorOption,
} from '@/components/data-table/data-table.types'

/**
 * Throw this from `editing.onCreate` / `onUpdate` to keep the row open and
 * mark specific fields (keys are editor `field`s). The message is shown under
 * the row.
 */
export class DataTableEditError extends Error {
  readonly fieldErrors: Partial<Record<string, string>>

  constructor(message: string, fieldErrors: Partial<Record<string, string>> = {}) {
    super(message)
    this.name = 'DataTableEditError'
    this.fieldErrors = fieldErrors
  }
}

/** One editable column, as the editing row sees it. */
export interface EditorSpec<TData> {
  columnId: string
  field: string
  label: string
  editor: DataTableEditorConfig<TData>
  /** Whether the column is currently shown. */
  visible: boolean
  /** The column's own value for a row (its accessor). */
  getColumnValue: (row: TData) => unknown
}

/** What the inputs hold while editing: text for most controls, booleans for checkboxes. */
export type RawValue = string | boolean
export type RawDraft = Record<string, RawValue>

export interface ParsedDraft {
  values: DataTableDraft
  errors: Partial<Record<string, string>>
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function resolveOptions<TData>(
  editor: DataTableEditorConfig<TData>,
  row: TData | null,
): ReadonlyArray<DataTableEditorOption> {
  const options = editor.options
  if (!options) return []
  return typeof options === 'function' ? options(row) : options
}

/** Turn a stored value into what the input shows. */
export function toRawValue<TData>(value: unknown, editor: DataTableEditorConfig<TData>): RawValue {
  if (editor.type === 'checkbox') return Boolean(value)
  if (value === null || value === undefined) return ''
  if (editor.type === 'date') {
    if (value instanceof Date) return Number.isNaN(value.getTime()) ? '' : value.toISOString().slice(0, 10)
    return String(value).slice(0, 10)
  }
  return String(value)
}

/** Whether the column takes part in this editing row (new row: `creatable`; existing row: `editable`). */
export function isEditorActive<TData>(spec: EditorSpec<TData>, row: TData | null) {
  if (row === null) return spec.editor.creatable !== false
  const editable = spec.editor.editable ?? true
  return typeof editable === 'function' ? editable(row) : editable
}

/** Starting input values: the row's current values, or defaults for a new row. */
export function initialRawDraft<TData>(specs: EditorSpec<TData>[], row: TData | null): RawDraft {
  const draft: RawDraft = {}
  for (const spec of specs) {
    if (!isEditorActive(spec, row)) continue
    const value =
      row === null
        ? spec.editor.defaultValue
        : spec.editor.getValue
          ? spec.editor.getValue(row)
          : spec.getColumnValue(row)
    draft[spec.field] = toRawValue(value, spec.editor)
  }
  return draft
}

function parseOne<TData>(
  spec: EditorSpec<TData>,
  raw: RawValue | undefined,
  row: TData | null,
): { value: unknown; error?: string } {
  const { editor, label } = spec
  if (editor.type === 'checkbox') return { value: Boolean(raw) }

  const text = typeof raw === 'string' ? raw : ''
  const trimmed = editor.type === 'password' ? text : text.trim()
  if (trimmed === '') return { value: null, error: editor.required ? `${label} is required` : undefined }

  switch (editor.type) {
    case 'number': {
      const number = Number(trimmed)
      if (!Number.isFinite(number)) return { value: null, error: `${label} must be a number` }
      if (editor.min !== undefined && number < editor.min) {
        return { value: number, error: `${label} must be at least ${editor.min}` }
      }
      if (editor.max !== undefined && number > editor.max) {
        return { value: number, error: `${label} must be at most ${editor.max}` }
      }
      return { value: number }
    }
    case 'select': {
      const option = resolveOptions(editor, row).find((item) => String(item.value) === trimmed)
      return option ? { value: option.value } : { value: null, error: `Choose a valid ${label.toLowerCase()}` }
    }
    default: {
      if (editor.minLength !== undefined && trimmed.length < editor.minLength) {
        return { value: trimmed, error: `${label} must be at least ${editor.minLength} characters` }
      }
      if (editor.maxLength !== undefined && trimmed.length > editor.maxLength) {
        return { value: trimmed, error: `${label} must be at most ${editor.maxLength} characters` }
      }
      if (editor.type === 'email' && !EMAIL_PATTERN.test(trimmed)) {
        return { value: trimmed, error: 'Enter a valid email address' }
      }
      return { value: trimmed }
    }
  }
}

/**
 * Parse and check the inputs. Order: type and built-in rules per field, then
 * each editor's `validate`, then the row-level `validateRow`. The first error
 * for a field wins.
 */
export function parseDraft<TData>(
  specs: EditorSpec<TData>[],
  raw: RawDraft,
  row: TData | null,
  validateRow?: (values: DataTableDraft, row: TData | null) => Partial<Record<string, string>>,
): ParsedDraft {
  const active = specs.filter((spec) => isEditorActive(spec, row))
  const values: DataTableDraft = {}
  const errors: Partial<Record<string, string>> = {}

  for (const spec of active) {
    const { value, error } = parseOne(spec, raw[spec.field], row)
    values[spec.field] = value
    if (error) errors[spec.field] = error
  }
  for (const spec of active) {
    if (errors[spec.field] || !spec.editor.validate) continue
    const error = spec.editor.validate(values[spec.field], values, row)
    if (error) errors[spec.field] = error
  }
  if (validateRow) {
    for (const [field, error] of Object.entries(validateRow(values, row))) {
      if (error && !errors[field]) errors[field] = error
    }
  }
  return { values, errors }
}

/** Fields whose value differs between `before` and `after`. */
export function changedValues(before: DataTableDraft, after: DataTableDraft): DataTableDraft {
  const changes: DataTableDraft = {}
  for (const [field, value] of Object.entries(after)) {
    if (!Object.is(before[field] ?? null, value ?? null)) changes[field] = value
  }
  return changes
}

/** Errors for columns that are hidden, so they can be named in the row message instead. */
export function hiddenFieldErrors<TData>(specs: EditorSpec<TData>[], errors: Partial<Record<string, string>>) {
  return specs.filter((spec) => !spec.visible && errors[spec.field]).map((spec) => errors[spec.field]!)
}
